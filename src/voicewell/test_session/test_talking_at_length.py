import functools
import gc
import itertools
import string
from collections.abc import Awaitable, Callable

import pytest

from voicewell.session.listener.fake import FakeListener, Said, sound_at
from voicewell.session.writer import ToRead
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.translator import NoTranslator
from voicewell.test_session.played_table import HeldPhone
from voicewell.test_session.playing import (
    EVERY_PHONE,
    a_guest,
    a_session,
    all_words,
    heard_by_two,
    played,
    shown,
    the_host,
    the_host_hearing,
)

LONG = "we drove all the way down to the coast with two dogs a tent and nobody else"
LONG_THEN_MORE = (
    Said("Ann", 1.0, LONG, EVERY_PHONE, parts_words=True),
    Said("Ann", 10.4, "then it rained for days", EVERY_PHONE),
)
NEVER_PAUSING = " ".join(
    f"word{one}{other}" for one, other in itertools.product("abcdefghi", string.ascii_lowercase[:20])
)
NEVER_PAUSING_SECONDS = 91
MOST_WORDS_IN_A_BUBBLE = 56
STILL_TO_BE_DECIDED = 2
ON_AND_ON = (
    Said(
        "Ann",
        1.0,
        "one old road went past the mill over a bridge that someone had painted green while we sang songs and counted "
        "cows birds then home again for bread soup tea cake jam milk nuts figs plums until night fell so everybody "
        "slept well",
        EVERY_PHONE,
        parts_words=True,
    ),
)


def in_sentences_of_12_words(request: ToRead) -> tuple[str, ...]:
    ends = NEVER_PAUSING.split()[11::12]
    return tuple(
        " ".join(f"{word}." if word in ends else word for word in words.replace(".", "").split())
        for words in request.hearings
    )


def as_one_sentence(request: ToRead, *, ending: str) -> tuple[str, ...]:
    return tuple(f"{words.replace(ending, '').capitalize()}{ending}" for words in request.hearings)


def none_shown_twice(phone: HeldPhone) -> bool:
    words = all_words(phone).split()
    return len(words) == len(set(words))


class TestTalkingAtLength:
    @played
    async def test_who_talks_on_without_a_pause_is_read_as_they_talk_with_no_word_lost_or_doubled(self) -> None:
        said = (
            "last summer we drove all the way down to the coast with two dogs and a tent "
            "that nobody had ever put up before we finally got there then it rained for three days"
        )
        script = [Said("Ann", 1.0, said, EVERY_PHONE, parts_words=True)]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(14)

            assert shown(guest)[0].startswith("[kor_Hang] LAST SUMMER WE DROVE")
            assert all_words(host).startswith("last summer we drove all the way down to the coast with two dogs")

            await session.play_for(9)

            assert shown(host) == [said]

    @pytest.mark.parametrize(("ending", "goes_on", "bubbles"), [(".", ". Then", 2), (",", " then", 1)])
    @played
    async def test_long_talk_goes_on_in_a_new_bubble_only_once_a_sentence_ended(
        self, ending: str, goes_on: str, bubbles: int
    ) -> None:
        suggests = functools.partial(as_one_sentence, ending=ending)
        async with a_session(
            LONG_THEN_MORE, writer=functools.partial(FakeWriter, delay=0.3, suggests=suggests)
        ) as session:
            host = await the_host_hearing(session, LONG_THEN_MORE, seconds=18)

            assert all_words(host) == f"{LONG.capitalize()}{goes_on} it rained for days{ending}"
            assert len(shown(host)) == bubbles

    @played
    async def test_who_never_pauses_goes_on_in_a_new_bubble_after_a_sentence(self) -> None:
        script = [Said("Ann", 1.0, NEVER_PAUSING, EVERY_PHONE, parts_words=True)]
        marking = functools.partial(FakeWriter, delay=0.3, suggests=in_sentences_of_12_words)
        async with a_session(script, writer=marking) as session:
            host = await the_host_hearing(session, script, seconds=NEVER_PAUSING_SECONDS + 15)

            assert all_words(host).replace(".", "") == NEVER_PAUSING
            assert all(words.endswith(".") for words in shown(host))
            assert max(len(words.split()) for words in shown(host)) <= MOST_WORDS_IN_A_BUBBLE

    @played
    async def test_who_never_pauses_goes_on_in_a_new_bubble_though_nobody_knows_where_a_sentence_ends(self) -> None:
        script = [Said("Ann", 1.0, NEVER_PAUSING, EVERY_PHONE, parts_words=True)]
        async with a_session(script, writer=functools.partial(FakeWriter, delay=30)) as session:
            host = await the_host_hearing(session, script, seconds=NEVER_PAUSING_SECONDS + 15)

            assert all_words(host) == NEVER_PAUSING
            assert max(len(words.split()) for words in shown(host)) <= MOST_WORDS_IN_A_BUBBLE

    @played
    async def test_words_that_someone_has_answered_never_move_below_the_answer(self) -> None:
        suggests = functools.partial(as_one_sentence, ending=".")
        script = [*LONG_THEN_MORE, Said("Bob", 13.0, "how awful", EVERY_PHONE)]
        async with a_session(script, writer=functools.partial(FakeWriter, delay=5, suggests=suggests)) as session:
            host = await the_host_hearing(session, script, seconds=25)

            assert [words.lower() for words in shown(host)] == [f"{LONG} then it rained for days.", "how awful."]

    @played
    async def test_what_a_phrase_sounded_like_is_let_go_once_its_words_are_decided(self) -> None:
        script = [Said("Ann", 1.0, NEVER_PAUSING, EVERY_PHONE, parts_words=True)]
        listener = FakeListener(script)
        async with a_session(listener, writer=functools.partial(FakeWriter, delay=0.3)) as session:
            await the_host_hearing(session, script, seconds=60)
            gc.collect()

            assert listener.phrases_remembered <= STILL_TO_BE_DECIDED

    @played
    async def test_talk_nobody_can_write_down_holds_up_nothing_said_after_it(self) -> None:
        script = [
            Said("The radio", 1.0, "", EVERY_PHONE, lasts=40.0),
            Said("Ann", 43.0, "shall we start", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=50)

            assert shown(host) == ["shall we start"]


class TestASecondPhoneWhileSomeoneTalks:
    @played
    async def test_no_word_is_lost_or_shown_twice_when_a_clearer_phone_joins_while_someone_talks(self) -> None:
        async with a_session(ON_AND_ON, writer=lambda _clock: NoTranslator()) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(ON_AND_ON, "host", background=0.004))
            await session.play_for(12.5)
            await guest.tap(sound_at(ON_AND_ON, "guest"))
            while session.now < ON_AND_ON[-1].end + 5:
                await session.play_for(0.5)

                assert none_shown_twice(host)

            assert all_words(host) == " ".join(said.words for said in ON_AND_ON)

    @pytest.mark.parametrize("goes", [HeldPhone.stop_recording, HeldPhone.lose_signal])
    @played
    async def test_no_word_is_lost_or_shown_twice_when_the_first_phone_goes_while_someone_talks(
        self, goes: Callable[[HeldPhone], Awaitable[None]]
    ) -> None:
        async with a_session(ON_AND_ON, writer=lambda _clock: NoTranslator()) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(ON_AND_ON, "host", background=0.001))
            await session.play_for(2.3)
            await guest.tap(sound_at(ON_AND_ON, "guest", background=0.0012))
            await session.play_for(7.1)
            await goes(host)
            while session.now < ON_AND_ON[-1].end + 5:
                await session.play_for(0.5)

                assert none_shown_twice(guest)

            assert all_words(guest) == " ".join(said.words for said in ON_AND_ON)

    @played
    async def test_a_loud_noise_in_a_pause_that_only_the_other_phone_hears_shows_nothing_twice(self) -> None:
        script = [
            Said("Ann", 1.0, "we will all meet", EVERY_PHONE),
            Said("Ann", 3.2, "clink", {"guest": 0.4}, lasts=0.15),
            Said("Ann", 3.55, "in the big hall", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script)
            await session.play_for(12)

            assert shown(two.host) == ["we will all meet in the big hall"]
