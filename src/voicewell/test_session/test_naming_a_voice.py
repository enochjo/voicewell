import functools
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import replace

import pytest

from voicewell.session.ids import TurnId
from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.messages import EndSession, NameVoice, VoiceNamed, VoicesNotRead
from voicewell.session.writer import ToRead
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.desk_link import EnrolledVoice
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.played_table import HeldPhone, Table
from voicewell.test_session.playing import (
    EVERY_PHONE,
    a_guest,
    a_session,
    all_words,
    ann_heard_by_the_host,
    names_kept,
    naming,
    played,
    the_host,
    the_host_hearing,
    told,
    who_said,
)

THE_PAUSE_IS_OVER_BY_SECONDS = 12
ALL_SAID_BY_SECONDS = 37
ANN_WHILE_BOB_TALKS_LOUDLY = (
    Said("Ann", 1.0, "good morning to you all", {"host": 0.05}),
    Said("Ann", 9.0, "we will all meet in the hall tomorrow at nine", {"host": 0.05}),
    Said("Bob", 11.5, "no no no no", {"guest": 0.3}),
    Said("Ann", 22.0, "shall we start with the hall", {"host": 0.05}),
)


class TestNamingAVoice:
    @played
    async def test_a_name_and_then_a_better_one_show_on_every_phone_and_are_remembered_as_one_person(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", EVERY_PHONE),
            Said("Bob", 5.0, "yes please", EVERY_PHONE),
            Said("Ann", 9.0, "first the hall", EVERY_PHONE),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(15)
            await guest.say(naming(guest, 1, "Anm", remember=True))
            await session.play_for(1)

            assert names_kept(front_desk) == ["Anm"]

            await guest.say(naming(guest, 1, "Ann", remember=True))
            await session.play_for(1)

            for phone in (host, guest):
                assert who_said(phone) == [
                    ("Ann", "shall we start"),
                    ("Voice 2", "yes please"),
                    ("Ann", "first the hall"),
                ]
            assert names_kept(front_desk) == ["Ann"]

    @pytest.mark.parametrize(("remember", "kept"), [(True, ["ann"]), (False, ["ann", "bob"])])
    @played
    async def test_a_voice_given_the_name_of_another_becomes_one_person_with_it(
        self, *, remember: bool, kept: Sequence[str]
    ) -> None:
        script = [
            Said("Ann", 1.0, "shall we start the meeting", EVERY_PHONE),
            Said("Bob", 7.0, "yes please let us begin", EVERY_PHONE),
            Said("Bob", 14.0, "first of all the hall", EVERY_PHONE),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=12)
            await host.say(naming(host, 1, "Ann", remember=True))
            await host.say(naming(host, 2, "Bob", remember=True))
            await host.say(naming(host, 2, "ann ", remember=remember))
            await session.play_for(10)

            assert [name.lower() for name, _ in who_said(host)] == ["ann", "ann", "ann"]
            assert len(set(host.screen.said_by.values())) == 1
            assert [name.lower() for name in names_kept(front_desk)] == kept

    @played
    async def test_a_name_loses_the_spaces_around_it_and_a_blank_one_names_no_one(self) -> None:
        front_desk = FakeFrontDesk()
        async with ann_heard_by_the_host(front_desk) as (session, host):
            await host.say(naming(host, 1, "  ", remember=True))
            await session.play_for(1)

            assert who_said(host) == [("Voice 1", "shall we start")]
            assert names_kept(front_desk) == []

            await host.say(naming(host, 1, " Ann ", remember=True))
            await host.say(naming(host, 1, "  ", remember=False))
            await session.play_for(1)

            assert who_said(host) == [("Ann", "shall we start")]
            assert names_kept(front_desk) == ["Ann"]

    @played
    async def test_a_name_lasts_for_the_session_alone_until_someone_chooses_to_remember_the_voice(self) -> None:
        front_desk = FakeFrontDesk()
        async with ann_heard_by_the_host(front_desk) as (session, host):
            await host.say(naming(host, 1, "Ann", remember=False))
            await session.play_for(1)

            assert who_said(host) == [("Ann", "shall we start")]
            assert names_kept(front_desk) == []

            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(1)

            assert names_kept(front_desk) == ["Ann"]

    @pytest.mark.parametrize(("voice", "name"), [(1, "Anna"), (2, "Ann")], ids=["renamed", "joined by another"])
    @played
    async def test_an_enrolled_voice_changed_only_for_the_session_is_remembered_exactly_as_it_was(
        self, voice: int, name: str
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning", EVERY_PHONE),
            Said("Bob", 5.0, "morning to you", EVERY_PHONE),
            Said("Ann", 12.0, "shall we start", EVERY_PHONE),
            Said("Ann", 20.0, "first the hall", EVERY_PHONE),
        ]
        front_desk = await remembering_as_ann("Ann")
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=11)

            assert who_said(host) == [("Ann", "good morning"), ("Voice 2", "morning to you")]

            kept = front_desk.voices_kept
            await host.say(naming(host, voice, name, remember=False))
            await session.play_for(16)

            assert who_said(host)[-1] == (name, "first the hall")

            await host.say(EndSession())
            await session.ended()

        assert front_desk.voices_kept == kept

    @played
    async def test_an_enrolled_voice_renamed_and_then_remembered_is_kept_once_under_the_new_name(
        self,
    ) -> None:
        front_desk = await remembering_as_ann("Ann")
        script = [Said("Ann", 1.0, "good morning", EVERY_PHONE)]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=7)
            await host.say(naming(host, 1, "Anna", remember=False))
            await host.say(naming(host, 1, "Anna", remember=True))
            await session.play_for(1)

        assert names_kept(front_desk) == ["Anna"]

    @played
    async def test_a_voice_renamed_here_for_the_session_and_elsewhere_for_good_is_still_kept_once(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", EVERY_PHONE), Said("Ann", 9.0, "with the hall then", EVERY_PHONE)]
        front_desk = FakeFrontDesk()
        async with renamed_elsewhere(script, front_desk) as (session, host):
            front_desk.reachable = False
            await session.play_for(6)
            await host.say(naming(host, 1, "Anna", remember=False))
            front_desk.reachable = True
            await session.play_for(10)

            assert {name for name, _ in who_said(host)} == {"Anna"}
            assert names_kept(front_desk) == ["Annie"]

            await host.say(naming(host, 1, "Anna", remember=True))
            await session.play_for(1)

            assert names_kept(front_desk) == ["Anna"]

    @played
    async def test_a_voice_renamed_or_forgotten_elsewhere_meanwhile_stays_so(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", EVERY_PHONE),
            Said("Ann", 9.0, "with the hall then", EVERY_PHONE),
            Said("Ann", 17.0, "and the food", EVERY_PHONE),
        ]
        front_desk = FakeFrontDesk()
        async with renamed_elsewhere(script, front_desk) as (session, host):
            await session.play_for(7)

            assert who_said(host) == [("Annie", "shall we start"), ("Annie", "with the hall then")]
            assert names_kept(front_desk) == ["Annie"]

            (voice,) = front_desk.voices_kept
            await front_desk.reached_by_a_session().forget_voice(voice.id)
            await session.play_for(10)

            assert all_words(host) == "shall we start with the hall then and the food"
            assert names_kept(front_desk) == []

    @played
    async def test_the_last_of_two_quick_names_is_kept_though_the_answer_to_the_first_was_lost(self) -> None:
        front_desk = FakeFrontDesk()
        async with ann_heard_by_the_host(front_desk) as (session, host):
            front_desk.answers_are_lost = True
            await host.say(naming(host, 1, "Anm", remember=True))
            await session.play_for(1)
            front_desk.answers_are_lost = False
            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(20)

            assert names_kept(front_desk) == ["Ann"]
            assert who_said(host) == [("Ann", "shall we start")]

    @played
    async def test_one_of_two_people_remembered_under_one_name_can_be_renamed_and_both_stay(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        (bob,) = (await remembering_as_ann("Bob")).voices_kept
        await kept_elsewhere(front_desk, bob)
        script = [
            Said("Ann", 1.0, "good morning", EVERY_PHONE),
            Said("Bob", 5.0, "morning to you", EVERY_PHONE),
            Said("Ann", 12.0, "shall we start", EVERY_PHONE),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=10)
            await host.say(naming(host, 2, "Anna", remember=True))
            await session.play_for(12)

            assert who_said(host) == [
                ("Ann", "good morning"),
                ("Anna", "morning to you"),
                ("Ann", "shall we start"),
            ]
            assert names_kept(front_desk) == ["Ann", "Anna"]

    @played
    async def test_two_people_remembered_under_one_name_can_be_given_it_again(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        (bob,) = (await remembering_as_ann("Bob")).voices_kept
        await kept_elsewhere(front_desk, bob)
        script = [
            Said("Ann", 1.0, "good morning to everyone here", EVERY_PHONE),
            Said("Bob", 6.0, "morning all", EVERY_PHONE),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=10)
            await host.say(naming(host, 2, "ann", remember=False))

            assert list(host.screen.said_by.values()) == [1, 1]
            assert who_said(host) == [("ann", "good morning to everyone here"), ("ann", "morning all")]

    @played
    async def test_a_person_wrongly_taken_for_another_is_named_without_losing_the_one_remembered(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        script = [Said("Ann", 1.0, "good morning to you all", EVERY_PHONE, unlike_themselves=0.6)]
        async with a_session(script, front_desk=front_desk) as session:
            kept = front_desk.voices_kept
            host = await the_host_hearing(session, script, seconds=8)

            assert who_said(host) == [("Ann", "good morning to you all")]
            assert front_desk.voices_kept == kept

            await host.say(naming(host, 1, "Bob", remember=True))
            await session.play_for(1)

            assert who_said(host) == [("Bob", "good morning to you all")]
            assert names_kept(front_desk) == ["Ann", "Bob"]

    @played
    async def test_a_name_given_to_one_caption_goes_with_whoever_said_it_and_to_nobody_else(self) -> None:
        script = [
            Said("Bob", 1.0, "we will all meet in the hall", EVERY_PHONE),
            Said("Cho", 7.0, "and I bring the chairs then", EVERY_PHONE),
            Said("Bob", 13.0, "yes and also", EVERY_PHONE, unlike_themselves=1.0),
            Said("Bob", 15.6, "no no we were going to start with it", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=15.9)
            await host.say(naming(host, 3, "Bob", remember=True))
            await session.play_for(9)

            assert [name for name, _ in who_said(host)] == ["Bob", "Voice 2", "Bob"]

    @played
    async def test_someone_named_after_one_short_word_keeps_that_name_and_the_next_person_has_their_own(self) -> None:
        script = [
            Said("Ann", 1.0, "yes", EVERY_PHONE),
            Said("Bob", 8.0, "we will all meet in the hall", EVERY_PHONE),
            Said("Ann", 15.0, "then I will bring the cake", EVERY_PHONE),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await session.play_for(1.08)
            await host.tap(sound_at(script, "host"))
            await session.play_for(5)
            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(15)
            await host.say(EndSession())
            await session.ended()

            assert [name for name, _ in who_said(host)] == ["Ann", "Voice 2", "Ann"]

        next_time = [Said("Bob", 1.0, "good morning to you all", EVERY_PHONE)]
        async with a_session(next_time, front_desk=front_desk) as session:
            host = await the_host_hearing(session, next_time, seconds=8)

            assert who_said(host) == [("Voice 1", "good morning to you all")]

    @played
    async def test_a_short_reply_shown_under_a_remembered_person_is_named_without_renaming_them(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        script = [
            Said("Ann", 1.0, "does everyone have a chair", EVERY_PHONE),
            Said("Bob", 3.25, "yes", EVERY_PHONE),
            Said("Bob", 12.0, "but I would like to sit by the window", EVERY_PHONE),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=8)

            assert [name for name, _ in who_said(host)] == ["Ann", "Ann"]

            await host.say(NameVoice(host.screen.bubbles[1].id, "Bob", remember=True))
            await session.play_for(12)

            assert [name for name, _ in who_said(host)] == ["Ann", "Bob", "Bob"]
            assert names_kept(front_desk) == ["Ann", "Bob"]

    @played
    async def test_who_pauses_and_carries_on_stays_the_same_person_all_the_while(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start now", EVERY_PHONE),
            Said("Ann", 4.0, "or wait for the others", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=3.9)
            seen = set()
            while session.now < THE_PAUSE_IS_OVER_BY_SECONDS:
                await session.play_for(0.1)
                seen |= {name for name, _ in who_said(host)}

            assert seen == {"Voice 1"}

    @played
    async def test_a_name_for_the_session_alone_leaves_the_voice_remembered_as_well_as_it_was(self) -> None:
        script = [
            Said("Ann", 1.0, "yes", EVERY_PHONE, unlike_themselves=0.3),
            Said("Ann", 5.0, "does everyone here have a chair to sit on", EVERY_PHONE),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=4.5)
            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(9)

            assert names_kept(front_desk) == ["Ann"]

            kept = front_desk.voices_kept
            await host.say(naming(host, 1, "Annie", remember=False))
            await session.play_for(1)

            assert front_desk.voices_kept == kept

    @played
    async def test_a_cough_changes_nothing_in_how_a_remembered_voice_sounds(self) -> None:
        script = [
            Said("Ann", 1.0, "does everyone here have a chair to sit on", EVERY_PHONE),
            Said("Ann", 9.0, "hm hm", EVERY_PHONE, unlike_themselves=0.3),
        ]

        def finds_no_words_in_a_cough(asked: ToRead) -> tuple[str, ...]:
            return () if "hm hm" in asked.hearings else asked.hearings

        front_desk = FakeFrontDesk()
        writer = functools.partial(FakeWriter, delay=0.3, suggests=finds_no_words_in_a_cough)
        async with a_session(script, front_desk=front_desk, writer=writer) as session:
            host = await the_host_hearing(session, script, seconds=8)
            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(0.5)
            kept = front_desk.voices_kept

            assert names_kept(front_desk) == ["Ann"]

            await session.play_for(6)

            assert len(who_said(host)) == 1
            assert front_desk.voices_kept == kept

    @played
    async def test_a_sentence_that_began_as_a_cough_offers_no_voice_to_name_before_it_has_one(self) -> None:
        script = [Said("Ann", 1.0, "hm", EVERY_PHONE), Said("Ann", 2.6, "shall we start now", EVERY_PHONE)]
        no_words = functools.partial(
            FakeWriter, delay=0.1, suggests=lambda asked: () if asked.hearings == ("hm",) else asked.hearings
        )
        async with a_session(script, writer=no_words) as session:
            host = await the_host_hearing(session, script, seconds=4.2)

            assert who_said(host) == [("nobody yet", "…")]

    @played
    async def test_a_name_given_while_someone_talks_stays_though_their_caption_goes_for_a_while(self) -> None:
        async with heard_by_a_far_and_a_near_mic() as (session, host):
            await session.play_for(10.75)
            await host.say(NameVoice(host.screen.bubbles[1].id, "Ann", remember=True))
            await session.play_for(19)

            assert sorted(name for name, _ in who_said(host)) == ["Ann", "Ann", "Ann", "Voice 2"]

    @played
    async def test_a_phone_that_arrives_late_is_told_every_name_the_others_were(self) -> None:
        async with heard_by_a_far_and_a_near_mic(await remembering_as_ann("Ann")) as (session, host):
            await session.play_for(13.75)
            late = await a_guest(session, name="third")
            await session.play_for(16)

            assert who_said(late) == who_said(host)
            assert [name for name, _ in who_said(late)] == ["Ann", "Voice 2", "Ann", "Ann"]

    @played
    async def test_only_the_remembered_people_who_talk_are_named_to_a_phone(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        script = [
            Said("Bob", 1.0, "good morning to you all", EVERY_PHONE),
            Said("Ann", 9.0, "shall we start", EVERY_PHONE),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(8)

            assert who_said(guest) == [("Voice 1", "good morning to you all")]
            assert told(guest, VoiceNamed) == []

            await session.play_for(8)

            assert who_said(guest)[1] == ("Ann", "shall we start")

    @played
    async def test_naming_someone_as_a_remembered_person_who_has_not_talked_makes_them_that_person(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        kept = {voice.id for voice in front_desk.voices_kept}
        script = [Said("Bob", 1.0, "good morning to you all", EVERY_PHONE)]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=8)
            await host.say(naming(host, 1, "ann", remember=True))
            await session.play_for(1)

            assert who_said(host) == [("ann", "good morning to you all")]
            assert {voice.id for voice in front_desk.voices_kept} == kept

    @played
    async def test_a_voice_renamed_elsewhere_to_the_name_of_another_leaves_both_people_remembered(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        (bob,) = (await remembering_as_ann("Bob")).voices_kept
        await kept_elsewhere(front_desk, replace(bob, name="Bob"))
        script = [Said("Bob", 3.0, "good morning to you all", EVERY_PHONE)]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await session.play_for(1)
            await kept_elsewhere(front_desk, bob)
            await host.tap(sound_at(script, "host"))
            await session.play_for(10)

            assert who_said(host) == [("Ann", "good morning to you all")]
            assert names_kept(front_desk) == ["Ann", "Ann"]

    @played
    async def test_when_the_groups_voices_cant_be_read_the_host_is_told_and_none_is_changed(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "shall we start", EVERY_PHONE)]
        front_desk = FakeFrontDesk()
        front_desk.reachable = False
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            front_desk.reachable = True
            await host.tap(sound_at(script, "host"))
            await session.play_for(7)
            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(10)

            assert (len(told(host, VoicesNotRead)), len(told(guest, VoicesNotRead))) == (1, 0)
            assert who_said(guest) == [("Ann", "shall we start")]
            assert names_kept(front_desk) == []


class TestBeingRecognised:
    @played
    async def test_a_person_named_last_time_has_their_name_from_their_first_bubble_however_they_speak(self) -> None:
        front_desk = FakeFrontDesk()
        last_time = [
            Said("Ann", 1.0, "shall we start", EVERY_PHONE),
            Said("Bob", 4.0, "yes please", EVERY_PHONE),
            Said("Ann", 7.0, "first we book the hall", EVERY_PHONE),
        ]
        async with a_session(last_time, front_desk=front_desk) as session:
            host = await the_host_hearing(session, last_time, seconds=13)
            await host.say(naming(host, 1, "Ann", remember=True))
            await host.say(EndSession())
            await session.ended()

        near_ann, near_bob, only_far = {"host": 0.1, "guest": 0.05}, {"host": 0.05, "guest": 0.1}, {"guest": 0.05}
        script = [
            Said("Ann", 1.0, "good morning", near_ann),
            Said(
                "Bob", 3.5, "morning to you and now I will talk a long while about the weather and the news", near_bob
            ),
            Said("Ann", 14.5, "yes", near_ann),
            Said("Ann", 16.5, "right", near_ann),
            Said("Ann", 18.5, "so the plan for today is simple", near_ann),
            Said("Bob", 23.5, "fine by me", near_bob),
            Said("Ann", 26.5, "well", near_ann),
            Said("Ann", 28.5, "that is all for now", only_far),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await guest.tap(sound_at(script, "guest"))
            names_shown: dict[TurnId, set[str]] = {}
            while session.now < ALL_SAID_BY_SECONDS:
                await session.play_for(0.5)
                for bubble, (name, _) in zip(guest.screen.bubbles, who_said(guest), strict=True):
                    if guest.screen.said_by.get(bubble.id) is not None:
                        names_shown.setdefault(bubble.id, set()).add(name)

            assert who_said(guest) == [
                ("Ann", "good morning"),
                ("Voice 2", "morning to you and now I will talk a long while about the weather and the news"),
                ("Ann", "yes right so the plan for today is simple"),
                ("Voice 2", "fine by me"),
                ("Ann", "well"),
                ("Ann", "well that is all for now"),
            ]
            assert list(names_shown.values()) == [{"Ann"}, {"Voice 2"}, {"Ann"}, {"Voice 2"}, {"Ann"}, {"Ann"}]


@asynccontextmanager
async def heard_by_a_far_and_a_near_mic(
    front_desk: FakeFrontDesk | None = None,
) -> AsyncGenerator[tuple[Table, HeldPhone], None]:
    script = ANN_WHILE_BOB_TALKS_LOUDLY
    async with a_session(script, front_desk=front_desk) as session:
        host, guest = await the_host(session), await a_guest(session)
        await host.tap(sound_at(script, "host", background=0.002))
        await guest.tap(sound_at(script, "guest", background=0.0002))
        yield session, host


async def remembering_as_ann(person: str) -> FakeFrontDesk:
    last_time, front_desk = [Said(person, 1.0, "shall we start", EVERY_PHONE)], FakeFrontDesk()
    async with a_session(last_time, front_desk=front_desk) as session:
        host = await the_host_hearing(session, last_time, seconds=7)
        await host.say(naming(host, 1, "Ann", remember=True))
        await host.say(EndSession())
        await session.ended()
    return front_desk


async def kept_elsewhere(front_desk: FakeFrontDesk, voice: EnrolledVoice) -> None:
    another_session = front_desk.reached_by_a_session()
    await another_session.voices()
    await another_session.keep_voice(voice)


@asynccontextmanager
async def renamed_elsewhere(
    script: Sequence[Said], front_desk: FakeFrontDesk
) -> AsyncGenerator[tuple[Table, HeldPhone], None]:
    async with a_session(script, front_desk=front_desk) as session:
        host = await the_host_hearing(session, script, seconds=7)
        await host.say(naming(host, 1, "Ann", remember=True))
        await session.play_for(1)
        (ann,) = front_desk.voices_kept
        await kept_elsewhere(front_desk, replace(ann, name="Annie"))
        yield session, host
