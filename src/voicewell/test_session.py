"""A session as the people in it meet it, by what they do: speak, read in their language, name a voice, be recognised next
time, get back in and end. It is entered as `Session`, by Phones the Played table plays, and once as the program its GPU
runs, over real web sockets. A Phone's Recordings are known by their names: "host", then "host again" for its second tap."""

import asyncio
import contextlib
import dataclasses
import functools
import gc
import time
from collections.abc import Callable, Coroutine, Sequence
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from typing import Any

import httpx2
import huggingface_hub
import numpy as np
import pytest
import torch
import uvicorn
import websockets
from starlette.applications import Starlette

from voicewell.played_table import NotLetIn, Phone, SimulatedPhone, Table, an_order, table
from voicewell.session import HowPlayed, as_shipped, main
from voicewell.session.bubbles.translator import MeteredTranslator
from voicewell.session.bubbles.translator.adapter import HaikuTranslator
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing import Listener
from voicewell.session.hearing.listener import Heard, SpeakerTurn, Trip, Voiceprint, Window
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    NOT_LET_IN,
    TEXT_PATH,
    Arrived,
    Bubble,
    EndSession,
    HostsCredits,
    LanguageChosen,
    LetIn,
    SessionEnded,
    TappedToRecord,
    ToPhone,
    VoicesNotRead,
)
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link import (
    EnrolledVoice,
    FrontDesk,
    KeepVoice,
    KeptVoice,
    Orders,
    SessionNow,
    VoiceChange,
    VoiceForgotten,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.desk_link.desk_end import desk_end
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.wire import read_exactly, written

# What a run of these tests reserves of the Mac's memory budget, in MB, for GlotLID and torch: its most resident memory,
# 1,562 MB under /usr/bin/time -l, less a bare pytest run's 42 MB.
MEMORY_MB = 1520

# How loud each Recording in one room hears whoever talks there.
ROOM = {name: 0.1 for phone in ("host", "guest", "third") for name in (phone, f"{phone} again")}
MINUTE = 60.0


def played[**P](situation: Callable[P, Coroutine[Any, Any, None]]) -> Callable[P, None]:
    """The test that plays `situation` to its end."""

    @functools.wraps(situation)
    def test(*args: P.args, **kwargs: P.kwargs) -> None:
        asyncio.run(situation(*args, **kwargs))

    return test


def a_session(
    script: Sequence[Said] = (),
    *,
    listener: Listener | None = None,
    front_desk: FrontDesk | None = None,
    translator: MeteredTranslator | None = None,
    answers_after: float = 0.3,
    hearing_fails_at_beat: int | None = None,
    how: HowPlayed | None = None,
) -> AbstractAsyncContextManager[Table]:
    """A session just started, in a room where `script` is said, all else as in a real one unless given."""
    return table(
        listener or FakeListener(script, ("the Listener's fake",), hearing_fails_at_beat),
        translator or FakeTranslator(SteppedClock(), 0),
        how or as_shipped(),
        answers_after=answers_after,
        front_desk=front_desk,
    )


async def the_host(session: Table, reads: str = "eng_Latn", name: str = "host") -> Phone:
    phone = await session.arrive(name, session.order.host_key)
    await phone.choose(reads)
    return phone


async def a_guest(
    session: Table, reads: str = "eng_Latn", name: str = "guest", simulated: SimulatedPhone | None = None
) -> Phone:
    # No two phones' own clocks agree.
    phone = await session.arrive(name, session.order.guest_key, simulated or SimulatedPhone(clock_offset=55.0))
    await phone.choose(reads)
    return phone


def muted(_first: int, moments: np.ndarray) -> np.ndarray:
    """What the mic of a muted Phone hears."""
    return np.zeros(len(moments), dtype=np.int16)


def shown(phone: Phone) -> list[str]:
    """Each Bubble on `phone`, as read there: its words, "…" while more are on their way, and any mark that it isn't
    translated."""
    return [
        " ".join(
            [
                *bubble.final,
                *bubble.partial,
                *(["…"] if bubble.speaking else []),
                *(["(not translated)"] if bubble.not_translated else []),
            ]
        )
        for bubble in phone.screen.bubbles
    ]


def who_said(phone: Phone) -> list[tuple[str, str]]:
    """Who each Bubble on `phone` is by, as named there, beside its words."""
    screen = phone.screen
    return [
        ("nobody yet" if bubble.voice is None else screen.names.get(bubble.voice, f"Voice {bubble.voice}"), words)
        for bubble, words in zip(screen.bubbles, shown(phone), strict=True)
    ]


def all_words(phone: Phone) -> str:
    return " ".join(shown(phone))


def told[Told: ToPhone](phone: Phone, kind: type[Told]) -> list[Told]:
    """Every message of `kind` that `phone` was told."""
    return [each.message for each in phone.received if isinstance(each.message, kind)]


def has_ended_on(phone: Phone) -> bool:
    return bool(told(phone, SessionEnded))


def names_kept(front_desk: FakeFrontDesk) -> list[str]:
    """The Voice name of each voice the Group remembers."""
    return sorted(voice.name for voice in front_desk.voices_kept.values())


class TestSpeaking:
    @pytest.mark.parametrize(
        ("order", "muted_phone", "dies"),
        [
            (("host", "guest", "third"), None, False),
            (("third", "guest", "host"), None, True),
            (("host", "guest", "third"), "host", True),
            (("guest", "third", "host"), "guest", False),
        ],
    )
    @played
    async def test_all_said_is_heard_once_though_phones_in_a_room_pause_and_tap_again_one_after_another(
        self, order: tuple[str, ...], muted_phone: str | None, dies: bool
    ) -> None:
        # They tap in `order`, then in the same order each stops, or loses its connection unnoticed, and taps again at once.
        # One may be muted throughout. Someone speaks between any two taps.
        said = [
            "one two three four",
            "red green blue white",
            "monday tuesday wednesday thursday",
            "up down left right",
            "spring summer autumn winter",
        ]
        script = [Said("Ann", 2.0 + 6 * number, words, ROOM) for number, words in enumerate(said)]
        async with a_session(script) as session:
            phones = {
                "host": await the_host(session),
                "guest": await a_guest(session),
                "third": await a_guest(session, name="third", simulated=SimulatedPhone(clock_offset=-9.0)),
            }
            for name in order:
                await phones[name].tap(muted if name == muted_phone else sound_at(script, name))
                await session.play_for(0.4)
            await session.play_for(5.3 - session.now)
            for name in order:
                if not dies:
                    await phones[name].stop_recording()
                again = f"{name} again"
                await phones[name].tap(muted if name == muted_phone else sound_at(script, again), recording=again)
                await session.play_for(6)
            await session.play_for(12)

            assert all_words(phones["host"]) == " ".join(said)

    @pytest.mark.parametrize("noticed", ["soon", "late"])
    @played
    async def test_a_phone_alone_whose_connection_died_is_heard_again_before_the_session_knows_it_was_gone(
        self, noticed: str
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", ROOM),
            Said("Ann", 14.0, "are you there", ROOM),
            Said("Ann", 40.0, "still here", ROOM),
        ]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(8)
            await host.lose_signal()
            back = await the_host(session, name="host again")
            await back.tap(sound_at(script, "host again"))
            await session.play_for(0.5)
            if noticed == "soon":
                await host.leave()
            await session.play_for(16)

            assert all_words(back) == "good morning everyone are you there"

            if noticed == "late":
                await host.leave()
            await session.play_for(22)

            assert all_words(back) == "good morning everyone are you there still here"

    @played
    async def test_words_still_on_their_way_as_their_phone_taps_again_are_heard(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", ROOM),
            Said("Ann", 4.3, "shall we start", ROOM),
            Said("Ann", 12.0, "right then", ROOM),
        ]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(4)
            await host.lose_signal()
            await session.play_for(2.6)
            await host.tap(sound_at(script, "host again"), recording="host again")
            await session.play_for(0.3)
            await host.regain_signal()
            await session.play_for(12)

            assert all_words(host) == "good morning everyone shall we start right then"

    @pytest.mark.parametrize("next_at", [4.0, 16.0])
    @played
    async def test_words_the_diarizer_misses_show_under_a_voice_however_long_before_any_it_marks(
        self, next_at: float
    ) -> None:
        script = [
            Said("Ann", 1.0, "right then", ROOM, marked=False),
            Said("Ann", next_at, "shall we start", ROOM),
        ]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(next_at + 8)

            assert who_said(host) == [("Voice 1", "right then"), ("Voice 1", "shall we start")]

    @pytest.mark.parametrize(
        ("recording", "leaving"), [(("host", "guest"), "host"), (("host", "guest"), "guest"), (("host",), "host")]
    )
    @played
    async def test_the_last_words_only_a_phone_that_leaves_heard_are_kept_under_their_voice(
        self, recording: tuple[str, ...], leaving: str
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", ROOM),
            Said("Ann", 4.3, "shall we start", {leaving: 0.1}),
        ]
        async with a_session(script) as session:
            phones = {"host": await the_host(session), "guest": await a_guest(session)}
            reader = await a_guest(session, name="third")
            for name in recording:
                await phones[name].tap(sound_at(script, name))
            await session.play_for(7)
            await phones[leaving].leave()
            await session.play_for(6)

            assert who_said(reader) == [("Voice 1", "good morning everyone"), ("Voice 1", "shall we start")]

    @pytest.mark.parametrize("stops_after", [0.1, 1.0, 1.9])
    @played
    async def test_words_said_just_before_a_mic_is_turned_off_are_heard(self, stops_after: float) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", ROOM), Said("Ann", 5.0, "shall we start", ROOM)]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(6.5 + stops_after)
            await host.stop_recording()
            await session.play_for(4)

            assert all_words(host) == "good morning everyone shall we start"

    # Until just after the words, or on and on; and near the session or a sea away.
    @pytest.mark.parametrize("stops", [True, False])
    @pytest.mark.parametrize("round_trips", [(0.02, 0.05), (0.2, 0.3)])
    @played
    async def test_a_phone_whose_sound_can_be_matched_to_no_other_as_the_rest_are_muted_is_soon_heard(
        self, stops: bool, round_trips: tuple[float, float]
    ) -> None:
        script = [Said("Ann", 8.0, "shall we start", {"guest": 0.1})]
        # Ann hums on either side, as the Listener's fake misses a word that timing checks put a little beside its sound.
        hears = sound_at([Said("Ann", 7.0, "hm hm hm hm hm hm hm", {"guest": 0.1})], "guest")
        async with a_session(script) as session:
            host = await the_host(session)
            guest = await a_guest(session, simulated=SimulatedPhone(clock_offset=55.0, round_trips=round_trips))
            await host.tap(muted)
            await session.play_for(4.5)
            await guest.tap(hears)
            await session.play_for(6)
            if stops:
                await guest.stop_recording()
            await session.play_for(2 if stops else 8)

            assert all_words(host) == "shall we start"

    @played
    async def test_a_phone_that_loses_its_signal_holds_up_nobody_elses_captions(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            Said("Ann", 8.0, "we begin with the hall.", ROOM),
            Said("Ann", 14.0, "the food is late.", ROOM),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "eng_Latn")
            reader = await a_guest(session, "kor_Hang", name="third")
            await host.tap(sound_at(script, "host"))
            await guest.tap(sound_at(script, "guest"))
            await session.play_for(6)
            await guest.lose_signal()
            await session.play_for(9)

            assert shown(reader) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] WE BEGIN WITH THE HALL."]

            await session.play_for(5)

            assert shown(reader)[2:] == ["[kor_Hang] THE FOOD IS LATE."]

    @played
    async def test_what_a_phone_heard_without_a_signal_shows_once_and_where_it_was_said_when_it_is_back(self) -> None:
        only_the_guest = {"guest": 0.1}
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            Said("Ann", 8.0, "we begin", ROOM),
            Said("Ann", 9.0, "with the hall.", only_the_guest),
            Said("Ann", 14.0, "bring the", ROOM),
            # Too short a gap in Ann's words, as shown already, for a word to go in.
            Said("Ann", 15.0, "big", only_the_guest),
            Said("Ann", 15.5, "keys.", ROOM),
            Said("Ben", 20.0, "is that all.", only_the_guest),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await guest.tap(sound_at(script, "guest"))
            await session.play_for(6)
            await guest.lose_signal()
            await session.play_for(20)

            assert shown(host) == ["good morning everyone.", "we begin", "bring the keys."]

            await guest.regain_signal()
            await session.play_for(4)

            assert shown(host) == [
                "good morning everyone.",
                "we begin with the hall.",
                "bring the keys.",
                "is that all.",
            ]

    @played
    async def test_a_phone_recording_at_a_rate_no_mic_has_ends_alone(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", ROOM), Said("Ann", 9.0, "shall we start", ROOM)]
        async with a_session(script) as session:
            host = await the_host(session)
            broken = await a_guest(session, simulated=SimulatedPhone(rate=1))
            await host.tap(sound_at(script, "host"))
            await broken.tap(sound_at(script, "guest"))
            await session.play_for(15)

            assert broken.left
            assert shown(host) == ["good morning everyone", "shall we start"]

    @played
    async def test_the_sound_of_a_recording_that_ended_is_let_go_of_however_many_a_session_has(self) -> None:
        async with a_session() as session:
            host = await the_host(session)
            before = sound_held()
            for number in range(5):
                await host.tap(muted, recording=f"host {number}")
                await session.play_for(MINUTE)
                await host.stop_recording()

            # A minute of sound at the models' rate is 3.8 MB.
            assert sound_held() - before < 1_000_000

    @played
    async def test_four_phones_are_still_heard_faster_than_people_talk_after_two_hours_of_turns(self) -> None:
        async with a_session(listener=TurnsListener()) as session:
            phones = [
                await the_host(session),
                *[await a_guest(session, name=name) for name in ("guest", "third", "last")],
            ]
            for phone in phones:
                await phone.tap(muted)
            # As many Turns as four people taking one every 2 s have in 2 hours.
            await session.play_for(3600 / TurnsListener.TURNS_A_BEAT * 2)
            began = time.process_time()
            await session.play_for(4)

            # The 4 s take far less than they last, with room for a slower machine's cores.
            assert time.process_time() - began < 1


def sound_held() -> int:
    """How many bytes of sound this program holds, all of it in tensors."""
    gc.collect()
    held = [each.untyped_storage() for each in gc.get_objects() if type(each) is torch.Tensor]
    return sum({storage.data_ptr(): storage.nbytes() for storage in held}.values())


class TestReading:
    @played
    async def test_each_reads_their_own_language_as_heard_and_the_other_translated(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            # Two words borrowed from English, with more letters than the Korean ones around them.
            Said("Minji", 5.0, "이번 quarter의 budget은 작년보다 많아요.", ROOM),
            # Khmer, which no Phone here speaks.
            Said("Dara", 10.0, "សួស្តី អ្នក ទាំងអស់គ្នា", ROOM),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(18)

            assert shown(host) == [
                "good morning everyone.",
                "[eng_Latn] 이번 QUARTER의 BUDGET은 작년보다 많아요.",
                "សួស្តី អ្នក ទាំងអស់គ្នា (not translated)",
            ]
            assert shown(guest) == [
                "[kor_Hang] GOOD MORNING EVERYONE.",
                "이번 quarter의 budget은 작년보다 많아요.",
                "សួស្តី អ្នក ទាំងអស់គ្នា (not translated)",
            ]

    @played
    async def test_an_english_word_beside_a_korean_one_is_read_as_korean_without_stopping_to_load_a_model(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(huggingface_hub, "hf_hub_download", no_download)
        script = [Said("Minji", 1.0, "AI 회의", ROOM), Said("Minji", 6.0, "okay 네", ROOM)]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(12)

            assert shown(host) == ["[eng_Latn] AI 회의", "[eng_Latn] OKAY 네"]
            assert shown(guest) == ["AI 회의", "okay 네"]

    @played
    async def test_chinese_is_told_from_japanese_where_both_are_written_in_chinese_characters(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        shipped = as_shipped()
        how = HowPlayed(shipped.config, shipped.scorers, frozenset({"zho_Hans", "jpn_Jpan"}))
        script = [Said("Li", 1.0, "我们 明天 开会", ROOM), Said("Aoi", 6.0, "会議室", ROOM)]
        async with a_session(script, how=how) as session:
            # Whatever it needs for that, it has before anyone is here to wait for it.
            monkeypatch.setattr(huggingface_hub, "hf_hub_download", no_download)
            host, guest = await the_host(session, "zho_Hans"), await a_guest(session, "jpn_Jpan")
            await host.tap(sound_at(script, "host"))
            await session.play_for(12)

            assert shown(host) == ["我们 明天 开会", "[zho_Hans] 会議室"]
            assert shown(guest) == ["[jpn_Jpan] 我们 明天 开会", "会議室"]

    @played
    async def test_who_changes_my_language_reads_on_in_it_losing_no_word_shown_when_two_voices_become_one(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            Said("Bob", 3.6, "shall we start with the hall.", ROOM),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "eng_Latn")
            await a_guest(session, "kor_Hang", name="third")
            await host.tap(sound_at(script, "host"))
            await session.play_for(5)
            await guest.choose("kor_Hang")
            await session.play_for(7)

            assert shown(guest) == ["good morning everyone.", "[kor_Hang] SHALL WE START WITH THE HALL."]

            await host.name_voice(1, "Ann")
            await host.name_voice(2, "Ann")

            assert shown(guest) == ["[kor_Hang] GOOD MORNING EVERYONE. [kor_Hang] SHALL WE START WITH THE HALL."]

    @pytest.mark.parametrize("late", [True, False], ids=["too slow", "failing"])
    @played
    async def test_a_translation_that_never_comes_leaves_nothing_on_its_way_and_is_not_asked_for_for_ever(
        self, late: bool
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM)]
        translator = FakeTranslator(SteppedClock(), 0)
        translator.fails = not late
        async with a_session(script, translator=translator, answers_after=30 if late else 0.3) as session:
            host = await the_host(session, "eng_Latn")
            reader = await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(4)

            assert shown(reader) == ["…"]

            await session.play_for(MINUTE)

            assert shown(reader) == [""]
            assert len(translator.requests) <= 2

    @played
    async def test_words_whose_translation_failed_are_translated_with_those_said_next(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone. shall we start with the hall or the food today.", ROOM)]
        translator = FakeTranslator(SteppedClock(), 0)
        translator.fails = True
        async with a_session(script, translator=translator) as session:
            host = await the_host(session, "eng_Latn")
            reader = await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(7)

            assert translator.requests

            translator.fails = False
            await session.play_for(8)

            assert shown(reader) == [
                "[kor_Hang] GOOD MORNING EVERYONE. [kor_Hang] SHALL WE START WITH THE HALL OR THE FOOD TODAY."
            ]

    @played
    async def test_a_translation_haiku_was_too_busy_for_still_shows_and_the_host_pays_for_one_cut_off(self) -> None:
        overloaded = httpx2.Response(529, json={"type": "error"})
        whole = haikus_answer("tool_use", "좋은 아침입니다", input_tokens=1000, output_tokens=200)
        cut_off = haikus_answer("max_tokens", "시작", input_tokens=3000, output_tokens=64)
        answers = iter([overloaded, whole, cut_off])
        haiku = HaikuTranslator(
            "a key",
            SteppedClock(),
            as_shipped().config.translation,
            transport=httpx2.MockTransport(lambda _: next(answers)),
        )
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM), Said("Ann", 9.0, "shall we start.", ROOM)]
        front_desk = FakeFrontDesk()
        async with a_session(script, translator=haiku, front_desk=front_desk) as session:
            host = await the_host(session, "eng_Latn")
            reader = await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(16)

            assert shown(reader) == ["좋은 아침입니다", ""]

            await session.play_for(10)

            haiku_told = front_desk.heard[-1].haiku
            assert (haiku_told.input_tokens, haiku_told.output_tokens) == (4000, 264)


def no_download(*_: object, **__: object) -> str:
    """In place of downloading a model, for which everyone's captions would stand still."""
    raise AssertionError("a session with people in it stopped to load a model")


def haikus_answer(stop_reason: str, translation: str, *, input_tokens: int, output_tokens: int) -> httpx2.Response:
    """Anthropic's answer translating three words as one clause, `translation`, ended for `stop_reason`."""
    form = {"clauses": [{"last_word": 3, "translation": translation}]}
    return httpx2.Response(
        200,
        json={
            "content": [{"type": "tool_use", "name": "show_clauses", "input": form}],
            "stop_reason": stop_reason,
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        },
    )


class TestNamingAVoice:
    @played
    async def test_a_name_shows_on_every_phone_and_a_voice_renamed_or_named_as_another_is_one_person(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", ROOM),
            Said("Bob", 5.0, "yes please", ROOM),
            Said("Ann", 9.0, "first the hall", ROOM),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(15)
            await guest.name_voice(1, "Anm")
            await session.play_for(1)

            assert names_kept(front_desk) == ["Anm"]

            await guest.name_voice(1, "Ann")
            await session.play_for(1)

            for phone in (host, guest):
                assert who_said(phone) == [
                    ("Ann", "shall we start"),
                    ("Voice 2", "yes please"),
                    ("Ann", "first the hall"),
                ]
            assert names_kept(front_desk) == ["Ann"]

            # The same name but for a capital and a space.
            await host.name_voice(2, "ann ")
            await session.play_for(1)

            for phone in (host, guest):
                assert len({bubble.voice for bubble in phone.screen.bubbles}) == 1
                assert {name.lower() for name, _ in who_said(phone)} == {"ann"}
            assert [name.lower() for name in names_kept(front_desk)] == ["ann"]

    @played
    async def test_a_voice_renamed_or_forgotten_elsewhere_meanwhile_stays_so(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", ROOM),
            Said("Ann", 9.0, "with the hall then", ROOM),
            Said("Ann", 17.0, "and the food", ROOM),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(7)
            await host.name_voice(1, "Ann")
            await session.play_for(1)
            ((voice_id, kept),) = front_desk.voices_kept.items()
            front_desk.voices_kept[voice_id] = EnrolledVoice(voice_id, "Annie", kept.voiceprint)
            await session.play_for(7)

            assert who_said(host) == [("Annie", "shall we start"), ("Annie", "with the hall then")]
            assert names_kept(front_desk) == ["Annie"]

            front_desk.voices_kept.clear()
            await session.play_for(10)

            assert all_words(host) == "shall we start with the hall then and the food"
            assert names_kept(front_desk) == []

    @played
    async def test_the_last_of_two_quick_names_is_kept_though_the_answer_to_the_first_was_lost(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", ROOM)]
        desk = Desk()
        async with a_session(script, front_desk=desk.reached_by_a_session()) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(7)
            desk.answers_are_lost = True
            await host.name_voice(1, "Anm")
            await session.play_for(1)
            desk.answers_are_lost = False
            await host.name_voice(1, "Ann")
            await session.play_for(20)

            assert [kept.voice.name for kept in desk.kept.values()] == ["Ann"]
            assert who_said(host) == [("Ann", "shall we start")]

    @played
    async def test_one_of_two_people_remembered_under_one_name_can_be_renamed(self) -> None:
        # Two sessions of the Group ran at once, and in each a new voice was named Ann.
        front_desk = FakeFrontDesk()
        for person in ("Ann", "Bob"):
            script, meanwhile = [Said(person, 1.0, "shall we start", ROOM)], FakeFrontDesk()
            async with a_session(script, front_desk=meanwhile) as session:
                host = await the_host(session)
                await host.tap(sound_at(script, "host"))
                await session.play_for(7)
                await host.name_voice(1, "Ann")
                await session.play_for(1)
            front_desk.voices_kept |= meanwhile.voices_kept
        script = [
            Said("Ann", 1.0, "good morning", ROOM),
            Said("Bob", 5.0, "morning to you", ROOM),
            Said("Ann", 12.0, "shall we start", ROOM),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(10)
            await host.name_voice(2, "Anna")
            await session.play_for(12)

            assert who_said(host) == [
                ("Ann", "good morning"),
                ("Anna", "morning to you"),
                ("Ann", "shall we start"),
            ]

    @played
    async def test_when_the_groups_voices_cant_be_read_the_host_alone_is_told_and_nothing_it_remembers_is_changed(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "shall we start", ROOM)]
        front_desk = FakeFrontDesk()
        front_desk.reachable = False
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            front_desk.reachable = True
            await host.tap(sound_at(script, "host"))
            await session.play_for(7)
            await host.name_voice(1, "Ann")
            await session.play_for(10)

            assert (len(told(host, VoicesNotRead)), len(told(guest, VoicesNotRead))) == (1, 0)
            assert who_said(guest) == [("Ann", "shall we start")]
            assert names_kept(front_desk) == []


class TestBeingRecognised:
    @played
    async def test_a_person_named_last_time_has_their_name_from_their_first_bubble_however_they_speak(self) -> None:
        front_desk = FakeFrontDesk()
        last_time = [
            Said("Ann", 1.0, "shall we start", ROOM),
            Said("Bob", 4.0, "yes please", ROOM),
            Said("Ann", 7.0, "first we book the hall", ROOM),
        ]
        async with a_session(last_time, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(last_time, "host"))
            await session.play_for(13)
            await host.name_voice(1, "Ann")
            await host.end_session()
            await session.ended()

        # Ann by the Host's Phone and Bob by the Guest's: she talks in short turns her voiceprint is unsure of, some so soft
        # that only the far Phone hears them, and in long ones he may be murmuring over.
        near_ann, near_bob, only_far = {"host": 0.1, "guest": 0.05}, {"host": 0.05, "guest": 0.1}, {"guest": 0.05}
        script = [
            Said("Ann", 1.0, "good morning", near_ann),
            Said(
                "Bob", 3.5, "morning to you and now I will talk a long while about the weather and the news", near_bob
            ),
            Said("Ann", 14.5, "yes", only_far, voice_unsure=True),
            Said("Ann", 16.5, "right", near_ann, voice_unsure=True),
            Said("Ann", 18.5, "so the plan for today is simple", near_ann, murmured_over=0.4),
            Said("Bob", 23.5, "fine by me", near_bob),
            Said("Ann", 26.5, "well", near_ann, voice_unsure=True),
            Said("Ann", 28.5, "that is all for now", only_far),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await guest.tap(sound_at(script, "guest"))
            names_shown: dict[int, set[str]] = {}
            while session.now < 37:
                await session.play_for(0.5)
                for bubble, (name, _) in zip(guest.screen.bubbles, who_said(guest), strict=True):
                    if bubble.voice is not None:
                        names_shown.setdefault(bubble.id, set()).add(name)

            assert who_said(guest) == [
                ("Ann", "good morning"),
                ("Voice 2", "morning to you and now I will talk a long while about the weather and the news"),
                ("Ann", "yes"),
                ("Ann", "right"),
                ("Ann", "so the plan for today is simple"),
                ("Voice 2", "fine by me"),
                ("Ann", "well"),
                ("Ann", "that is all for now"),
            ]
            # None ever showed another.
            assert all(len(names) == 1 for names in names_shown.values())


class TestGettingBackIn:
    @played
    async def test_a_key_lets_a_phone_in_again_and_again_and_any_other_key_never(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            with pytest.raises(NotLetIn):
                await session.arrive("stranger", "a key of another session")
            host, guest = await the_host(session), await a_guest(session)
            await host.leave()
            # Credits run low while the Host's Phone is away, and are bought once it is back.
            front_desk.orders = Orders(credits_low=True, end=False)
            await session.play_for(11)
            back = await the_host(session, name="host again")
            await session.play_for(11)
            front_desk.orders = Orders(credits_low=False, end=False)
            await session.play_for(11)

            assert told(host, HostsCredits) == [HostsCredits(low=False)]
            assert told(back, HostsCredits) == [HostsCredits(low=True), HostsCredits(low=False)]
            assert told(guest, HostsCredits) == []

    @played
    async def test_a_phone_back_within_a_minute_misses_nothing_though_another_read_its_language_for_a_moment(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM), Said("Ann", 15.0, "shall we begin.", ROOM)]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(4)
            await guest.leave()
            await session.play_for(4)
            passing = await a_guest(session, "kor_Hang", name="third")
            await session.play_for(3)
            await passing.choose("eng_Latn")
            await session.play_for(19)
            back = await a_guest(session, "kor_Hang", name="guest again")

            assert shown(back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] SHALL WE BEGIN."]

    @played
    async def test_words_still_being_heard_as_every_phone_drops_are_in_a_known_language_once_they_are_back(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM), Said("Ben", 4.6, "the train leaves at nine.", ROOM)]
        listener = LateListener(FakeListener(script, ("the Listener's fake",)))
        async with a_session(listener=listener) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(6)
            listener.answers.clear()
            await session.play_for(3)
            await host.leave()
            await guest.leave()
            listener.answers.set()
            await session.play_for(8)
            host_back = await the_host(session, "eng_Latn", name="host again")
            guest_back = await a_guest(session, "kor_Hang", name="guest again")

            assert shown(host_back) == ["good morning everyone.", "the train leaves at nine."]
            assert shown(guest_back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] THE TRAIN LEAVES AT NINE."]

    @played
    async def test_a_minute_after_its_last_reader_left_a_language_is_translated_no_more_until_one_is_back(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            # Still being said as the minute ends, at 64 s.
            Said("Ann", 57.0, "we begin. then we go on talking for a while with no pause for breath at all.", ROOM),
            Said("Ann", 75.0, "nobody reads this.", ROOM),
            Said("Ann", 95.0, "welcome back.", ROOM),
        ]
        translator = FakeTranslator(SteppedClock(), 0)
        async with a_session(script, translator=translator) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(4)
            await guest.leave()
            await session.play_for(86)
            back = await a_guest(session, "kor_Hang", name="guest again")

            assert shown(back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] WE BEGIN."]

            await session.play_for(12)

            assert shown(back)[2:] == ["[kor_Hang] WELCOME BACK."]
            # What the Host paid for.
            assert [" ".join(request.speech) for request in translator.requests] == [
                "good morning everyone.",
                "we begin.",
                "welcome back.",
            ]


class TestEnding:
    @played
    async def test_the_host_alone_ends_it_for_everyone_and_the_last_name_and_the_bill_reach_a_front_desk_that_was_away(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM)]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(9)
            await guest.end_session()
            await session.play_for(1)

            assert not has_ended_on(host)

            front_desk.reachable = False
            await host.name_voice(1, "Ann")
            await host.end_session()

            assert has_ended_on(host)
            assert has_ended_on(guest)

            late = await a_guest(session, name="third")

            assert has_ended_on(late)

            await session.play_for(MINUTE)

            assert not session.over

            front_desk.reachable = True
            await session.ended()

            last = front_desk.heard[-1]
            assert last.ended_ago is not None
            assert MINUTE <= last.ended_ago.total_seconds() <= MINUTE + 5
            # One translation, of 1,000 tokens read and 200 written.
            assert (last.haiku.input_tokens, last.haiku.output_tokens) == (1000, 200)
            assert names_kept(front_desk) == ["Ann"]

    @played
    async def test_an_end_nobody_answers_keeps_the_gpu_for_4_minutes_and_no_longer(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            host = await the_host(session)
            front_desk.reachable = False
            await host.end_session()
            await session.play_for(4 * MINUTE - 1)

            assert not session.over

            await session.play_for(2)

            assert session.over

    @played
    async def test_a_voice_that_cant_be_saved_never_holds_up_the_report_that_stops_the_bill(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", ROOM)]
        desk = Desk()
        async with a_session(script, front_desk=desk.reached_by_a_session()) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(7)
            desk.fails_to_keep_voices = True
            await host.name_voice(1, "Ann")
            await host.end_session()
            await session.play_for(1)

            assert desk.calls[-1].ended_ago is not None

            await session.ended()

    @played
    async def test_once_ended_nothing_said_is_translated_or_told_while_it_waits_to_save_a_voice(self) -> None:
        script = [Said("Ann", 1.0 + 6 * number, f"this is point {number}.", ROOM) for number in range(8)]
        desk, translator = Desk(), FakeTranslator(SteppedClock(), 0)
        async with a_session(script, front_desk=desk.reached_by_a_session(), translator=translator) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(12)
            desk.fails_to_keep_voices = True
            await host.name_voice(1, "Ann")
            await host.end_session()
            # Voicewell pays for what is translated after the bill is reported.
            paid_for = len(translator.requests)
            await session.play_for(MINUTE)

            assert not session.over
            assert len(translator.requests) == paid_for
            for phone in (host, guest):
                assert isinstance(phone.received[-1].message, SessionEnded)

    @played
    async def test_a_session_that_can_no_longer_hear_ends_as_any_other(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM)]
        front_desk = FakeFrontDesk()
        # At 14 s.
        async with a_session(script, front_desk=front_desk, hearing_fails_at_beat=7) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(9)
            await guest.name_voice(1, "Ann")

            assert not has_ended_on(host)

            await session.play_for(6)

            assert has_ended_on(host)
            assert has_ended_on(guest)
            assert session.over
            assert front_desk.heard[-1].ended_ago is not None
            assert front_desk.heard[-1].haiku.input_tokens == 1000
            assert names_kept(front_desk) == ["Ann"]

    @played
    async def test_it_ends_itself_before_runpod_stops_its_gpu(self) -> None:
        async with a_session() as session:
            host = await the_host(session)
            # The Front desk asks for its end 1 h 55 min from now.
            await session.play_for(115 * MINUTE - 1)

            assert not has_ended_on(host)

            await session.play_for(2)

            assert has_ended_on(host)
            assert session.over

    @played
    async def test_it_ends_5_minutes_after_its_last_phone_left_unless_one_is_back(self) -> None:
        async with a_session() as session:
            host = await the_host(session)
            await session.play_for(6 * MINUTE)
            await host.leave()
            await session.play_for(5 * MINUTE - 1)
            back = await the_host(session, name="host again")
            await session.play_for(6 * MINUTE)

            assert not session.over

            await back.leave()
            await session.play_for(5 * MINUTE - 1)

            assert not session.over

            await session.play_for(2)

            assert session.over

    @played
    async def test_the_front_desk_can_end_it(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            front_desk.orders = Orders(credits_low=False, end=True)
            await session.play_for(11)

            assert has_ended_on(host)
            assert has_ended_on(guest)
            assert session.over
            assert front_desk.heard[-1].ended_ago is not None


class TestTheProgramOnItsGpu:
    @played
    async def test_it_serves_phones_over_the_web_a_broken_one_failing_alone_and_exits_once_the_session_has_ended(
        self,
    ) -> None:
        listener = FakeListener([Said("Ann", 5.0, "shall we start", ROOM)], ("the Listener's fake",))
        desk = Desk()
        async with asyncio.TaskGroup() as running:
            desk_port, port = await a_free_port(), await a_free_port()
            front_desk = uvicorn.Server(uvicorn.Config(desk.web, port=desk_port, log_level="warning"))
            running.create_task(front_desk.serve())
            while not front_desk.started:  # noqa: ASYNC110  # uvicorn says that it serves in no other way
                await asyncio.sleep(0.01)
            order = dataclasses.replace(
                an_order(SteppedClock()), front_desk_address=f"http://127.0.0.1:{desk_port}", end_by=FAR_OFF
            )
            program = running.create_task(main.serve(order, as_shipped(), listener, port))
            # It calls in once it can let Phones in.
            await desk.called.wait()

            address = f"ws://127.0.0.1:{port}"
            stranger = await websockets.connect(address + TEXT_PATH)
            await stranger.send(written(Arrived("a key of another session")))
            with pytest.raises(websockets.ConnectionClosed) as refused:
                await stranger.recv()
            assert refused.value.rcvd is not None
            assert refused.value.rcvd.code == NOT_LET_IN

            host, hosts_audio_key = await arrived_over_the_web(address, order.host_key)
            guest, guests_audio_key = await arrived_over_the_web(address, order.guest_key)
            first = await tapped_over_the_web(address, hosts_audio_key, "host")
            running.create_task(sends_noise(first))
            broken = await tapped_over_the_web(address, guests_audio_key, "guest")
            await broken.send(b"odd")
            await asyncio.wait_for(broken.wait_closed(), 10)
            # The Host's Phone taps again, its last Recording still sending.
            again = await tapped_over_the_web(address, hosts_audio_key, "host again")
            running.create_task(sends_noise(again))
            await asyncio.wait_for(first.wait_closed(), 10)

            for phone in (host, guest):
                assert await asyncio.wait_for(first_words(phone), 30) == ("shall", "we", "start")

            await host.send(written(EndSession()))
            for phone in (host, guest):
                await asyncio.wait_for(until_told(phone, SessionEnded), 10)
            # Neither Phone lets go of its connections.
            await asyncio.wait_for(program, 20)

            assert desk.calls[0].ended_ago is None
            assert desk.calls[-1].ended_ago is not None

            front_desk.should_exit = True


# Past the end of any test that runs on the machine's own clock.
FAR_OFF = datetime(2100, 1, 1, tzinfo=UTC)


async def a_free_port() -> int:
    async with await asyncio.start_server(lambda *_: None, "127.0.0.1", 0) as server:
        port: int = server.sockets[0].getsockname()[1]
        return port


async def arrived_over_the_web(address: str, key: str) -> tuple[websockets.ClientConnection, str]:
    """A Phone's text connection, let in with `key` and reading English, and the audio key it was given."""
    text = await websockets.connect(address + TEXT_PATH)
    await text.send(written(Arrived(key)))
    let_in = read_exactly(str(await text.recv()), ToPhone)
    assert isinstance(let_in, LetIn)
    await text.send(written(LanguageChosen("eng_Latn")))
    return text, let_in.audio_key


async def tapped_over_the_web(address: str, audio_key: str, recording: str) -> websockets.ClientConnection:
    """The audio connection of a Recording just begun."""
    audio = await websockets.connect(address + AUDIO_PATH)
    await audio.send(written(TappedToRecord(audio_key, 16_000, 0.0, recording)))
    return audio


async def sends_noise(audio: websockets.ClientConnection) -> None:
    """Sends a tenth of a second of noise, loud enough for a word, each tenth of a second until the session closes `audio`."""
    noise = np.random.default_rng(0).normal(0, 3000, 1600).astype(np.int16).tobytes()
    with contextlib.suppress(websockets.ConnectionClosed):
        while True:
            await audio.send(noise)
            await asyncio.sleep(0.1)


async def until_told[Told: ToPhone](text: websockets.ClientConnection, kind: type[Told]) -> Told:
    """The next message of `kind` told on `text`."""
    while True:
        message = read_exactly(str(await text.recv()), ToPhone)
        if isinstance(message, kind):
            return message


async def first_words(text: websockets.ClientConnection) -> tuple[str, ...]:
    """The words of the first Bubble to end on `text`."""
    while (bubble := await until_told(text, Bubble)).partial or not bubble.voice:
        pass
    return bubble.final


class LateListener:
    """`listener`, giving no answer while `answers` isn't set, as a GPU takes a while to hear."""

    def __init__(self, listener: Listener) -> None:
        self._listener = listener
        self.answers = asyncio.Event()
        self.answers.set()
        self.builds = listener.builds

    async def hear(self, windows: Sequence[Window]) -> Trip:
        trip = await self._listener.hear(windows)
        await self.answers.wait()
        return trip


class TurnsListener:
    """Hears no words but, on every Phone alike, four people taking many short Turns."""

    TURNS_A_BEAT = 100
    builds: tuple[str, ...] = ("a Listener of Turns alone",)

    async def hear(self, windows: Sequence[Window]) -> Trip:
        return Trip([Heard(window.phone, (), self._turns(window.beat), ()) for window in windows], None)

    def _turns(self, beat: int) -> tuple[SpeakerTurn, ...]:
        each = 2 / self.TURNS_A_BEAT
        starts = [2 * beat - 3 + number * each for number in range(self.TURNS_A_BEAT)]
        return tuple(
            SpeakerTurn(number % 4, start, start + each / 2, Voiceprint(tuple(np.eye(4)[number % 4])))
            for number, start in enumerate(starts)
        )


class Desk:
    """The Front desk's end of the link, as a session reaches it over the web, for a session's own Group."""

    def __init__(self) -> None:
        self.answers_are_lost = False
        self.fails_to_keep_voices = False
        self.calls: list[SessionNow] = []
        self.called = asyncio.Event()
        self.kept: dict[str, KeptVoice] = {}
        self.web = Starlette(routes=desk_end(self, b""))

    def reached_by_a_session(self) -> FrontDeskOverTheWeb:
        """A session's port to it, in memory."""
        return FrontDeskOverTheWeb(an_order(SteppedClock()), lambda: _Line(self))

    def carrying(self, session_secret: str) -> str | None:
        return session_secret if session_secret == an_order(SteppedClock()).session_secret else None

    def may_have_the_code(self, _session: str) -> bool:
        return False

    def heard_from(self, _session: str, now: SessionNow) -> Orders:
        self.calls.append(now)
        self.called.set()
        return Orders(credits_low=False, end=False)

    def voices(self, _session: str) -> tuple[KeptVoice, ...]:
        return tuple(self.kept.values())

    def change_voice(self, _session: str, change: VoiceChange) -> KeptVoice | VoiceForgotten:
        if self.fails_to_keep_voices:
            raise OSError("the disk is full")
        assert isinstance(change, KeepVoice), "no test here has a voice forgotten"
        kept = self.kept.get(change.voice.id)
        if kept is None or kept.version == change.version:
            self.kept[change.voice.id] = KeptVoice(change.voice, 1 if kept is None else kept.version + 1)
        return self.kept[change.voice.id]


class _Line(httpx2.AsyncBaseTransport):
    """One ask to `desk`, whose answer may be lost on its way back."""

    def __init__(self, desk: Desk) -> None:
        self._desk = desk
        self._answers = httpx2.ASGITransport(app=desk.web, raise_app_exceptions=False)

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        answer = await self._answers.handle_async_request(request)
        if self._desk.answers_are_lost:
            raise httpx2.ReadError("the answer was lost")
        return answer
