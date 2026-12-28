from voicewell.session.hearing.listener.fake import Said, sound_at
from voicewell.session.phones.messages import NameVoice
from voicewell.test_session.playing import ROOM, a_guest, a_session, played, the_host, who_said

HOARSE = 0.8
CLEARING = 0.3
BOBS_COLD_CLEARS = (
    Said("Bob", 1.0, "good morning to everyone", ROOM, unlike_themselves=HOARSE),
    Said("Bob", 6.0, "shall we start now", ROOM),
    Said("Bob", 11.0, "first we all go and look at the hall", ROOM, unlike_themselves=CLEARING),
)


class TestTellingVoicesApart:
    @played
    async def test_two_voices_that_prove_to_sound_alike_become_one_on_every_phone(self) -> None:
        async with a_session(BOBS_COLD_CLEARS) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(BOBS_COLD_CLEARS, "host"))
            await session.play_for(10.5)

            for phone in (host, guest):
                assert [voice for voice, _words in who_said(phone)] == ["Voice 1", "Voice 2"]

            await session.play_for(9)
            late = await a_guest(session, name="third")

            for phone in (host, guest, late):
                assert len(phone.screen.bubbles) == len(BOBS_COLD_CLEARS)
                assert len({bubble.voice for bubble in phone.screen.bubbles}) == 1

    @played
    async def test_two_voices_with_names_stay_two_though_they_come_to_sound_alike(self) -> None:
        async with a_session(BOBS_COLD_CLEARS) as session:
            host = await the_host(session)
            await host.tap(sound_at(BOBS_COLD_CLEARS, "host"))
            await session.play_for(10.5)
            await host.say(NameVoice(1, "Bob", remember=False))
            await host.say(NameVoice(2, "Rob", remember=False))
            await session.play_for(9)

            assert who_said(host)[:2] == [("Bob", "good morning to everyone"), ("Rob", "shall we start now")]

    @played
    async def test_someone_whose_first_word_sounds_unlike_them_is_still_one_person(self) -> None:
        script = [
            Said("Ann", 1.0, "does everyone have a chair", ROOM),
            Said("Bob", 5.0, "yes", ROOM, unlike_themselves=HOARSE),
            Said("Ann", 8.0, "then we can start", ROOM),
            Said("Bob", 12.0, "please wait for me", ROOM),
        ]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(19)

            assert who_said(host) == [
                ("Voice 1", "does everyone have a chair"),
                ("Voice 2", "yes"),
                ("Voice 1", "then we can start"),
                ("Voice 2", "please wait for me"),
            ]

    @played
    async def test_a_short_word_that_sounds_a_little_unlike_its_speaker_makes_no_new_person(self) -> None:
        script = [
            Said("Ann", 1.0, "does everyone have a chair", ROOM),
            Said("Ann", 7.0, "right", ROOM, unlike_themselves=HOARSE),
        ]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(11)

            assert who_said(host) == [("Voice 1", "does everyone have a chair"), ("Voice 1", "right")]

    @played
    async def test_a_reply_too_short_to_place_moves_to_its_speaker_on_every_phone_once_they_are_known(self) -> None:
        script = [
            Said("Ann", 1.0, "does everyone have a chair", ROOM),
            Said("Bob", 3.25, "yes", ROOM),
            Said("Bob", 8.0, "but I would like to sit by the window", ROOM),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(7.5)

            for phone in (host, guest):
                assert [voice for voice, _words in who_said(phone)] == ["Voice 1", "Voice 1"]

            await session.play_for(9)

            for phone in (host, guest):
                assert [voice for voice, _words in who_said(phone)] == ["Voice 1", "Voice 2", "Voice 2"]

    @played
    async def test_nine_people_are_told_apart(self) -> None:
        said = [
            ("Ann", "I bring the bread"),
            ("Bob", "I bring the cheese"),
            ("Cho", "I bring the plates"),
            ("Dara", "I bring the water"),
            ("Eve", "I bring the chairs"),
            ("Finn", "I bring the music"),
            ("Gil", "I bring the lamps"),
            ("Hana", "I bring the cups"),
            ("Ivo", "I bring the cake"),
            ("Ann", "then we have it all"),
        ]
        script = [Said(who, 1.0 + 4 * number, words, ROOM) for number, (who, words) in enumerate(said)]
        async with a_session(script) as session:
            host = await the_host(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(46)

            assert [voice for voice, _words in who_said(host)] == [
                "Voice 1",
                "Voice 2",
                "Voice 3",
                "Voice 4",
                "Voice 5",
                "Voice 6",
                "Voice 7",
                "Voice 8",
                "Voice 9",
                "Voice 1",
            ]
