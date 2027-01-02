import functools
from collections.abc import Sequence

import pytest

from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.messages import Bubble, Words, plain
from voicewell.session.writer.fake import FakeWriter
from voicewell.test_session.playing import (
    EVERY_PHONE,
    a_guest,
    a_session,
    played,
    shown,
    the_host,
    the_host_hearing,
    told,
)


def doubted(words: Words | None) -> list[str]:
    return [part.says for part in words or () if part.in_doubt]


class TestWordsInDoubt:
    @played
    async def test_only_the_words_that_hardly_fit_the_sound_are_in_doubt_in_every_language(self) -> None:
        script = [Said("Ann", 1.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags or lift")]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(9)

            assert shown(host) == ["shelf bags or lift"]
            assert shown(guest) == ["[kor_Hang] SHELF BAGS OR LIFT"]
            assert doubted(host.screen.bubbles[0].caption) == ["shelf", "or", "lift"]
            assert doubted(guest.screen.bubbles[0].caption) == ["SHELF", "OR", "LIFT"]
            assert doubted(guest.screen.bubbles[0].heard) == ["shelf", "or", "lift"]

    @played
    async def test_a_word_in_doubt_stays_so_while_they_talk_on_and_what_is_being_said_is_not(self) -> None:
        script = [
            Said("Ann", 1.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags are left"),
            Said("Ann", 3.6, "so we can all go home now", EVERY_PHONE, misheard_as="so we can all go foam now"),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=9)

            settled = [each.caption for each in told(host, Bubble) if "shelf" in plain(each.caption)]
            assert {tuple(doubted(caption)) for caption in settled} == {("shelf",), ("shelf", "foam")}

    @played
    async def test_a_word_with_a_mark_inside_it_is_in_doubt_as_one(self) -> None:
        script = [Said("Ann", 1.0, "we can go", EVERY_PHONE, misheard_as="we don't go")]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=9)

            assert doubted(host.screen.bubbles[0].caption) == ["don't"]

    @played
    @pytest.mark.parametrize(
        ("heard", "read", "first_and_last"),
        [
            ("to day we go", "Today we go.", (["TO", "DAY"], [])),
            ("today we go", "To day we go.", ([], ["TO", "DAY"])),
        ],
    )
    async def test_a_translation_follows_what_is_in_doubt_once_only_the_spaces_are_put_right(
        self, heard: str, read: str, first_and_last: tuple[Sequence[str], Sequence[str]]
    ) -> None:
        writer = functools.partial(FakeWriter, delay=0.3, suggests=lambda _request: (read,))
        script = [Said("Ann", 1.0, "today we go", EVERY_PHONE, misheard_as=heard)]
        async with a_session(script, writer=writer) as session:
            host = await the_host_hearing(session, script, seconds=9, reads="kor_Hang")

            translated = [doubted(each.caption) for each in told(host, Bubble) if each.caption]
            assert (translated[0], translated[-1]) == first_and_last
            assert [each.progress for each in host.screen.bubbles] == ["written"]
