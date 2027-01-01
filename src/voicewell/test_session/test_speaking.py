import asyncio
import gc

import numpy as np
import numpy.typing as npt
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
    @played
    async def test_all_said_is_heard_once_while_phones_pause_and_tap_again(self) -> None:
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
            for name in ("host", "guest", "third"):
                await phones[name].tap(muted if name == "host" else sound_at(script, name))
                await session.play_for(0.4)
            await session.play_for(5.3 - session.now)
            for name in ("host", "guest", "third"):
                await phones[name].tap(muted if name == "host" else sound_at(script, f"{name} 2"))
                await session.play_for(6)
            await session.play_for(12)

            assert all_words(phones["host"]) == " ".join(said)

    @played
    async def test_a_lone_phone_that_lost_its_connection_is_heard_as_soon_as_it_is_back(self) -> None:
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
            await session.play_for(16)

            assert all_words(back) == "good morning everyone are you there"

            await host.leave()
            await session.play_for(22)

            assert all_words(back) == "good morning everyone are you there still here"

    @played
    async def test_who_talks_over_another_leaves_all_each_said_captioned(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet in the hall", EVERY_PHONE),
            Said("Bob", 3.0, "not until nine tomorrow", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script)
            await session.play_for(12)

            anns, bobs_own = two.host.screen.bubbles
            assert {bubble.progress for bubble in (anns, bobs_own)} == {"written"}
            assert {"we", "will", "meet", "in", "the", "hall"} <= set(anns.caption.split())
            assert {"not", "until", "nine", "tomorrow"} <= set(bobs_own.caption.split())

    @played
    async def test_who_starts_the_moment_another_stops_has_their_first_words_only_under_their_own_name(self) -> None:
        script = [
            Said("The video", 1.0, "and then we add the eggs and the", EVERY_PHONE, still_marked_for=1.2),
            Said("Ann", 5.0, "did you see what they put in there", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script)
            await session.play_for(16)

            assert who_said(two.host) == [
                ("Voice 1", "and then we add the eggs and the"),
                ("Voice 2", "did you see what they put in there"),
            ]

    @played
    async def test_a_quick_reply_shows_between_what_the_other_said_before_and_after_it(self) -> None:
        script = [
            Said("Ann", 1.0, "do you want tea or coffee", EVERY_PHONE),
            Said("Bob", 4.3, "tea", EVERY_PHONE),
            Said("Ann", 5.0, "and you", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            phones = {"host": await the_host(session), "guest": await a_guest(session)}
            for name in ("host", "guest"):
                await phones[name].tap(sound_at(script, name))
            await session.play_for(12)

            assert who_said(phones["host"]) == [
                ("Voice 1", "do you want tea or coffee"),
                ("Voice 2", "tea"),
                ("Voice 1", "and you"),
            ]

    @played
    async def test_two_people_talking_at_once_near_different_phones_are_both_read(self) -> None:
        ann = "we will all meet in the big hall tomorrow at nine for the whole morning"
        bob = "where is my other shoe now then please"
        script = [
            Said("Ann", 4.0, ann, {"host": 0.1}),
            Said("Bob", 7.0, bob, {"guest": 0.1}),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script, hiss=0.001)
            await session.play_for(20)

            assert sorted(shown(two.host)) == sorted([ann, bob])

    @played
    async def test_everyone_is_still_read_whenever_a_second_mic_is_turned_on(self) -> None:
        script = [
            Said("Ann", 3.0, "we could start with the hall", EVERY_PHONE),
            Said("Bob", 9.0, "and then move the chairs", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(3.1)
            await guest.tap(sound_at(script, "guest"))
            await session.play_for(12.9)

            assert not session.over
            assert who_said(guest) == [
                ("Voice 1", "we could start with the hall"),
                ("Voice 2", "and then move the chairs"),
            ]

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

    @played
    async def test_what_the_phone_listened_through_barely_hears_is_read_from_one_that_heard_it_well(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet in the hall", {"host": 0.1}),
            Said("Ann", 1.5, "we will meet in the hall", {"guest": 0.1}),
            Said("Bob", 7.0, "not until nine", {"host": 0.009}),
            Said("Bob", 7.5, "not until nine", {"guest": 0.1}),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script, hiss=0.001)
            await session.play_for(14)

            assert shown(two.host) == ["we will meet in the hall", "not until nine"]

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

    @played
    async def test_the_last_words_only_a_phone_that_leaves_heard_are_kept_under_their_voice(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 4.3, "shall we start", {"guest": 0.1}),
        ]
        async with a_session(script) as session:
            phones = {"host": await the_host(session), "guest": await a_guest(session)}
            reader = await a_guest(session, name="third")
            for name in ("host", "guest"):
                await phones[name].tap(sound_at(script, name))
            await session.play_for(6)
            await phones["guest"].leave()
            await session.play_for(6)

            assert who_said(reader) == [("Voice 1", "good morning everyone"), ("Voice 1", "shall we start")]

    @played
    async def test_words_said_just_before_a_mic_is_turned_off_are_heard(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 5.2, "shall we start", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(6.8)
            await host.stop_recording()
            await session.play_for(4)

            assert all_words(host) == "good morning everyone shall we start"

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
            await session.play_for(8)

            assert shown(reader) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] WE BEGIN WITH THE HALL."]

            await session.play_for(6)

            assert shown(reader)[2:] == ["[kor_Hang] THE FOOD IS LATE."]

    @played
    async def test_the_last_words_only_a_phone_that_lost_its_signal_heard_are_read_without_waiting_for_it(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ben", 6.0, "see you at nine tonight", {"host": 0.1}),
            Said("Ann", 12.0, "thank you", {"guest": 0.1}),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script, hiss=0.001)
            await session.play_for(9)
            await two.host.lose_signal()
            await session.play_for(9)

            assert shown(two.guest) == ["good morning everyone", "see you at nine tonight", "thank you"]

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
    async def test_words_still_show_as_they_are_said_while_earlier_ones_wait_to_be_settled(self) -> None:
        script = [Said("Ann", 1.0, "one two three", EVERY_PHONE), Said("Ann", 4.0, "red green blue white", EVERY_PHONE)]
        listener = FakeListener(script)
        listener.has_time_to_settle = asyncio.Semaphore(0)
        async with a_session(listener) as session:
            host = await the_host_hearing(session, script, seconds=5.9)

            heard = " ".join(bubble.heard or "" for bubble in host.screen.bubbles)
            assert heard.startswith("one two three red green")


def sound_held() -> int:
    gc.collect()
    held = [each.untyped_storage() for each in gc.get_objects() if type(each) is torch.Tensor]
    return sum({storage.data_ptr(): storage.nbytes() for storage in held}.values())
