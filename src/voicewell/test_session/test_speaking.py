import asyncio
import gc
from collections.abc import Mapping, Sequence

import numpy as np
import numpy.typing as npt
import pytest
import torch

from voicewell.session.listener.fake import FakeListener, Said, sound_at
from voicewell.test_session.playing import (
    EVERY_PHONE,
    MINUTE,
    a_guest,
    a_session,
    all_words,
    heard_by_two,
    played,
    shown,
    the_host,
    the_host_hearing,
    who_said,
)

SOUND_KEPT_WHILE_NOBODY_TALKS_BYTES = 2_000_000
TEN_SECONDS_OF_SPEECH_BYTES = 320_000


def muted(moments: npt.NDArray[np.float64]) -> npt.NDArray[np.int16]:
    return np.zeros(len(moments), dtype=np.int16)


def humming(moments: npt.NDArray[np.float64]) -> npt.NDArray[np.int16]:
    return (3000 * np.sin(2 * np.pi * 200 * moments)).astype(np.int16)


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
    async def test_all_said_is_heard_once_while_phones_pause_and_tap_again(
        self, order: tuple[str, ...], muted_phone: str | None, *, dies: bool
    ) -> None:
        said = [
            "one two three four",
            "red green blue white",
            "monday tuesday wednesday thursday",
            "up down left right",
            "spring summer autumn winter",
        ]
        script = [Said("Ann", 2.0 + 6 * number, words, EVERY_PHONE) for number, words in enumerate(said)]
        async with a_session(script) as session:
            phones = {
                "host": await the_host(session),
                "guest": await a_guest(session),
                "third": await a_guest(session, name="third"),
            }
            for name in order:
                await phones[name].tap(muted if name == muted_phone else sound_at(script, name))
                await session.play_for(0.4)
            await session.play_for(5.3 - session.now)
            for name in order:
                if not dies:
                    await phones[name].stop_recording()
                await phones[name].tap(muted if name == muted_phone else sound_at(script, f"{name} 2"))
                await session.play_for(6)
            await session.play_for(12)

            assert all_words(phones["host"]) == " ".join(said)

    @pytest.mark.parametrize("noticed", ["soon", "late"])
    @played
    async def test_a_lone_phone_that_lost_its_connection_is_heard_as_soon_as_it_is_back(self, noticed: str) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 14.0, "are you there", EVERY_PHONE),
            Said("Ann", 40.0, "still here", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=8)
            await host.lose_signal()
            back = await the_host(session, name="host 2")
            await back.tap(sound_at(script, "host 2"))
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
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 4.3, "shall we start", EVERY_PHONE),
            Said("Ann", 12.0, "right then", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=4)
            await host.lose_signal()
            await session.play_for(2.6)
            await host.tap(sound_at(script, "host 2"))
            await session.play_for(0.3)
            await host.regain_signal()
            await session.play_for(12)

            assert all_words(host) == "good morning everyone shall we start right then"

    @pytest.mark.parametrize(
        ("ann_heard_by", "bobs"),
        [
            (EVERY_PHONE, Said("Bob", 3.0, "not until nine tomorrow", EVERY_PHONE)),
            (EVERY_PHONE, Said("Bob", 1.5, "yes of", EVERY_PHONE)),
            (
                {"host": 0.1, "guest": 0.02},
                Said("Bob", 1.0, "not until nine tomorrow at noon", {"host": 0.02, "guest": 0.1}),
            ),
        ],
    )
    @played
    async def test_who_talks_over_another_leaves_all_each_said_captioned(
        self, ann_heard_by: Mapping[str, float], bobs: Said
    ) -> None:
        script = [Said("Ann", 1.0, "we will meet in the hall", ann_heard_by), bobs]
        async with a_session(script) as session:
            two = await heard_by_two(session, script)
            await session.play_for(12)

            anns, bobs_own = two.host.screen.bubbles
            assert {bubble.progress for bubble in (anns, bobs_own)} == {"written"}
            assert {"we", "will", "meet", "in", "the", "hall"} <= set(anns.caption.split())
            assert set(bobs.words.split()) <= set(bobs_own.caption.split())

    @played
    async def test_who_talks_on_without_a_pause_is_read_after_14_seconds_and_the_rest_in_a_second_bubble(self) -> None:
        first_14_seconds = (
            "last summer we drove all the way down to the coast with two dogs and a tent "
            "that nobody had ever put up before we finally got there"
        )
        the_rest = "then it rained for three days so we slept in the car"
        script = [Said("Ann", 1.0, f"{first_14_seconds} {the_rest}", EVERY_PHONE)]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=18)

            assert shown(host) == [first_14_seconds, "…"]

            await session.play_for(9)

            assert shown(host) == [first_14_seconds, the_rest]

    @played
    async def test_who_carries_on_9_seconds_after_they_began_leaves_the_caption_already_read_as_it_is(self) -> None:
        long = "we could start with the hall and then move every chair before lunch because rain is coming"
        script = [Said("Ann", 1.0, long, EVERY_PHONE), Said("Ann", 10.3, "in from the sea", EVERY_PHONE)]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=16)

            assert shown(host) == [long, "in from the sea"]

    @pytest.mark.parametrize("recording", [["host"], ["host", "guest"]])
    @pytest.mark.parametrize(("replies_at", "goes_on_at"), [(4.3, 5.0), (4.0, 4.5)])
    @played
    async def test_a_quick_reply_shows_between_what_the_other_said_before_and_after_it(
        self, replies_at: float, goes_on_at: float, recording: Sequence[str]
    ) -> None:
        script = [
            Said("Ann", 1.0, "do you want tea or coffee", EVERY_PHONE),
            Said("Bob", replies_at, "tea", EVERY_PHONE),
            Said("Ann", goes_on_at, "and you", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            phones = {"host": await the_host(session), "guest": await a_guest(session)}
            for name in recording:
                await phones[name].tap(sound_at(script, name))
            await session.play_for(12)

            assert who_said(phones["host"]) == [
                ("Voice 1", "do you want tea or coffee"),
                ("Voice 2", "tea"),
                ("Voice 1", "and you"),
            ]

    @played
    async def test_a_quick_reply_shows_though_the_diarizer_cant_tell_whose_it_is(self) -> None:
        script = [
            Said("Ann", 1.0, "i will bring rice for twenty people", EVERY_PHONE),
            Said("Bob", 4.6, "twenty", EVERY_PHONE, diarizer_is_torn=True),
            Said("Ann", 5.2, "yes because the children are coming too", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=14)

            assert shown(host) == [
                "i will bring rice for twenty people",
                "twenty",
                "yes because the children are coming too",
            ]

    @played
    async def test_a_sentence_stays_whole_though_the_diarizer_wavers_in_the_middle(self) -> None:
        words = "i will bring rice for twenty people"
        script = [Said("Ann", 1.0, words, EVERY_PHONE, diarizer_is_torn_at=2.5)]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=10)

            assert shown(host) == [words]

    @played
    async def test_who_talks_over_the_end_of_a_turn_keeps_their_own_voice(self) -> None:
        script = [
            Said("Ann", 1.0, "we will all meet tomorrow", EVERY_PHONE),
            Said("Bob", 6.0, "the bus leaves the station at nine", 0.04),
            Said("Ann", 11.0, "then we should pack tonight and sleep early", EVERY_PHONE),
            Said("Bob", 13.0, "yes and bring some water too", 0.04),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=20)

            assert [voice for voice, _words in who_said(host)] == ["Voice 1", "Voice 2", "Voice 1", "Voice 2"]

    @pytest.mark.parametrize("bob", ["no no", "where is my other shoe now then please"])
    @played
    async def test_two_people_talking_at_once_near_different_phones_are_both_read(self, bob: str) -> None:
        ann = "we will all meet in the big hall tomorrow at nine for the whole morning"
        script = [Said("Ann", 4.0, ann, {"host": 0.1}), Said("Bob", 7.0, bob, {"guest": 0.1})]
        async with a_session(script) as session:
            two = await heard_by_two(session, script, hiss=0.001)
            await session.play_for(20)

            assert sorted(shown(two.host)) == sorted([ann, bob])

    @pytest.mark.parametrize("on_at", [2.8, 3.1, 3.2, 4.5])
    @played
    async def test_everyone_is_still_read_whenever_a_second_mic_is_turned_on(self, on_at: float) -> None:
        script = [
            Said("Ann", 3.0, "we could start with the hall", EVERY_PHONE),
            Said("Bob", 9.0, "and then move the chairs", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(on_at)
            await guest.tap(sound_at(script, "guest"))
            await session.play_for(16 - on_at)

            assert not session.over
            assert who_said(guest) == [
                ("Voice 1", "we could start with the hall"),
                ("Voice 2", "and then move the chairs"),
            ]

    @played
    async def test_a_word_shows_once_though_one_phones_sound_arrives_half_a_second_late(self) -> None:
        script = [Said("Ann", 1.0, "yes", {"host": 0.1}), Said("Ann", 1.5, "yes", {"guest": 0.1})]
        async with a_session(script) as session:
            two = await heard_by_two(session, script)
            await session.play_for(8)

            assert shown(two.host) == ["yes"]

    @played
    async def test_a_sentence_whose_phone_loses_its_signal_halfway_shows_once_through_another(self) -> None:
        words = "we will all meet in the big hall tomorrow at nine for the whole morning"
        script = [Said("Ann", 4.0, words, {"host": 0.1, "guest": 0.1})]
        async with a_session(script) as session:
            two = await heard_by_two(session, script, hiss=0.001)
            await session.play_for(7)
            await two.host.lose_signal()
            await session.play_for(12)

            assert shown(two.guest) == [words]

    @pytest.mark.parametrize("second_mic_on_after", [0.1, 0.7])
    @played
    async def test_a_sentence_two_phones_heard_stays_though_one_loses_its_signal_just_after(
        self, second_mic_on_after: float
    ) -> None:
        script = [
            Said("Ann", 1.0, "we will meet in the hall", EVERY_PHONE),
            Said("Bob", 9.0, "and then have lunch there", {"guest": 0.1}),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(second_mic_on_after)
            await guest.tap(sound_at(script, "guest"))
            await session.play_for(4.8 - second_mic_on_after)
            await host.lose_signal()
            await session.play_for(12)

            assert shown(guest) == ["we will meet in the hall", "and then have lunch there"]

            await host.regain_signal()
            await session.play_for(4)

            assert shown(guest) == ["we will meet in the hall", "and then have lunch there"]

    @pytest.mark.parametrize("late", [0.0, 0.5])
    @played
    async def test_what_the_phone_listened_through_barely_hears_is_read_from_one_that_heard_it_well(
        self, late: float
    ) -> None:
        script = [
            Said("Ann", 1.0, "we will meet in the hall", EVERY_PHONE),
            Said("Bob", 7.0, "not until nine", {"host": 0.009}),
            Said("Bob", 7.0 + late, "not until nine", {"guest": 0.1}),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script, hiss=0.001)
            await session.play_for(14)

            assert shown(two.host) == ["we will meet in the hall", "not until nine"]

    @played
    async def test_the_words_shown_as_heard_are_those_of_the_phone_that_heard_best(self) -> None:
        said = [Said("Ann", 1.0, "we will meet in the hall", {"host": 0.02, "guest": 0.1})]
        heard = [
            Said("Ann", 1.0, "we will eat in the hall", {"host": 0.02}),
            Said("Ann", 1.0, "we will meet in the hall", {"guest": 0.1}),
        ]
        async with a_session(heard) as session:
            host, guest = await the_host(session, "kor_Hang"), await a_guest(session)
            await host.tap(sound_at(said, "host"))
            await guest.tap(sound_at(said, "guest"))
            await session.play_for(9)

            assert [bubble.heard for bubble in host.screen.bubbles] == ["we will meet in the hall"]

    @played
    async def test_a_phone_that_misses_the_end_of_what_another_hears_adds_nothing_of_its_own(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet in the hall", EVERY_PHONE),
            Said("Ann", 4.0, "tomorrow at nine for the whole morning", {"host": 0.1}),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script, hiss=0.01)
            await session.play_for(14)

            assert shown(two.host) == ["we will meet in the hall tomorrow at nine for the whole morning"]

    @played
    async def test_who_carries_on_after_a_pause_is_read_at_the_pause_and_then_as_one_with_what_follows(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", EVERY_PHONE),
            Said("Ann", 3.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=5.3)

            assert all_words(host) == "we will meet in the …"

            await session.play_for(7)

            assert shown(host) == ["we will meet in the hall tomorrow at nine"]

    @pytest.mark.parametrize(
        ("recording", "leaving"), [(("host", "guest"), "host"), (("host", "guest"), "guest"), (("host",), "host")]
    )
    @played
    async def test_the_last_words_only_a_phone_that_leaves_heard_are_kept_under_their_voice(
        self, recording: tuple[str, ...], leaving: str
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 4.3, "shall we start", {leaving: 0.1}),
        ]
        async with a_session(script) as session:
            phones = {"host": await the_host(session), "guest": await a_guest(session)}
            reader = await a_guest(session, name="third")
            for name in recording:
                await phones[name].tap(sound_at(script, name))
            await session.play_for(6)
            await phones[leaving].leave()
            await session.play_for(6)

            assert who_said(reader) == [("Voice 1", "good morning everyone"), ("Voice 1", "shall we start")]

    @pytest.mark.parametrize("stops_after", [0.1, 1.0, 1.9])
    @played
    async def test_words_said_just_before_a_mic_is_turned_off_are_heard(self, stops_after: float) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 5.2, "shall we start", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(6.7 + stops_after)
            await host.stop_recording()
            await session.play_for(4)

            assert all_words(host) == "good morning everyone shall we start"

    @pytest.mark.parametrize("stops", [True, False])
    @played
    async def test_the_one_phone_that_hears_anything_is_heard_though_the_rest_are_muted(self, *, stops: bool) -> None:
        script = [Said("Ann", 8.0, "shall we start", {"guest": 0.1})]
        hears = sound_at([Said("Ann", 7.0, "hm hm hm hm hm hm hm", {"guest": 0.1})], "guest")
        async with a_session(script) as session:
            host = await the_host(session)
            guest = await a_guest(session)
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
            Said("Ann", 1.0, "good morning everyone.", EVERY_PHONE),
            Said("Ann", 8.0, "we begin with the hall.", EVERY_PHONE),
            Said("Ann", 14.0, "the food is late.", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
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
    async def test_what_a_phone_heard_without_a_signal_shows_once_when_it_is_back(self) -> None:
        only_the_guest = {"guest": 0.1}
        script = [
            Said("Ann", 1.0, "good morning everyone.", EVERY_PHONE),
            Said("Ann", 8.0, "we begin with the hall.", EVERY_PHONE),
            Said("Ben", 13.0, "is that all.", only_the_guest),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script)
            await session.play_for(6)
            await two.guest.lose_signal()
            await session.play_for(20)

            assert shown(two.host) == ["good morning everyone.", "we begin with the hall."]

            await two.guest.regain_signal()
            await session.play_for(4)

            assert shown(two.host) == [
                "good morning everyone.",
                "we begin with the hall.",
                "is that all.",
            ]

    @played
    async def test_a_phone_back_long_after_a_turn_the_others_hardly_heard_has_it_read(self) -> None:
        said = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ben", 13.0, "is that all for today", {"guest": 0.1}),
            Said("Ann", 45.0, "right then", EVERY_PHONE),
        ]
        faintly = [said[0], Said("Ben", 13.0, "is that all for today", {"host": 0.02}), said[2]]
        async with a_session(said) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(faintly, "host"))
            await guest.tap(sound_at(said, "guest"))
            await session.play_for(12)
            await guest.lose_signal()
            await session.play_for(25)
            await guest.regain_signal()
            await session.play_for(13)

            assert not session.over
            assert sorted(shown(host)) == ["good morning everyone", "is that all for today", "right then"]

    @played
    async def test_what_a_second_phone_sent_just_before_its_connection_died_is_heard(self) -> None:
        script = [Said("Ann", 1.0, "see you all tomorrow", {"guest": 0.1})]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(muted)
            await guest.tap(sound_at(script, "guest"))
            await session.play_for(0.5)
            await guest.lose_signal()
            await session.play_for(4)
            await guest.leave()
            await guest.regain_signal()
            await session.play_for(15)

            assert shown(host) == ["see you all tomorrow"]

    @played
    async def test_a_made_up_session_leaves_the_machines_other_cores_free(self) -> None:
        torch.set_num_threads(4)
        async with a_session([]):
            assert torch.get_num_threads() == 1

    @played
    async def test_sound_is_kept_only_while_someone_talks(
        self,
    ) -> None:
        words = (
            "last summer we drove all the way down to the coast with two dogs and a tent that nobody had put up before"
        )
        talks_at = 3 * (MINUTE + 1) + 1
        async with a_session([Said("Ann", talks_at, words, 0.1)]) as session:
            host = await the_host(session)
            before = sound_held()
            for _tap in range(3):
                await host.tap(muted)
                await session.play_for(MINUTE)

                assert sound_held() - before < SOUND_KEPT_WHILE_NOBODY_TALKS_BYTES

                await host.stop_recording()
                await session.play_for(1)

            assert sound_held() <= before

            await host.tap(humming)
            await session.play_for(11)

            assert sound_held() - before >= TEN_SECONDS_OF_SPEECH_BYTES


class TestOnAMachineThatFellBehind:
    @played
    @pytest.mark.parametrize("still_talking_or_done_at", [8, 12])
    async def test_who_carries_on_before_their_first_words_are_settled_is_settled_once_and_whole(
        self, still_talking_or_done_at: int
    ) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", EVERY_PHONE),
            Said("Ben", 4.0, "we will meet", EVERY_PHONE),
            Said("Ben", 6.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]
        listener = FakeListener(script)
        listener.has_time_to_settle = asyncio.Semaphore(0)
        async with a_session(listener) as session:
            host = await the_host_hearing(session, script, seconds=still_talking_or_done_at, reads="kor_Hang")
            listener.has_time_to_settle.release()
            await session.play_for(4)
            listener.has_time_to_settle.release()
            await session.play_for(1)

            assert shown(host) == ["[kor_Hang] SHALL WE START", "[kor_Hang] WE WILL MEET IN THE HALL TOMORROW AT NINE"]

    @played
    async def test_live_words_catch_up_at_once_with_all_that_was_said_meanwhile(self) -> None:
        script = [Said("Ann", 1.0, "one two three four five six seven eight nine ten", EVERY_PHONE)]
        listener = FakeListener(script)
        listener.has_time_for_live = asyncio.Semaphore(0)
        async with a_session(listener) as session:
            host = await the_host_hearing(session, script, seconds=5)
            for _ in range(2):
                listener.has_time_for_live.release()
            await session.play_for(0.1)

            assert host.screen.bubbles[0].heard == "one two three four five six seven eight"

    @played
    async def test_live_words_show_while_some_phone_always_has_sound_waiting(self) -> None:
        script = [Said("Ann", 2.0, "one two three four five six seven eight nine ten", EVERY_PHONE)]
        listener = FakeListener(script)
        async with a_session(listener) as session:
            host = await the_host(session)
            guests = [await a_guest(session, name=name) for name in ("guest 1", "guest 2", "guest 3")]
            for phone in (host, *guests):
                await phone.tap(sound_at(script, "any"))
                await session.play_for(0.18)
            listener.has_time_to_hear = asyncio.Semaphore(0)
            while session.now < 6:
                await session.play_for(0.2)
                if listener.has_time_to_hear.locked():
                    listener.has_time_to_hear.release()

            assert host.screen.bubbles[0].heard.startswith("one two three four five")


def sound_held() -> int:
    gc.collect()
    held = [each.untyped_storage() for each in gc.get_objects() if type(each) is torch.Tensor]
    return sum({storage.data_ptr(): storage.nbytes() for storage in held}.values())
