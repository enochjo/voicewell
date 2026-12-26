import asyncio
import functools
import gc
import time
from collections.abc import Callable, Coroutine, Sequence
from contextlib import AbstractAsyncContextManager

import numpy as np
import numpy.typing as npt
import pytest
import torch

from voicewell.played_table import AnsweredAfter, Phone, SimulatedPhone, Table, table
from voicewell.session import HowPlayed, Outside, as_shipped
from voicewell.session.bubbles.punctuator import Punctuator, WordsAsHeard
from voicewell.session.bubbles.translator import MeteredTranslator
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing import Listener
from voicewell.session.hearing.listener import Heard, SpeakerTurn, Trip, Voiceprint, Window
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.messages import Bubble, SessionEnded, ToPhone
from voicewell.session.transcript import NothingRemembered
from voicewell.shared.clock.stepped import SettlingLoop, SteppedClock
from voicewell.shared.desk_link import FrontDesk
from voicewell.shared.desk_link.fake import FakeFrontDesk

MEMORY_MB = 1520

ROOM = {name: 0.1 for phone in ("host", "guest", "third") for name in (phone, f"{phone} again")}
MINUTE = 60.0


def played[**P](situation: Callable[P, Coroutine[object, object, None]]) -> Callable[P, None]:

    @functools.wraps(situation)
    def test(*args: P.args, **kwargs: P.kwargs) -> None:
        asyncio.run(situation(*args, **kwargs), loop_factory=SettlingLoop)

    return test


def answering(translator: MeteredTranslator, after: float = 0.3) -> Callable[[SteppedClock], MeteredTranslator]:
    return lambda clock: AnsweredAfter(after, translator, clock)


def a_session(
    heard: Sequence[Said] | Listener = (),
    *,
    front_desk: FrontDesk | None = None,
    translator: Callable[[SteppedClock], MeteredTranslator] | None = None,
    how: HowPlayed | None = None,
    punctuator: Punctuator | None = None,
) -> AbstractAsyncContextManager[Table]:
    listener = FakeListener(heard, ("the Listener's fake",)) if isinstance(heard, Sequence) else heard
    translated = translator or answering(FakeTranslator(SteppedClock(), 0))

    def outside(clock: SteppedClock) -> Outside:
        desk = front_desk or FakeFrontDesk()
        return Outside(listener, translated(clock), desk, clock, NothingRemembered(), punctuator or WordsAsHeard())

    return table(outside, how or as_shipped())


async def the_host(session: Table, reads: str = "eng_Latn", *, name: str = "host") -> Phone:
    phone = await session.arrive(name, key=session.order.host_key)
    await phone.choose(reads)
    return phone


async def a_guest(
    session: Table, reads: str = "eng_Latn", *, name: str = "guest", simulated: SimulatedPhone | None = None
) -> Phone:
    phone = await session.arrive(
        name, key=session.order.guest_key, simulated=simulated or SimulatedPhone(clock_offset=55.0)
    )
    await phone.choose(reads)
    return phone


def muted(_first: int, moments: npt.NDArray[np.float64]) -> npt.NDArray[np.int16]:
    return np.zeros(len(moments), dtype=np.int16)


def shown(phone: Phone) -> list[str]:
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
    screen = phone.screen
    return [
        ("nobody yet" if bubble.voice is None else screen.names.get(bubble.voice, f"Voice {bubble.voice}"), words)
        for bubble, words in zip(screen.bubbles, shown(phone), strict=True)
    ]


def all_words(phone: Phone) -> str:
    return " ".join(shown(phone))


def told[Told: ToPhone](phone: Phone, kind: type[Told]) -> list[Told]:
    return [each.message for each in phone.received if isinstance(each.message, kind)]


def has_ended_on(phone: Phone) -> bool:
    return bool(told(phone, SessionEnded))


def names_kept(front_desk: FakeFrontDesk) -> list[str]:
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
        self, order: tuple[str, ...], muted_phone: str | None, *, dies: bool
    ) -> None:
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

    @played
    async def test_a_bubble_loses_no_word_as_those_on_both_sides_of_a_pause_within_it_become_final(self) -> None:
        script = [Said("Ann", 3.25, "so yes", ROOM), Said("Ann", 5.15, "then we begin with the hall", ROOM)]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(14)

            words_shown = [len(bubble.final) + len(bubble.partial) for bubble in told(host, Bubble)]
            assert words_shown == sorted(words_shown)
            assert shown(host) == ["so yes then we begin with the hall"]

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

    @played
    async def test_the_first_persons_words_stay_theirs_when_a_second_starts_to_speak(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone shall we start", ROOM)]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(5)
            script.append(Said("Bob", 5.0, "yes we are all here", ROOM))
            await session.play_for(10)

            assert who_said(host) == [
                ("Voice 1", "good morning everyone shall we start"),
                ("Voice 2", "yes we are all here"),
            ]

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

    @pytest.mark.parametrize("stops", [True, False])
    @pytest.mark.parametrize("round_trips", [(0.02, 0.05), (0.2, 0.3)])
    @played
    async def test_a_phone_whose_sound_can_be_matched_to_no_other_as_the_rest_are_muted_is_soon_heard(
        self, *, stops: bool, round_trips: tuple[float, float]
    ) -> None:
        script = [Said("Ann", 8.0, "shall we start", {"guest": 0.1})]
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

            assert sound_held() - before < 1_000_000

    @played
    async def test_four_phones_are_still_heard_faster_than_people_talk_after_two_hours_of_turns(self) -> None:
        async with a_session(TurnsListener()) as session:
            phones = [
                await the_host(session),
                *[await a_guest(session, name=name) for name in ("guest", "third", "last")],
            ]
            for phone in phones:
                await phone.tap(muted)
            await session.play_for(3600 / TurnsListener.TURNS_A_BEAT * 2)
            began = time.process_time()
            await session.play_for(4)

            assert time.process_time() - began < 1


def sound_held() -> int:
    gc.collect()
    held = [each.untyped_storage() for each in gc.get_objects() if type(each) is torch.Tensor]
    return sum({storage.data_ptr(): storage.nbytes() for storage in held}.values())


class TurnsListener:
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
