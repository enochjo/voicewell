from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager

import pytest

from voicewell.session.hearing.listener.fake import Said, sound_at
from voicewell.session.phones.messages import EndSession, NameVoice, VoiceNamed, VoicesNotRead
from voicewell.shared.desk_link import EnrolledVoice
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.desk import Desk
from voicewell.test_session.played_table import Phone, Table
from voicewell.test_session.playing import (
    ROOM,
    a_guest,
    a_session,
    all_words,
    ann_heard_by_the_host,
    names_kept,
    naming,
    played,
    the_host,
    told,
    who_said,
)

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
            Said("Ann", 1.0, "shall we start", ROOM),
            Said("Bob", 5.0, "yes please", ROOM),
            Said("Ann", 9.0, "first the hall", ROOM),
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

    @played
    async def test_a_voice_given_the_name_of_another_becomes_one_person_with_it(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", ROOM), Said("Bob", 5.0, "yes please", ROOM)]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(11)
            await host.say(naming(host, 1, "Ann", remember=True))
            await host.say(naming(host, 2, "ann ", remember=True))
            await session.play_for(1)

            assert [(name.lower(), words) for name, words in who_said(host)] == [
                ("ann", "shall we start"),
                ("ann", "yes please"),
            ]
            assert len({bubble.voice for bubble in host.screen.bubbles}) == 1
            assert [name.lower() for name in names_kept(front_desk)] == ["ann"]

    @played
    async def test_a_name_loses_the_spaces_around_it_and_a_blank_one_names_no_one(self) -> None:
        desk = Desk()
        async with ann_heard_by_the_host(desk) as (session, host):
            await host.say(naming(host, 1, "  ", remember=True))
            await session.play_for(1)

            assert who_said(host) == [("Voice 1", "shall we start")]
            assert desk.kept == {}

            await host.say(naming(host, 1, " Ann ", remember=True))
            await host.say(naming(host, 1, "  ", remember=False))
            await session.play_for(1)

            assert who_said(host) == [("Ann", "shall we start")]
            assert [kept.voice.name for kept in desk.kept.values()] == ["Ann"]

    @played
    async def test_a_name_lasts_for_the_session_alone_until_someone_chooses_to_remember_the_voice(self) -> None:
        desk = Desk()
        async with ann_heard_by_the_host(desk) as (session, host):
            await host.say(naming(host, 1, "Ann", remember=False))
            await session.play_for(1)

            assert who_said(host) == [("Ann", "shall we start")]
            assert desk.kept == {}

            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(1)

            assert [kept.voice.name for kept in desk.kept.values()] == ["Ann"]

    @pytest.mark.parametrize(("voice", "name"), [(1, "Anna"), (2, "Ann")], ids=["renamed", "joined by another"])
    @played
    async def test_an_enrolled_voice_changed_only_for_the_session_is_remembered_exactly_as_it_was(
        self, voice: int, name: str
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning", ROOM),
            Said("Bob", 5.0, "morning to you", ROOM),
            Said("Ann", 12.0, "shall we start", ROOM),
            Said("Ann", 20.0, "first the hall", ROOM),
        ]
        front_desk = await remembering_as_ann("Ann")
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(11)

            assert who_said(host) == [("Ann", "good morning"), ("Voice 2", "morning to you")]

            kept = dict(front_desk.voices_kept)
            await host.say(naming(host, voice, name, remember=False))
            await session.play_for(16)

            assert who_said(host)[-1] == (name, "first the hall")

            await host.say(EndSession())
            await session.ended()

        assert front_desk.voices_kept == kept

    @played
    async def test_an_enrolled_voice_renamed_for_the_session_and_then_remembered_is_kept_once_under_the_new_name(
        self,
    ) -> None:
        front_desk = await remembering_as_ann("Ann")
        script = [Said("Ann", 1.0, "good morning", ROOM)]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script)
            await host.say(naming(host, 1, "Anna", remember=False))
            await host.say(naming(host, 1, "Anna", remember=True))
            await session.play_for(1)

        assert names_kept(front_desk) == ["Anna"]

    @played
    async def test_a_voice_renamed_here_for_the_session_and_elsewhere_for_good_is_still_kept_once(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", ROOM), Said("Ann", 9.0, "with the hall then", ROOM)]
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
            Said("Ann", 1.0, "shall we start", ROOM),
            Said("Ann", 9.0, "with the hall then", ROOM),
            Said("Ann", 17.0, "and the food", ROOM),
        ]
        front_desk = FakeFrontDesk()
        async with renamed_elsewhere(script, front_desk) as (session, host):
            await session.play_for(7)

            assert who_said(host) == [("Annie", "shall we start"), ("Annie", "with the hall then")]
            assert names_kept(front_desk) == ["Annie"]

            front_desk.voices_kept.clear()
            await session.play_for(10)

            assert all_words(host) == "shall we start with the hall then and the food"
            assert names_kept(front_desk) == []

    @played
    async def test_the_last_of_two_quick_names_is_kept_though_the_answer_to_the_first_was_lost(self) -> None:
        desk = Desk()
        async with ann_heard_by_the_host(desk) as (session, host):
            desk.answers_are_lost = True
            await host.say(naming(host, 1, "Anm", remember=True))
            await session.play_for(1)
            desk.answers_are_lost = False
            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(20)

            assert [kept.voice.name for kept in desk.kept.values()] == ["Ann"]
            assert who_said(host) == [("Ann", "shall we start")]

    @played
    async def test_one_of_two_people_remembered_under_one_name_can_be_renamed(self) -> None:
        front_desk = FakeFrontDesk()
        for person in ("Ann", "Bob"):
            front_desk.voices_kept |= (await remembering_as_ann(person)).voices_kept
        script = [
            Said("Ann", 1.0, "good morning", ROOM),
            Said("Bob", 5.0, "morning to you", ROOM),
            Said("Ann", 12.0, "shall we start", ROOM),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(10)
            await host.say(naming(host, 2, "Anna", remember=True))
            await session.play_for(12)

            assert who_said(host) == [
                ("Ann", "good morning"),
                ("Anna", "morning to you"),
                ("Ann", "shall we start"),
            ]

    @played
    async def test_a_person_wrongly_taken_for_another_is_named_without_losing_the_one_remembered(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        script = [Said("Ann", 1.0, "good morning to you all", ROOM, unlike_themselves=0.6)]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(8)

            assert who_said(host) == [("Ann", "good morning to you all")]

            await host.say(naming(host, 1, "Bob", remember=True))
            await session.play_for(1)

            assert who_said(host) == [("Bob", "good morning to you all")]
            assert names_kept(front_desk) == ["Ann", "Bob"]

    @played
    async def test_a_name_given_to_one_caption_goes_with_whoever_said_it_and_to_nobody_else(self) -> None:
        script = [
            Said("Bob", 1.0, "we will all meet in the hall", ROOM),
            Said("Cho", 7.0, "and I bring the chairs then", ROOM),
            Said("Bob", 13.0, "yes and also", ROOM, unlike_themselves=1.0),
            Said("Bob", 15.6, "no no we were going to start with it", ROOM),
        ]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(15.9)
            await host.say(naming(host, 3, "Bob", remember=True))
            await session.play_for(9)

            assert [name for name, _ in who_said(host)] == ["Bob", "Voice 2", "Bob"]

    @played
    async def test_someone_named_after_one_short_word_keeps_that_name_and_the_next_person_has_their_own(self) -> None:
        script = [
            Said("Ann", 1.0, "yes", ROOM),
            Said("Bob", 8.0, "we will all meet in the hall", ROOM),
            Said("Ann", 15.0, "then I will bring the cake", ROOM),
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

        async with a_session([Said("Bob", 1.0, "good morning to you all", ROOM)], front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at([Said("Bob", 1.0, "good morning to you all", ROOM)], "host"))
            await session.play_for(8)

            assert who_said(host) == [("Voice 1", "good morning to you all")]

    @played
    async def test_a_short_reply_shown_under_a_remembered_person_is_named_without_renaming_them(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        script = [
            Said("Ann", 1.0, "does everyone have a chair", ROOM),
            Said("Bob", 3.25, "yes", ROOM),
            Said("Bob", 12.0, "but I would like to sit by the window", ROOM),
        ]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(8)

            assert [name for name, _ in who_said(host)] == ["Ann", "Ann"]

            await host.say(NameVoice(host.screen.bubbles[1].id, "Bob", remember=True))
            await session.play_for(12)

            assert [name for name, _ in who_said(host)] == ["Ann", "Bob", "Bob"]
            assert names_kept(front_desk) == ["Ann", "Bob"]

    @played
    async def test_who_pauses_and_carries_on_stays_the_same_person_all_the_while(self) -> None:
        script = [Said("Ann", 1.0, "shall we start now", ROOM), Said("Ann", 4.0, "or wait for the others", ROOM)]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(3.9)
            seen = set()
            while session.now < ALL_SAID_BY_SECONDS:
                await session.play_for(0.1)
                seen |= {name for name, _ in who_said(host)}

            assert seen == {"Voice 1"}

    @played
    async def test_a_name_for_the_session_alone_leaves_the_voice_remembered_as_well_as_it_was(self) -> None:
        script = [
            Said("Ann", 1.0, "yes", ROOM, unlike_themselves=0.3),
            Said("Ann", 5.0, "does everyone here have a chair to sit on", ROOM),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(4.5)
            await host.say(naming(host, 1, "Ann", remember=True))
            await session.play_for(9)
            kept = dict(front_desk.voices_kept)
            await host.say(naming(host, 1, "Annie", remember=False))
            await session.play_for(1)

            assert front_desk.voices_kept == kept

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
            assert [name for name, _ in who_said(late)].count("Ann") == len(who_said(late)) - 1

    @played
    async def test_only_the_remembered_people_who_talk_are_named_to_a_phone(self) -> None:
        front_desk = await remembering_as_ann("Ann")
        script = [Said("Bob", 1.0, "good morning to you all", ROOM), Said("Ann", 9.0, "shall we start", ROOM)]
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
        kept = set(front_desk.voices_kept)
        script = [Said("Bob", 1.0, "good morning to you all", ROOM)]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(8)
            await host.say(naming(host, 1, "ann", remember=True))
            await session.play_for(1)

            assert who_said(host) == [("ann", "good morning to you all")]
            assert set(front_desk.voices_kept) == kept

    @played
    async def test_two_people_remembered_under_one_name_are_both_still_remembered_after_a_session(self) -> None:
        front_desk = FakeFrontDesk()
        for person in ("Ann", "Bob"):
            front_desk.voices_kept |= (await remembering_as_ann(person)).voices_kept
        kept = dict(front_desk.voices_kept)
        async with a_session(front_desk=front_desk) as session:
            await the_host(session)
            await session.play_for(10)

        assert front_desk.voices_kept == kept

    @played
    async def test_a_voice_renamed_elsewhere_to_the_name_of_another_leaves_both_people_remembered(self) -> None:
        front_desk = FakeFrontDesk()
        for person in ("Ann", "Bob"):
            front_desk.voices_kept |= (await remembering_as_ann(person)).voices_kept
        ann, bob = front_desk.voices_kept.values()
        front_desk.voices_kept[bob.id] = EnrolledVoice(bob.id, "Bob", bob.voiceprint)
        script = [Said("Bob", 3.0, "good morning to you all", ROOM)]
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await session.play_for(1)
            front_desk.voices_kept[bob.id] = EnrolledVoice(bob.id, "Ann", bob.voiceprint)
            await host.tap(sound_at(script, "host"))
            await session.play_for(10)

            assert who_said(host) == [("Ann", "good morning to you all")]
            assert front_desk.voices_kept.keys() == {ann.id, bob.id}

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
            Said("Ann", 1.0, "shall we start", ROOM),
            Said("Bob", 4.0, "yes please", ROOM),
            Said("Ann", 7.0, "first we book the hall", ROOM),
        ]
        async with a_session(last_time, front_desk=front_desk) as session:
            host = await the_host(session)
            await host.tap(sound_at(last_time, "host"))
            await session.play_for(13)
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
            names_shown: dict[int, set[str]] = {}
            while session.now < ALL_SAID_BY_SECONDS:
                await session.play_for(0.5)
                for bubble, (name, _) in zip(guest.screen.bubbles, who_said(guest), strict=True):
                    if bubble.voice is not None:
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
) -> AsyncGenerator[tuple[Table, Phone], None]:
    script = ANN_WHILE_BOB_TALKS_LOUDLY
    async with a_session(script, front_desk=front_desk) as session:
        host, guest = await the_host(session), await a_guest(session)
        await host.tap(sound_at(script, "host", background=0.002))
        await guest.tap(sound_at(script, "guest", background=0.0002))
        yield session, host


async def remembering_as_ann(person: str) -> FakeFrontDesk:
    last_time, front_desk = [Said(person, 1.0, "shall we start", ROOM)], FakeFrontDesk()
    async with a_session(last_time, front_desk=front_desk) as session:
        host = await the_host(session)
        await host.tap(sound_at(last_time, "host"))
        await session.play_for(7)
        await host.say(naming(host, 1, "Ann", remember=True))
        await host.say(EndSession())
        await session.ended()
    return front_desk


async def the_host_hearing(session: Table, script: Sequence[Said]) -> Phone:
    host = await the_host(session)
    await host.tap(sound_at(script, "host"))
    await session.play_for(7)
    return host


@asynccontextmanager
async def renamed_elsewhere(
    script: Sequence[Said], front_desk: FakeFrontDesk
) -> AsyncGenerator[tuple[Table, Phone], None]:
    async with a_session(script, front_desk=front_desk) as session:
        host = await the_host_hearing(session, script)
        await host.say(naming(host, 1, "Ann", remember=True))
        await session.play_for(1)
        ((voice_id, kept),) = front_desk.voices_kept.items()
        front_desk.voices_kept[voice_id] = EnrolledVoice(voice_id, "Annie", kept.voiceprint)
        yield session, host
