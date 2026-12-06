"""A session, from the outside, entered two ways. Joining and the Front desk asks enter by its startup, put together
with the Listener's fake and the stepped clock: the asks are made as the Front desk makes them, and Stand-in Phones join
as Phones join. Everything heard enters by playing a table of Simulated Phones."""

import asyncio
import itertools
import json
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

import httpx2
import pytest
from starlette.applications import Starlette

from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.fake import SteppedClock
from voicewell.group_voices import GroupVoices, RememberedVoice
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.phone_link import (
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Close,
    GuestsPhone,
    HostsPhone,
)
from voicewell.played_table import (
    TODAYS_BUBBLE_DIALS,
    BubbleDials,
    ClosedAs,
    ClosedBySession,
    LineSaved,
    LiveLine,
    PlayedTable,
    SimulatedPhone,
    StandInPhones,
    play_table,
    timed_on,
)
from voicewell.renting import HOST_PASS_ASK, HostPassAnswer
from voicewell.startups.session_gpu import main, session_gpu

SHARED_SECRET = "shared-secret-1"
ENGLISH = frozenset({"eng_Latn"})
# The models' builds the Listener's fake gives, which a session never asks for.
BUILDS = ("the Listener's fake",)


async def ask_host_pass(session: Starlette, shared_secret: str) -> HostPassAnswer | None:
    """The Host pass ask, carrying `shared_secret`, made of `session` once, as the Front desk makes it."""
    return await HOST_PASS_ASK.make("https://session.voicewell.test", shared_secret, httpx2.ASGITransport(app=session))


async def a_host_pass(session: Starlette) -> str:
    """A Host pass from `session`, asked for with its Shared secret, as the Front desk asks."""
    answer = await ask_host_pass(session, SHARED_SECRET)
    assert answer is not None
    return answer.host_pass


def play(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    spoken_languages: frozenset[str] = ENGLISH,
    fails_at_beat: int | None = None,
    voices: GroupVoices | None = None,
    translator_delay: float = 0.0,
    separating: bool = False,
    rooms: Mapping[str, float] | None = None,
) -> PlayedTable:
    """A session held to `spoken_languages`, with Stand-in Phones playing each of `phones` at the table, by name, the
    first being the Host's Phone and the rest Guests' Phones, from the session's start until `seconds` after it, the
    Listener's fake hearing as `script` says, failing at the beat `fails_at_beat` if given; of the Group whose voices
    are `voices`, or of a Group that remembers nobody; the translator's fake answering each translation
    `translator_delay` seconds after it is asked for, on the session's clock; its Listener separating two voices
    where its Diarizer hears two people at once when `separating`, and colouring each Phone's voiceprints with its
    room's share in `rooms`, by its name."""
    played, _ = play_translating(
        script,
        phones,
        seconds,
        translator_delay=translator_delay,
        spoken_languages=spoken_languages,
        fails_at_beat=fails_at_beat,
        voices=voices,
        separating=separating,
        rooms=rooms,
    )
    return played


def play_translating(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    translator_delay: float = 0.0,
    translator_fails: bool = False,
    bubble_dials: BubbleDials = TODAYS_BUBBLE_DIALS,
    spoken_languages: frozenset[str] = ENGLISH,
    fails_at_beat: int | None = None,
    voices: GroupVoices | None = None,
    separating: bool = False,
    rooms: Mapping[str, float] | None = None,
) -> tuple[PlayedTable, FakeTranslator]:
    """A session played as `play` plays it, its Bubbles made by `bubble_dials`, today's unless given, with the
    translator's fake answering each translation `translator_delay` seconds after it is asked for, failing each if
    `translator_fails`; and that fake, as the session left it."""
    listener = FakeListener(script, BUILDS, fails_at_beat=fails_at_beat, separating=separating, rooms=rooms)
    group = voices if voices is not None else GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group")
    made: list[FakeTranslator] = []

    def translator(clock: SteppedClock) -> FakeTranslator:
        made.append(FakeTranslator(clock, translator_delay))
        made[0].fails = translator_fails
        return made[0]

    played = asyncio.run(
        play_table(
            listener, phones, seconds, group, translator, lambda _: {}, spoken_languages, bubble_dials=bubble_dials
        )
    )
    return played, made[0]


def shown_by(played: PlayedTable, phone: str, at: float | None = None) -> list[tuple[int, str]]:
    """Each line the Phone named `phone` showed at `at` seconds on the session's clock, by default at the end, or
    when it left, its Temporary voice and words, in the order shown."""
    showing = [shown for shown in played.shown[phone] if at is None or shown.at <= at][-1]
    return shown_by_line(showing.lines)


def the_hosts_phone_alone(
    script: Sequence[Said],
    phone: SimulatedPhone,
    seconds: float,
    spoken_languages: frozenset[str] = ENGLISH,
    separating: bool = False,
) -> list[tuple[int, str]]:
    """Each line shown at the end of a session played as `play` plays it, with `phone`, named "host", alone at the
    table, as the Host's Phone: its Temporary voice and words, in the order shown."""
    played = play(script, {"host": phone}, seconds, spoken_languages=spoken_languages, separating=separating)
    return shown_by(played, "host")


async def closed_with(phones: StandInPhones, arrival: Arrival) -> ClosedAs:
    """How the session closes the text connection of a Phone arriving with `arrival`, before telling it anything."""
    try:
        phone = await phones.arrive(arrival)
    except ClosedBySession as closed:
        return closed.close
    raise AssertionError(f"the Phone was told {phone.told} rather than closed")


def shown_by_line(shown: Sequence[LineSaved | LiveLine]) -> list[tuple[int, str]]:
    """Each Saved line a Phone shows, its Temporary voice and words, in the order shown."""
    return [(line.voice, line.words) for line in shown if isinstance(line, LineSaved)]


def showings(played: PlayedTable) -> list[list[tuple[int | str, ...]]]:
    """Everything the Host's Phone showed, in turn, from when it was let in: each line it showed, in the order shown,
    a Saved line as its Temporary voice and words, and a Live line, which shows no voice, as "live" with its final
    words and then those that may still change."""
    return [
        [
            (line.voice, line.words) if isinstance(line, LineSaved) else ("live", line.final, line.provisional)
            for line in shown.lines
        ]
        for shown in played.shown["host"]
    ]


def bubble_showings(played: PlayedTable, phone: str) -> list[list[tuple[str, str]]]:
    """Every Bubble the Phone named `phone` showed, in turn, from when it was let in: each Bubble it showed, in the
    order shown, as its translated words and then its spoken words, shown in grey; only changes to its Bubbles
    count."""
    showings = [[(bubble.translated, bubble.spoken) for bubble in shown.bubbles] for shown in played.shown[phone]]
    return [showing for before, showing in zip([None, *showings], showings, strict=False) if showing != before]


def bubble_voices(played: PlayedTable, phone: str) -> list[list[tuple[int, str]]]:
    """Every Bubble the Phone named `phone` showed, in turn, from when it was let in: each Bubble it showed, in the
    order shown, as its Temporary voice, 0 for none, and its translated words; only changes to them count."""
    showings = [[(bubble.voice, bubble.translated) for bubble in shown.bubbles] for shown in played.shown[phone]]
    return [showing for before, showing in zip([None, *showings], showings, strict=False) if showing != before]


def shared_trips(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    """Each Shared trip's App log entry, in the order written."""
    prefix = "Shared trip "
    return [
        json.loads(record.getMessage().removeprefix(prefix))
        for record in caplog.records
        if record.getMessage().startswith(prefix)
    ]


def a_session(clock: SteppedClock) -> Starlette:
    """A session's web interface, as its startup puts it together, hearing through the Listener's fake, which hears
    nothing, on the stepped clock `clock`."""
    return session_gpu(
        SHARED_SECRET,
        FakeListener([], BUILDS),
        clock,
        GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group"),
        ENGLISH,
        FakeTranslator(clock, delay=0),
    )


class TestJoining:
    def test_the_hosts_phone_is_told_the_invite_and_a_guests_phone_that_arrives_with_it_is_let_in(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock)
            async with StandInPhones(session, clock) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                assert isinstance(hosts_phone.told, HostsPhone)
                assert hosts_phone.told == HostsPhone(hosts_phone.told.invite, hosts_phone.told.audio_path)

                guests_phone = await phones.arrive(ArrivalWithInvite(hosts_phone.told.invite))
                assert guests_phone.told == GuestsPhone(guests_phone.told.audio_path)

        asyncio.run(joining())

    def test_a_host_pass_lets_in_only_the_first_phone_that_arrives_with_it(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock)
            host_pass = await a_host_pass(session)
            async with StandInPhones(session, clock) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(host_pass))
                await hosts_phone.leave()

                assert await closed_with(phones, ArrivalWithHostPass(host_pass)) is Close.NOT_LET_IN

        asyncio.run(joining())

    def test_a_phone_that_arrives_with_another_invite_is_refused(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock)
            async with StandInPhones(session, clock) as phones:
                assert await closed_with(phones, ArrivalWithInvite("another-invite")) is Close.NOT_LET_IN

        asyncio.run(joining())

    def test_an_audio_connection_opened_with_another_key_is_refused(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock)
            async with StandInPhones(session, clock) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                await hosts_phone.open_audio_at("/phone/audio?key=another-key")
                await hosts_phone.settled()

                with pytest.raises(ClosedBySession) as closed:
                    hosts_phone.timing_checks()
                assert closed.value.close is Close.NOT_LET_IN

        asyncio.run(joining())


class TestFrontDeskAsks:
    def test_an_ask_with_another_shared_secret_gets_no_host_pass(self) -> None:
        assert asyncio.run(ask_host_pass(a_session(SteppedClock()), "another-shared-secret")) is None


class TestStartingOnAGpu:
    def test_a_session_started_without_a_working_gpu_refuses_to_start_and_says_why(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The checks run on a machine with no GPU the GPU listener can use (ADR 130).
        monkeypatch.setenv("SHARED_SECRET", SHARED_SECRET)
        with pytest.raises(SystemExit) as refused:
            main()
        assert "no working GPU" in str(refused.value.code)


class TestTheTranscript:
    def test_a_phones_spoken_words_are_saved_lines_each_credited_to_a_temporary_voice(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 12.0, "sounds good", heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=17)

        assert transcript == [(1, "good morning everyone"), (1, "shall we start"), (2, "sounds good")]

    def test_a_phone_that_sends_at_44_1_khz_is_transcribed_like_one_that_sends_at_48_khz(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1}),
        ]

        at_44_1_khz = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host"), rate=44_100), seconds=11)
        at_48_khz = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host"), rate=48_000), seconds=11)

        assert at_44_1_khz == at_48_khz
        assert at_44_1_khz == [(1, "good morning everyone"), (1, "shall we start")]

    def test_a_phones_last_words_are_saved_when_the_session_ends_with_no_pause_after_them(self) -> None:
        # Ann's words become final at the beat at 8 s, and the session ends at 8.5 s, before any pause after them. Her
        # line is saved once its Recording has been heard to the end.
        script = [Said("Ann", 6.0, "good night", heard_by={"host": 0.1})]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=8.5)

        assert [(line.voice, [word.text for word in line.words]) for line in played.saved] == [(1, ["good", "night"])]

    def test_a_phone_that_stops_recording_and_stays_shows_the_last_saved_line_saved_as_hearing_ends(self) -> None:
        # Ann's line is saved only once the Phone's Recording has been heard to the end; the Phone stays until then.
        script = [Said("Ann", 6.0, "good night", heard_by={"host": 0.1})]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=8.5)

        assert shown_by(played, "host") == [(1, "good night")]

    def test_audio_a_phone_sends_before_it_taps_to_record_is_not_heard(self) -> None:
        script = [
            Said("Ann", 1.0, "before the tap", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "after it", heard_by={"host": 0.1}),
        ]
        sends_before_its_tap = SimulatedPhone(
            sound_at(script, "host"), taps_at_own_clock=5.0, sends_before_its_tap=True
        )

        transcript = the_hosts_phone_alone(script, sends_before_its_tap, seconds=11)

        assert transcript == [(1, "after it")]

    def test_text_a_phone_sends_that_is_no_message_is_dropped_and_its_recording_goes_on(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1}),
        ]
        sends_unreadable = SimulatedPhone(sound_at(script, "host"), sends_unreadable=True)

        transcript = the_hosts_phone_alone(script, sends_unreadable, seconds=11)

        assert transcript == [(1, "good morning everyone"), (1, "shall we start")]

    def test_transcription_is_held_to_the_scripts_of_the_spoken_languages(self) -> None:
        script = [
            # The speech model's likeliest guesses spell this English in Cyrillic letters, its next in Latin ones.
            Said("Ann", 1.0, "good morning", heard_by={"host": 0.1}, misheard_by={"host": "гоод морнинг"}),
            Said("Ann", 6.0, "안녕하세요", heard_by={"host": 0.1}),
        ]

        hosts_phone = SimulatedPhone(sound_at(script, "host"))
        in_english = the_hosts_phone_alone(script, hosts_phone, seconds=11)
        in_english_and_korean = the_hosts_phone_alone(
            script, hosts_phone, seconds=11, spoken_languages=frozenset({"eng_Latn", "kor_Hang"})
        )

        assert in_english == [(1, "good morning")]
        assert in_english_and_korean == [(1, "good morning"), (1, "안녕하세요")]


class TestWordStatistics:
    def test_a_misheard_word_shows_as_the_likelier_word_the_speech_model_nearly_guessed(self) -> None:
        # The speech model is a little surer of "morming", no word at all, than of "morning".
        script = [
            Said(
                "Ann",
                1.0,
                "good morning everyone",
                heard_by={"host": 0.1},
                misheard_by={"host": "good morming everyone"},
                unsure=True,
            )
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=7)

        assert transcript == [(1, "good morning everyone")]

    def test_a_live_line_shows_the_likelier_word_the_speech_model_nearly_guessed(self) -> None:
        # The speech model is a little surer of "morming", no word at all, than of "morning".
        script = [
            Said(
                "Ann",
                1.0,
                "good morning everyone",
                heard_by={"host": 0.1},
                misheard_by={"host": "good morming everyone"},
                unsure=True,
            )
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=7)

        assert showings(played) == [
            [],
            [("live", "", "good morning")],
            [("live", "good morning everyone", "")],
            [(1, "good morning everyone")],
        ]


class TestPhonesShowSavedLines:
    def test_every_phone_in_a_session_is_sent_each_saved_line_once_it_is_saved(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=16)

        assert {name: shown_by(played, name) for name in phones} == {
            "host": [(1, "good morning everyone"), (1, "shall we start")],
            "guest": [(1, "good morning everyone"), (1, "shall we start")],
        }

    def test_a_phone_let_in_late_is_sent_every_saved_line_so_far(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1}),
        ]
        # The Guest's Phone is let in at 12 s, and never taps to record.
        late = SimulatedPhone(sound_at(script, "guest"), arrives_at=12.0, taps_at_own_clock=30.0)

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host")), "guest": late}, seconds=16)

        assert shown_by(played, "guest") == [(1, "good morning everyone"), (1, "shall we start")]

    def test_a_phone_that_leaves_is_sent_nothing_more(self) -> None:
        # The Host's Phone leaves at 8 s, before Ann's second line, which the Guest's Phone alone hears.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 12.0, "shall we start", heard_by={"guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), leaves_at=8.0),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=20)

        assert {name: shown_by(played, name) for name in phones} == {
            "host": [(1, "good morning everyone")],
            "guest": [(1, "good morning everyone"), (1, "shall we start")],
        }


class TestPhonesShowLiveLines:
    def test_a_live_line_shows_words_as_they_are_heard_with_no_voice_until_its_saved_line_replaces_it(self) -> None:
        # The Hearing grid hears a 4 s window every 2 s, and a word is final once the Grid run that heard it in the
        # middle of its window, from 3 s to 1 s before the beat, has heard it (ADR 121). Each word lasts half a second.
        script = [
            Said("Ann", 1.0, "good morning everyone shall we start", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=13)

        ann = (1, "good morning everyone shall we start")
        assert showings(played) == [
            [],
            # At the beat at 2 s, "good morning", said from 1 s, is heard past the run's middle, so may still change.
            [("live", "", "good morning")],
            # At the beat at 4 s, the words said from 1 s to 3 s are final.
            [("live", "good morning everyone shall", "we start")],
            # At the beat at 6 s, the rest are final, and the pause after them is certain.
            [ann],
            [ann, ("live", "", "first the")],
            [ann, ("live", "first the hall", "")],
            # Saved with the words its Live line showed as final.
            [ann, (1, "first the hall")],
        ]

    def test_someone_heard_talking_before_any_of_their_words_shows_listening_dots_until_they_stop(self) -> None:
        # Bob mumbles too faintly for the speech model to hear a word, though the Diarizer hears him talk.
        script = [
            Said("Ann", 1.0, "good morning", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "mm hm right so", heard_by={"host": 0.005}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=12)

        ann = (1, "good morning")
        assert showings(played) == [[], [("live", "", "good morning")], [ann], [ann, ("live", "", "")], [ann]]

    def test_missing_audio_ends_a_live_line(self) -> None:
        # Ann doesn't pause, but the Phone never sends the half second in which she says "three".
        script = [Said("Ann", 2.0, "one two three four five six", heard_by={"host": 0.1})]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"), missing=((3.0, 3.5),))}, seconds=10)

        assert showings(played) == [
            [],
            # "four", heard past the Missing audio, is not shown on the Live line it ends.
            [("live", "one two", "")],
            [(1, "one two"), ("live", "four five six", "")],
            [(1, "one two"), (1, "four five six")],
        ]

    def test_two_people_talking_at_once_on_different_phones_get_a_live_line_each(self) -> None:
        # Ann sits by the Host's Phone and Bob by the Guest's, and each Phone hears the other person faintly.
        ann = "so I think we should book the hall for friday"
        bob = "no wait the hall is taken"
        script = [
            Said("Ann", 1.0, ann, heard_by={"host": 0.1, "guest": 0.03}),
            Said("Bob", 4.0, bob, heard_by={"host": 0.03, "guest": 0.1}),
        ]
        by_ann = SimulatedPhone(sound_at(script, "host"))
        by_bob = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": by_ann, "guest": by_bob}, seconds=11)

        assert showings(played) == [
            [],
            [("live", "", "so I")],
            [("live", "so I think we", "should book")],
            [("live", "so I think we should book the hall", "for friday"), ("live", "no wait", "the hall")],
            [(1, ann), ("live", bob, "")],
            [(1, ann), (2, bob)],
        ]


# Five translated words held back, so a test of what is held back sees it whatever today's count is.
FIVE_HELD_BACK = BubbleDials(held_back=5)


class TestBubbles:
    def test_a_reader_in_korean_sees_spoken_words_in_grey_in_a_bubble_until_their_translation_replaces_them(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1})]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=7,
            translator_delay=1.0,
            bubble_dials=FIVE_HELD_BACK,
        )

        # The translator's fake answers with the words in capitals, tagged with the Reading language. Until the sentence
        # is finished, the last few words of its translation are held back, and their spoken words with them.
        assert bubble_showings(played, "host") == [
            [],
            [("", "good morning")],
            [("", "")],
            [("", "everyone.")],
            [("[kor_Hang] GOOD MORNING EVERYONE.", "")],
        ]

    def test_the_last_few_translated_words_of_an_unfinished_sentence_are_held_back_and_their_spoken_words_with_them(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "we should book the hall for friday morning.", heard_by={"host": 0.1})]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")}, seconds=9)

        # While the sentence is unfinished, the reader sees the start of what was heard translated, then a gap, then
        # perhaps the words heard last in grey; read back through the translator's fake, its translation is the
        # spoken words in capitals after a tag.
        unfinished = [
            (shown.bubbles[0], [*line.final.split(), *line.provisional.split()])
            for shown in played.shown["host"]
            for line in shown.lines
            if isinstance(line, LiveLine) and line.provisional and shown.bubbles
        ]
        assert unfinished
        for bubble, heard in unfinished:
            translated = bubble.translated.removeprefix("[kor_Hang]").lower().split()
            grey = bubble.spoken.split()
            assert translated == heard[: len(translated)]
            assert grey == heard[len(heard) - len(grey) :]
            assert len(translated) + len(grey) < len(heard)
        assert any(bubble.translated for bubble, _ in unfinished)
        assert bubble_showings(played, "host")[-1] == [("[kor_Hang] WE SHOULD BOOK THE HALL FOR FRIDAY MORNING.", "")]

    def test_a_finished_sentence_stops_changing_and_only_the_speech_after_it_is_translated_again(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone. shall we start with the budget.", heard_by={"host": 0.1})]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=10,
            bubble_dials=FIVE_HELD_BACK,
        )

        # The translator's fake tags each answer, so each sentence translated alone carries its own tag.
        finished = "[kor_Hang] GOOD MORNING EVERYONE."
        shown = [translated for showing in bubble_showings(played, "host") for translated, _ in showing]
        assert all(translated.startswith(finished) for translated in shown[shown.index(finished) :])
        assert shown[-1] == f"{finished} [kor_Hang] SHALL WE START WITH THE BUDGET."

    def test_an_unfinished_sentence_shows_its_held_back_words_once_the_session_has_heard_everything(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=7,
            bubble_dials=FIVE_HELD_BACK,
        )

        # Ann stops mid-sentence and the session ends: none of her words can change any more, so none is held back.
        assert bubble_showings(played, "host")[-2:] == [
            [("", "")],
            [("[kor_Hang] GOOD MORNING EVERYONE", "")],
        ]

    def test_an_unfinished_sentence_shows_its_held_back_words_once_someone_else_speaking_at_length_ends_it(
        self,
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Bob", 3.5, "I would rather we met on monday", heard_by={"host": 0.1}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")}, seconds=13)

        # Bob speaking at length ends Ann's Bubble, all its words saved: it shows whole while Bob still talks.
        ann_whole = [
            shown.at
            for shown in played.shown["host"]
            if shown.bubbles and shown.bubbles[0].translated == "[kor_Hang] GOOD MORNING EVERYONE"
        ]
        assert ann_whole
        assert ann_whole[0] < 8.0

    def test_the_meeting_sent_with_each_translation_gives_each_speaker_by_their_voices_number(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Bob", 4.5, "shall we start.", heard_by={"host": 0.1}),
        ]

        _, translator = play_translating(
            script, {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")}, seconds=10
        )

        # Bob's speech goes with what Ann said before it, credited to her voice, as heard and translated.
        (bobs_last,) = [asked for asked in translator.asked if asked.speech == "shall we start."][-1:]
        assert [(line.voice, line.spoken, line.translated) for line in bobs_last.meeting] == [
            (1, "good morning everyone.", "[kor_Hang] GOOD MORNING EVERYONE.")
        ]

    def test_a_phone_that_hasnt_chosen_a_reading_language_reads_english_as_heard_with_no_bubble(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest")),
        }

        played = play(script, phones, seconds=7)

        # Ann heard on the guest's Phone too shows one Bubble, as she shows one Live line.
        assert bubble_showings(played, "host")[-1] == [("[kor_Hang] GOOD MORNING EVERYONE.", "")]
        assert bubble_showings(played, "guest") == [[]]
        assert shown_by(played, "guest") == [(1, "good morning everyone.")]

    def test_a_phone_that_chooses_a_reading_language_not_offered_reads_english_and_nothing_is_translated(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1})]

        # Klingon is no Reading language Voicewell offers, so the session pays for no translation into it.
        played, translator = play_translating(
            script, {"host": SimulatedPhone(sound_at(script, "host"), reads_in="tlh_Latn")}, seconds=7
        )

        assert translator.asked == []
        assert bubble_showings(played, "host") == [[]]
        assert shown_by(played, "host") == [(1, "good morning everyone.")]

    def test_a_phone_that_chooses_a_reading_language_late_is_sent_every_bubble_in_it_so_far(self) -> None:
        # Ann's first line ends in a full stop, so the translator's fake marks a natural end there.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "shall we start.", heard_by={"host": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), arrives_at=5.0, reads_in="kor_Hang"),
        }

        played = play(script, phones, seconds=13)

        assert bubble_showings(played, "guest")[1] == [("[kor_Hang] GOOD MORNING EVERYONE.", "")]
        assert bubble_showings(played, "guest")[-1] == [
            ("[kor_Hang] GOOD MORNING EVERYONE.", ""),
            ("[kor_Hang] SHALL WE START.", ""),
        ]


class TestSlowTranslations:
    @pytest.mark.parametrize(("delay", "fails"), [(30.0, False), (0.0, True)], ids=["past the time limit", "failing"])
    def test_a_translation_past_the_time_limit_or_failed_is_given_up_unretried_and_the_spoken_words_stay_shown(
        self, delay: float, fails: bool
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]

        played, translator = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=7,
            translator_delay=delay,
            translator_fails=fails,
        )

        assert bubble_showings(played, "host") == [
            [],
            [("", "good morning")],
            [("", "good morning everyone")],
        ]
        # Each change asks once, and nothing asks again.
        assert [asked.speech for asked in translator.asked] == ["good morning", "good morning everyone"]

    def test_one_translation_is_out_at_a_time_and_one_for_words_since_changed_is_never_shown(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone shall we start with the budget today.", heard_by={"host": 0.1})
        ]

        # Each translation takes 3 s, within a 5 s time limit, while Ann's words change every 2 s.
        played, translator = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=12,
            translator_delay=3.0,
            bubble_dials=BubbleDials(time_limit=5.0),
        )

        assert bubble_showings(played, "host") == [
            [],
            [("", "good morning")],
            [("", "good morning everyone shall we start")],
            [("", "good morning everyone shall we start with the budget today.")],
            [("[kor_Hang] GOOD MORNING EVERYONE SHALL WE START WITH THE BUDGET TODAY.", "")],
        ]
        # Each answer for words since changed asks again at once, with the latest words.
        assert [asked.speech for asked in translator.asked] == [
            "good morning",
            "good morning everyone shall we start",
            "good morning everyone shall we start with the budget today.",
        ]

    def test_live_lines_and_saved_lines_show_on_time_while_a_translation_is_out(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone shall we start with the budget today", heard_by={"host": 0.1})
        ]

        # The first translation is out for the whole session.
        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=12,
            translator_delay=30.0,
            bubble_dials=BubbleDials(time_limit=60.0),
        )

        lines_shown = [
            (round(shown.at, 1), lines) for shown, lines in zip(played.shown["host"], showings(played), strict=True)
        ]
        assert [(at, lines) for at, lines in lines_shown if at <= 12] == [
            (0.0, []),
            (2.2, [("live", "", "good morning")]),
            (4.2, [("live", "good morning everyone shall", "we start")]),
            (6.2, [("live", "good morning everyone shall we start with the", "budget today")]),
            (8.2, [(1, "good morning everyone shall we start with the budget today")]),
        ]

    def test_phones_reading_one_language_share_its_translation_and_a_language_nobody_reads_is_not_translated(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), reads_in="kor_Hang"),
            "visitor": SimulatedPhone(sound_at(script, "visitor"), reads_in="jpn_Jpan", leaves_at=3.0),
            "listener": SimulatedPhone(sound_at(script, "listener")),
        }

        played, translator = play_translating(script, phones, seconds=7)

        # Japanese is read only until its one reader leaves, and English, as heard, never.
        assert [(asked.reading_language, asked.speech) for asked in translator.asked] == [
            ("jpn_Jpan", "good morning"),
            ("kor_Hang", "good morning"),
            ("kor_Hang", "good morning everyone"),
        ]
        assert bubble_showings(played, "guest") == bubble_showings(played, "host")


class TestATranslatorOnItsOwnClock:
    def test_each_answer_shows_exactly_as_long_after_it_was_asked_for_as_it_took_on_the_translators_clock(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning", heard_by={"host": 0.1})]
        # The translator takes 0.3 s on a clock of its own, as the Bench's takes Haiku's real time on the Mac's; and no
        # translated word is held back, so each answer shows whole.
        its_own = SteppedClock()

        played = asyncio.run(
            play_table(
                FakeListener(script, BUILDS),
                {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
                7,
                GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group"),
                timed_on(its_own, FakeTranslator(its_own, 0.3)),
                lambda _: {},
                bubble_dials=BubbleDials(held_back=0),
            )
        )

        # The spoken words show in grey at once, and their translation 0.3 s later, on the session's clock.
        first_shown: dict[tuple[tuple[str, str], ...], float] = {}
        for shown in played.shown["host"]:
            first_shown.setdefault(tuple((bubble.translated, bubble.spoken) for bubble in shown.bubbles), shown.at)
        assert first_shown == {
            (): 0.0,
            (("", "good morning"),): 2.2,
            (("[kor_Hang] GOOD MORNING", ""),): 2.5,
        }


# Every translated word shown, none held back, so a test of how Bubbles are cut sees each translation whole.
EVERY_WORD_SHOWN = BubbleDials(held_back=0)


class TestCuttingAndNamingBubbles:
    def test_a_bubble_shows_no_voice_until_its_first_saved_line(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=7,
            bubble_dials=EVERY_WORD_SHOWN,
        )

        assert bubble_voices(played, "host") == [
            [],
            [(0, "[kor_Hang] GOOD MORNING")],
            [(0, "[kor_Hang] GOOD MORNING EVERYONE")],
            [(1, "[kor_Hang] GOOD MORNING EVERYONE")],
        ]

    def test_a_persons_bubble_runs_on_past_their_pauses_until_the_translator_marks_a_natural_end(self) -> None:
        # Ann pauses after each line; her second ends in a full stop, where the translator's fake marks a natural end.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Ann", 4.5, "shall we start.", heard_by={"host": 0.1}),
            Said("Ann", 8.0, "first the budget", heard_by={"host": 0.1}),
        ]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=13,
            bubble_dials=EVERY_WORD_SHOWN,
        )

        assert shown_by(played, "host") == [
            (1, "good morning everyone"),
            (1, "shall we start."),
            (1, "first the budget"),
        ]
        assert bubble_showings(played, "host")[-1] == [
            ("[kor_Hang] GOOD MORNING EVERYONE SHALL WE START.", ""),
            ("[kor_Hang] FIRST THE BUDGET", ""),
        ]

    def test_someones_short_words_while_another_person_talks_are_a_bubble_of_their_own_leaving_theirs_whole(
        self,
    ) -> None:
        # Bob's "yeah" drowns out Ann's "five" on the one Phone at the table, cutting her speech into two Saved lines.
        script = [
            Said("Ann", 1.0, "one two three four five six seven eight", heard_by={"host": 0.1}),
            Said("Bob", 3.0, "yeah", heard_by={"host": 0.2}),
        ]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=9,
            bubble_dials=EVERY_WORD_SHOWN,
        )

        assert shown_by(played, "host") == [(1, "one two three four"), (2, "yeah"), (1, "six seven eight")]
        assert bubble_voices(played, "host")[-1] == [
            (1, "[kor_Hang] ONE TWO THREE FOUR SIX SEVEN EIGHT"),
            (2, "[kor_Hang] YEAH"),
        ]

    def test_someone_else_speaking_at_length_ends_a_persons_bubble(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Bob", 3.5, "I would rather we met on monday", heard_by={"host": 0.1}),
            Said("Ann", 8.5, "shall we start", heard_by={"host": 0.1}),
        ]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=13,
            bubble_dials=EVERY_WORD_SHOWN,
        )

        assert shown_by(played, "host") == [
            (1, "good morning everyone"),
            (2, "I would rather we met on monday"),
            (1, "shall we start"),
        ]
        assert bubble_voices(played, "host")[-1] == [
            (1, "[kor_Hang] GOOD MORNING EVERYONE"),
            (2, "[kor_Hang] I WOULD RATHER WE MET ON MONDAY"),
            (1, "[kor_Hang] SHALL WE START"),
        ]

    def test_when_two_voices_are_joined_their_bubbles_keep_their_text_and_only_the_voice_changes_with_nothing_asked(
        self,
    ) -> None:
        script = ann_unsure_then_sure(heard_by={"host": 0.1})
        played, translator = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=31,
            bubble_dials=EVERY_WORD_SHOWN,
        )

        # Her short first lines were a voice of their own, each a Bubble, as her second sounded like nobody at first.
        # Her two voices are joined as she says "the time"; her first Bubbles then show the voice the other has.
        shown = bubble_voices(played, "host")
        assert [bubbles[:2] for bubbles in shown[9:11]] == [
            [(1, "[kor_Hang] YES"), (1, "[kor_Hang] MM RIGHT")],
            [(2, "[kor_Hang] YES"), (2, "[kor_Hang] MM RIGHT")],
        ]
        # They were asked to be translated only while she said them.
        speech = [asked.speech for asked in translator.asked]
        assert [said for said in speech if not said.startswith("so the plan")] == ["yes", "mm", "mm right"]


class TestEveryPhoneOnOneSessionClock:
    def test_a_phone_with_its_own_clock_and_varied_round_trips_has_its_words_heard_at_the_right_session_time(
        self,
    ) -> None:
        # Ann, heard by both Phones, gives the Clock match shared sound; Bob is heard by the Guest's Phone alone, and
        # is heard at all only where its audio is placed within a few milliseconds of the session's clock. Each Phone
        # answers its timing checks over round trips of anything from 20 ms to 200 ms, as a busy network carries them.
        script = [
            *(Said("Ann", at, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}) for at in (1, 21, 41)),
            Said("Bob", 55.0, "hello from the far end", heard_by={"guest": 0.1}),
        ]
        hosts_phone = SimulatedPhone(sound_at(script, "host"), round_trips=(0.02, 0.2), seed=1)
        guest = SimulatedPhone(
            sound_at(script, "guest"),
            clock_offset=0.21,
            drift_ppm=300,
            stamps_late_by=0.12,
            round_trips=(0.02, 0.2),
            seed=2,
        )

        played = play(script, {"host": hosts_phone, "guest": guest}, seconds=62)

        assert [words for _, words in shown_by(played, "host")] == [
            *(["good morning everyone"] * 3),
            "hello from the far end",
        ]

    def test_a_phone_that_taps_in_late_is_heard_from_the_latest_stretch_kept_before_it_was_placed(self) -> None:
        # Bob talks to the late Phone alone, before anything both Phones hear lets the Clock match place it.
        script = [
            Said("Bob", 11.0, "sorry I am late", heard_by={"guest": 0.1}),
            Said("Ann", 16.0, "welcome to the table", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        # It taps when its own clock reads 9.91 s, which it reaches just before 10 s on the session's.
        late = SimulatedPhone(
            sound_at(script, "guest"), taps_at_own_clock=9.91, clock_offset=-0.08, drift_ppm=-100, stamps_late_by=0.2
        )

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host")), "guest": late}, seconds=22)

        assert [words for _, words in shown_by(played, "host")] == [
            "sorry I am late",
            "welcome to the table",
        ]

    def test_the_transcript_keeps_going_on_an_unjumped_clock_after_the_reference_phone_leaves(self) -> None:
        # The Host's Phone, the reference, leaves at 10 s. The Guest's Phone keeps its place, so Bob, heard by it alone,
        # is heard where he spoke; a Phone joining afterwards is placed by what it and the Guest's Phone both hear.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Cy", 16.0, "can you hear me", heard_by={"guest": 0.1, "another guest": 0.1}),
            Said("Bob", 22.0, "we can hear you", heard_by={"guest": 0.1}),
            Said("Dee", 26.0, "good to be here", heard_by={"another guest": 0.1}),
        ]
        leaves = SimulatedPhone(sound_at(script, "host"), leaves_at=10.0)
        guest = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.21, drift_ppm=100, stamps_late_by=0.15)
        # It taps when its own clock reads 13.9 s, which it reaches just before 14 s on the session's.
        joins_later = SimulatedPhone(
            sound_at(script, "another guest"),
            taps_at_own_clock=13.9,
            clock_offset=-0.05,
            drift_ppm=-60,
            stamps_late_by=0.1,
        )

        played = play(script, {"host": leaves, "guest": guest, "another guest": joins_later}, seconds=32)

        assert [words for _, words in shown_by(played, "guest")] == [
            "good morning everyone",
            "can you hear me",
            "we can hear you",
            "good to be here",
        ]

    def test_a_stalled_phone_holds_the_others_words_back_only_briefly_and_is_heard_once_it_catches_up(self) -> None:
        # The Host's Phone, the reference, sends nothing from 8 s to 20 s, then everything it heard meanwhile; quiet
        # past the handover, it is matched against the Guest's Phone when it comes back.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 10.0, "are you still there", heard_by={"guest": 0.1}),
            Said("Ann", 14.0, "my signal dropped", heard_by={"host": 0.1}),
        ]
        stalls = SimulatedPhone(sound_at(script, "host"), stalls=((8.0, 20.0),))
        guest = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, drift_ppm=50, stamps_late_by=0.1)

        played = play(script, {"host": stalls, "guest": guest}, seconds=24)

        assert [words for _, words in shown_by(played, "guest", at=18.0)] == [
            "good morning everyone",
            "are you still there",
        ]
        assert [words for _, words in shown_by(played, "guest")] == [
            "good morning everyone",
            "are you still there",
            "my signal dropped",
        ]

    def test_missing_audio_cuts_a_saved_line_and_adds_no_words(self) -> None:
        # Ann doesn't pause, but the Phone never sends the half second in which she says "three".
        script = [Said("Ann", 2.0, "one two three four five six", heard_by={"host": 0.1})]

        transcript = the_hosts_phone_alone(
            script, SimulatedPhone(sound_at(script, "host"), missing=((3.0, 3.5),)), seconds=10
        )

        assert transcript == [(1, "one two"), (1, "four five six")]


class TestWhoIsTalking:
    def test_one_person_heard_by_three_phones_is_one_temporary_voice(self) -> None:
        # Bob, heard by every Phone, lets the Clock match place them. Then Ann walks round the table, heard by one Phone
        # at a time, and sits down by the third, where all three hear her at once.
        script = [
            Said("Bob", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1, "another guest": 0.1}),
            Said("Ann", 6.0, "hello from here", heard_by={"host": 0.1}),
            Said("Ann", 11.0, "and from here", heard_by={"guest": 0.1}),
            Said("Ann", 16.0, "and here too", heard_by={"another guest": 0.1}),
            Said("Ann", 21.0, "now you all hear me", heard_by={"host": 0.03, "guest": 0.05, "another guest": 0.1}),
        ]
        guests = {
            name: SimulatedPhone(sound_at(script, name), clock_offset=offset, stamps_late_by=0.1)
            for name, offset in (("guest", 0.1), ("another guest", -0.2))
        }

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host")), **guests}, seconds=27)

        assert shown_by(played, "host") == [
            (1, "good morning everyone"),
            (2, "hello from here"),
            (2, "and from here"),
            (2, "and here too"),
            (2, "now you all hear me"),
        ]

    def test_two_people_taking_turns_on_one_phone_are_two_voices(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1}),
            Said("Bob", 10.0, "it is booked", heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=15)

        assert transcript == [
            (1, "shall we start"),
            (2, "yes please"),
            (1, "first the hall"),
            (2, "it is booked"),
        ]


class TestJoiningVoices:
    def test_a_person_whose_first_turns_started_two_voices_is_shown_as_one_on_every_phone_once_their_speech_sounds_alike(
        self,
    ) -> None:
        script = ann_unsure_then_sure(heard_by={"host": 0.1, "guest": 0.05})
        by_ann = SimulatedPhone(sound_at(script, "host"))
        across = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": by_ann, "guest": across}, seconds=31)

        # Her short first lines were shown in a voice of their own.
        assert shown_by(played, "host", at=15.0) == [(1, "yes"), (1, "mm right"), (2, PLAN)]
        # Once her pooled speech clearly sounds alike, every line she said shows one voice, on every Phone.
        for phone in ("host", "guest"):
            shown = shown_by(played, phone)
            assert [words for _, words in shown] == ["yes", "mm right", PLAN, HALL, TIME, FOOD]
            assert len({voice for voice, _ in shown}) == 1

    def test_a_shown_lines_voice_change_is_recorded_with_when_it_happened(self) -> None:
        script = ann_unsure_then_sure(heard_by={"host": 0.1})

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=31)

        # When the Host's Phone first showed her first line, and in which voice, and each time its voice changed: once,
        # at the beat after the one at which her third full line was first heard mid-window.
        voices_of_her_first_line = [
            (shown.at, line.voice)
            for shown in played.shown["host"]
            for line in shown.lines
            if isinstance(line, LineSaved) and line.id == 0
        ]
        changes = [voices_of_her_first_line[0]] + [
            now for before, now in itertools.pairwise(voices_of_her_first_line) if now[1] != before[1]
        ]
        assert changes == [(4.2, 1), (20.2, 2)]

    def test_a_voice_change_leaves_the_lines_words_and_edges_as_shown(self) -> None:
        script = ann_unsure_then_sure(heard_by={"host": 0.1})

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=31)

        # Each Saved line the Host's Phone showed, apart from its voice, is as it was first shown in everything shown.
        first_shown: dict[int, tuple[str, float, int]] = {}
        for shown in played.shown["host"]:
            for line in shown.lines:
                if isinstance(line, LineSaved):
                    first_shown.setdefault(line.id, (line.words, line.said_at, line.live_line))
                    assert (line.words, line.said_at, line.live_line) == first_shown[line.id]
        assert [words for words, _, _ in first_shown.values()] == ["yes", "mm right", PLAN, HALL, TIME, FOOD]

    def test_a_person_heard_about_equally_by_two_phones_is_joined_into_one_voice_and_their_words_shown_once(
        self,
    ) -> None:
        # Ann sits between the Host's Phone and the Guest's, which hear her about equally, so each beat is a close
        # call, while her two voices are joined.
        script = ann_unsure_then_sure(heard_by={"host": 0.11, "guest": 0.1, "across": 0.01})

        played = play(script, TestCloseCalls.three_phones(script), seconds=31)

        for phone in ("host", "guest", "across"):
            shown = shown_by(played, phone)
            assert [words for _, words in shown] == ["yes", "mm right", PLAN, HALL, TIME, FOOD]
            assert len({voice for voice, _ in shown}) == 1

    def test_two_people_who_dont_clearly_sound_alike_are_never_joined(self) -> None:
        # Ann only ever says short words the voiceprint is unsure of, between Bob's long turns.
        script = [
            Said("Ann", 1.0, "yes", heard_by={"host": 0.1}, voice_unsure=True),
            Said("Bob", 3.0, PLAN, heard_by={"host": 0.1}),
            Said("Ann", 7.5, "mm right", heard_by={"host": 0.1}, voice_unsure=True),
            Said("Bob", 10.0, HALL, heard_by={"host": 0.1}),
            Said("Ann", 13.5, "okay", heard_by={"host": 0.1}, voice_unsure=True),
            Said("Bob", 15.5, TIME, heard_by={"host": 0.1}),
            Said("Ann", 20.0, "sure", heard_by={"host": 0.1}, voice_unsure=True),
            Said("Bob", 22.0, FOOD, heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=31)

        assert transcript == [
            (1, "yes"),
            (2, PLAN),
            (1, "mm right"),
            (2, HALL),
            (1, "okay"),
            (2, TIME),
            (1, "sure"),
            (2, FOOD),
        ]


class TestLouderTwin:
    ANN = "so the plan is that we meet at the hall at nine"

    def ann_beside_the_host(self, the_guest_hears_her: bool) -> list[Said]:
        """Bob, heard by both Phones, lets the Clock match place them; then Ann talks beside the Host's Phone. If
        `the_guest_hears_her`, the Guest's Phone hears her too, faintly and unsure of her voice, mishearing one word."""
        script = [
            Said("Bob", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 6.0, self.ANN, heard_by={"host": 0.1}),
        ]
        if the_guest_hears_her:
            heard = self.ANN.replace("hall", "hole")
            script.append(Said("Ann", 6.0, heard, heard_by={"guest": 0.03}, voice_unsure=True))
        return script

    def test_one_person_heard_loudly_by_one_phone_and_faintly_by_another_is_one_voice_that_doesnt_pool_the_faint_one(
        self,
    ) -> None:
        def played_and_kept(the_guest_hears_her: bool) -> tuple[PlayedTable, RememberedVoice]:
            script = self.ann_beside_the_host(the_guest_hears_her)
            voices = GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "our group")
            # The Host's Phone names Ann's voice once her line is shown.
            phones = {
                "host": SimulatedPhone(sound_at(script, "host"), names_voices=((16.0, 2, "Ann"),)),
                "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
            }
            played = play(script, phones, seconds=20, voices=voices)
            (ann,) = [voice for voice in voices.remembered() if voice.name == "Ann"]
            return played, ann

        played, kept = played_and_kept(the_guest_hears_her=True)

        # The Guest's Phone's faint stretch of her is credited to the voice the Host's Phone hears her louder in.
        for phone in ("host", "guest"):
            assert shown_by(played, phone) == [(1, "good morning everyone"), (2, self.ANN)]
        # Only one Live line at a time ever shows her: the faint stretch's own ends once it is credited.
        assert all(
            sum(line[0] == "live" and line[1:] != ("", "") for line in showing) <= 1 for showing in showings(played)
        )
        # Her voice still sounds as the Host's Phone heard her: the faint stretch isn't pooled into it.
        assert kept == played_and_kept(the_guest_hears_her=False)[1]

    def test_two_people_who_overlap_by_less_than_half_stay_two_voices(self) -> None:
        # Bob, by the Guest's Phone, says a few words in the middle of Ann's line beside the Host's Phone, quieter than
        # the Host's Phone hears her; neither Phone hears the other's person.
        script = [
            Said("Cy", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 6.0, self.ANN, heard_by={"host": 0.1}),
            Said("Bob", 9.0, "sounds good", heard_by={"guest": 0.03}),
        ]
        across = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host")), "guest": across}, seconds=20)

        assert shown_by(played, "host") == [(1, "good morning everyone"), (2, self.ANN), (3, "sounds good")]


class TestCorrectionPass:
    # The Guest's Phone's room colours every voice it hears.
    ROOMS = {"guest": 0.2}

    @staticmethod
    def ann_walks_to_the_far_end(bob_reaches_the_guest_at: float = 19.0) -> list[Said]:
        """Ann talks beside the Host's Phone, which the Guest's Phone hears faintly enough to place it; Bob answers
        beside the Host's Phone; then Ann walks to the far end, where only the Guest's Phone hears her, unsure of her
        voice: a voice of its own. Only once Bob's voice reaches the Guest's Phone too, at `bob_reaches_the_guest_at`,
        does each Phone's room have more than one voice in it to take out."""
        return [
            Said("Ann", 1.0, PLAN, heard_by={"host": 0.1}),
            Said("Ann", 1.0, PLAN, heard_by={"guest": 0.03}, voice_unsure=True),
            Said("Ann", 6.0, HALL, heard_by={"host": 0.1}),
            Said("Bob", 10.0, "and what about lunch then", heard_by={"host": 0.1}),
            Said("Ann", 14.0, TIME, heard_by={"guest": 0.1}, voice_unsure=True),
            Said("Bob", bob_reaches_the_guest_at, "we could have sandwiches", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Ann", bob_reaches_the_guest_at + 4.0, FOOD, heard_by={"guest": 0.1}, voice_unsure=True),
        ]

    def phones(self, script: Sequence[Said], **host: Any) -> dict[str, SimulatedPhone]:
        return {
            "host": SimulatedPhone(sound_at(script, "host"), **host),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

    def test_a_line_credited_to_the_wrong_voice_is_re_credited_on_every_phone_with_its_words_unchanged(self) -> None:
        script = self.ann_walks_to_the_far_end()

        played = play(script, self.phones(script), seconds=32, rooms=self.ROOMS)

        # Her first line from the far end was shown in a voice of its own; once each room can be taken out, her voices
        # sound alike, and every Phone shows it in hers.
        bob = "and what about lunch then"
        for phone in ("host", "guest"):
            assert shown_by(played, phone, at=21.0) == [(1, PLAN), (1, HALL), (2, bob), (3, TIME)]
            assert shown_by(played, phone) == [
                (1, PLAN),
                (1, HALL),
                (2, bob),
                (1, TIME),
                (2, "we could have sandwiches"),
                (1, FOOD),
            ]
        assert [(correction.line.voice, correction.line.words) for correction in played.corrected] == [
            (1, played.saved[3].words)
        ]

    def test_every_phone_is_told_which_saved_lines_a_correction_changed(self) -> None:
        script = self.ann_walks_to_the_far_end()

        played = play(script, self.phones(script), seconds=32, rooms=self.ROOMS)

        # Her first line from the far end, the fourth saved, is the one re-credited, and each Phone is told so as it
        # shows the change, and of no other line.
        for phone in ("host", "guest"):
            told = [
                (shown_by_line(shown.lines)[3], shown.corrected) for shown in played.shown[phone] if shown.corrected
            ]
            assert told == [((1, TIME), (3,))]

    def test_each_reader_in_korean_is_told_which_bubbles_a_correction_changed(self) -> None:
        script = self.ann_walks_to_the_far_end()
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=32, rooms=self.ROOMS)

        # Her moved line's Bubble, the third, is the one that changed, and the reader in Korean is told so as it shows
        # it in her voice; the reader in English is told of no Bubble.
        told = [
            (shown.bubbles[2].voice, shown.bubbles_corrected)
            for shown in played.shown["host"]
            if shown.bubbles_corrected
        ]
        assert told == [(1, (played.shown["host"][-1].bubbles[2].id,))]
        assert not any(shown.bubbles_corrected for shown in played.shown["guest"])

    def test_a_line_said_more_than_two_minutes_ago_is_not_re_credited(self) -> None:
        # Bob reaches the Guest's Phone only long after Ann's first line from the far end.
        script = self.ann_walks_to_the_far_end(bob_reaches_the_guest_at=140.0)

        played = play(script, self.phones(script), seconds=152, rooms=self.ROOMS)

        assert [voice for voice, _ in shown_by(played, "host")] == [1, 1, 2, 3, 2, 1]
        assert played.corrected == ()

    def test_two_voices_with_different_names_are_never_re_credited_to_each_other(self) -> None:
        script = self.ann_walks_to_the_far_end()
        # The Host's Phone names the two voices apart before the room can be taken out.
        names = ((21.0, 1, "Ann"), (21.0, 3, "Annie"))

        played = play(script, self.phones(script, names_voices=names), seconds=32, rooms=self.ROOMS)

        assert [voice for voice, _ in shown_by(played, "host")] == [1, 1, 2, 3, 2, 3]
        assert played.corrected == ()

    def test_a_phone_let_in_late_gets_the_lines_as_corrected(self) -> None:
        script = self.ann_walks_to_the_far_end()
        # A third Phone is let in after her line is re-credited, and never taps to record.
        late = SimulatedPhone(sound_at(script, "late"), arrives_at=23.0, taps_at_own_clock=60.0)

        played = play(script, {**self.phones(script), "late": late}, seconds=32, rooms=self.ROOMS)

        assert all((3, TIME) not in shown_by_line(shown.lines) for shown in played.shown["late"])
        assert (1, TIME) in shown_by(played, "late")

    def test_a_reader_in_korean_sees_moved_speech_in_a_bubble_of_its_own_translated_again(self) -> None:
        script = self.ann_walks_to_the_far_end()

        played, translator = play_translating(
            script, self.phones(script, reads_in="kor_Hang"), seconds=32, rooms=self.ROOMS
        )

        # No Bubble of hers holds the time her line was said in, so it shows in one of its own, in her voice.
        bob, sandwiches = "and what about lunch then", "we could have sandwiches"
        tagged = [f"[kor_Hang] {words.upper()}" for words in (f"{PLAN} {HALL}", bob, TIME, sandwiches, FOOD)]
        assert bubble_voices(played, "host")[-1] == list(zip([1, 2, 1, 2, 1], tagged, strict=True))
        # Her moved line is translated again, once, and nothing else is.
        asked = [asked.speech for asked in translator.asked]
        assert [asked.count(words) for words in (f"{PLAN} {HALL}", bob, TIME, sandwiches, FOOD)] == [1, 1, 2, 1, 1]
        # It is asked to keep the translation it showed, its last words still held back, unless clearly wrong.
        again = [asked for asked in translator.asked if asked.speech == TIME][-1]
        assert again.on_screen == "[kor_Hang] THEN WE TELL EVERYONE"

    def test_a_bubble_translated_again_keeps_its_translation_shown_until_the_new_one_arrives(self) -> None:
        script = self.ann_walks_to_the_far_end()

        played, _ = play_translating(
            script, self.phones(script, reads_in="kor_Hang"), seconds=32, translator_delay=1.0, rooms=self.ROOMS
        )

        # Her moved line's Bubble, the third, keeps the translation it showed while it is translated again.
        shown = [showing[2][0] for showing in bubble_showings(played, "host") if len(showing) > 2]
        shown = shown[next(number for number, translated in enumerate(shown) if translated) :]
        assert all(translated.startswith("[kor_Hang] THEN WE") for translated in shown)
        assert shown[-1] == f"[kor_Hang] {TIME.upper()}"

    def test_moved_speech_joins_the_bubble_of_its_person_it_was_said_inside_which_is_translated_again(self) -> None:
        # Ann's short words from the far end, between two of her lines beside the Host's Phone, are a voice of their
        # own at first, a Bubble of their own that leaves hers whole.
        script = [
            Said("Ann", 1.0, PLAN, heard_by={"host": 0.1}),
            Said("Ann", 1.0, PLAN, heard_by={"guest": 0.03}, voice_unsure=True),
            Said("Ann", 5.0, "mm right", heard_by={"guest": 0.1}, voice_unsure=True),
            Said("Ann", 7.0, HALL, heard_by={"host": 0.1}),
            Said("Bob", 12.0, "and what about lunch then", heard_by={"host": 0.1}),
            Said("Ann", 16.0, TIME, heard_by={"guest": 0.1}, voice_unsure=True),
            Said("Bob", 21.0, "we could have sandwiches", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Ann", 25.0, FOOD, heard_by={"guest": 0.1}, voice_unsure=True),
        ]

        played, translator = play_translating(
            script, self.phones(script, reads_in="kor_Hang"), seconds=34, rooms=self.ROOMS
        )

        bob, sandwiches = "and what about lunch then", "we could have sandwiches"
        before = [shown for shown in played.shown["host"] if shown.at <= 20.0][-1].bubbles
        assert (2, "[kor_Hang] MM RIGHT") in [(bubble.voice, bubble.translated) for bubble in before]
        # Once corrected, they show in her Bubble, in the order said, which is translated again; theirs shows no more.
        whole = f"{PLAN} mm right {HALL}"
        tagged = [f"[kor_Hang] {words.upper()}" for words in (whole, bob, TIME, sandwiches, FOOD)]
        assert bubble_voices(played, "host")[-1] == list(zip([1, 3, 1, 3, 1], tagged, strict=True))
        asked = [asked.speech for asked in translator.asked]
        assert [asked.count(words) for words in (whole, f"{PLAN} {HALL}", "mm right", bob)] == [1, 1, 1, 1]

    @staticmethod
    def bob_answers_ann_at_the_host(answer_by: str) -> list[Said]:
        """Ann talks beside the Host's Phone and Bob beside the Guest's, each a voice of their own; then Ann goes on,
        and `answer_by` answers her straight after, beside the Host's Phone, whose room colours every voice it hears
        so much that anyone there sounds like Ann's voice."""
        return [
            Said("Cy", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 5.0, PLAN, heard_by={"host": 0.1}),
            Said("Bob", 10.0, "and what about lunch then", heard_by={"guest": 0.1}),
            Said("Ann", 15.0, HALL, heard_by={"host": 0.1}),
            Said(answer_by, 17.5, "we could have sandwiches", heard_by={"host": 0.1}),
        ]

    def test_a_line_spoken_by_two_people_is_split_where_the_diarizer_heard_the_speaker_change(self) -> None:
        script = self.bob_answers_ann_at_the_host(answer_by="Bob")

        played = play(script, self.phones(script), seconds=30, rooms={"host": 0.9})

        # Heard as one line in Ann's voice, it is shown as two, each piece in its own speaker's voice, its words as
        # they were said.
        for phone in ("host", "guest"):
            assert shown_by(played, phone)[-3:] == [
                (3, "and what about lunch then"),
                (1, HALL),
                (3, "we could have sandwiches"),
            ]
        assert [" ".join(word.text for word in line.words) for line in played.saved[-2:]] == [
            HALL,
            "we could have sandwiches",
        ]

    def test_a_reader_in_korean_sees_each_piece_of_a_split_line_in_its_own_speakers_bubble(self) -> None:
        script = self.bob_answers_ann_at_the_host(answer_by="Bob")

        played = play(script, self.phones(script, reads_in="kor_Hang"), seconds=30, rooms={"host": 0.9})

        # Ann's piece stays in her Bubble; Bob's, said after her last line, shows in a Bubble of its own, in his voice.
        assert bubble_voices(played, "host")[-1][-3:] == [
            (3, "[kor_Hang] AND WHAT ABOUT LUNCH THEN"),
            (1, f"[kor_Hang] {HALL.upper()}"),
            (3, "[kor_Hang] WE COULD HAVE SANDWICHES"),
        ]

    def test_a_line_with_no_speaker_change_inside_it_is_never_split(self) -> None:
        script = self.bob_answers_ann_at_the_host(answer_by="Ann")

        played = play(script, self.phones(script), seconds=30, rooms={"host": 0.9})

        for phone in ("host", "guest"):
            assert shown_by(played, phone)[-1] == (1, f"{HALL} we could have sandwiches")


PLAN, HALL, TIME, FOOD = (
    "so the plan for today is simple",
    "first we book the hall",
    "then we tell everyone the time",
    "and then we bring the food",
)


def ann_unsure_then_sure(heard_by: Mapping[str, float]) -> list[Said]:
    """Ann's script, heard by the Phones in `heard_by`, at the loudness given: two short lines the voiceprint is unsure
    of, so they start a voice of their own, and then four full lines, one after another."""
    unsure = [
        Said("Ann", at, words, heard_by=heard_by, voice_unsure=True) for at, words in [(1.0, "yes"), (3.5, "mm right")]
    ]
    sure = [
        Said("Ann", at, words, heard_by=heard_by)
        for at, words in [(8.0, PLAN), (13.0, HALL), (17.5, TIME), (22.5, FOOD)]
    ]
    return [*unsure, *sure]


class TestEachPersonOnce:
    def test_a_persons_words_are_taken_from_the_phone_where_they_rise_furthest_above_its_noise_not_the_loudest(
        self,
    ) -> None:
        # The Host's Phone hears Ann louder but in a hiss nearly as loud, and mishears her; the Guest's Phone hears her
        # more faintly, far above its own quiet hiss.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.05}),
            Said(
                "Ann",
                8.0,
                "shall we start",
                heard_by={"host": 0.1, "guest": 0.05},
                misheard_by={"host": "shall we stark"},
            ),
        ]
        noisy_and_near = SimulatedPhone(sound_at(script, "host", background=0.05))
        quiet_and_far = SimulatedPhone(
            sound_at(script, "guest", background=0.002), clock_offset=0.1, stamps_late_by=0.1
        )

        played = play(script, {"host": noisy_and_near, "guest": quiet_and_far}, seconds=13)

        assert shown_by(played, "host") == [(1, "good morning everyone"), (1, "shall we start")]
        # Her second line's words say they were taken from the Guest's Phone, which heard them right.
        assert [word.phone for word in played.saved[1].words] == ["guest"] * 3

    def test_several_phones_hearing_one_person_keep_each_word_once_with_no_overheard_copies(self) -> None:
        # Ann talks on and on beside the Host's Phone, and every Phone hears her, more faintly the further away; Bob
        # answers beside the third Phone, which every Phone hears too. Each word is kept once, in one voice.
        ann = "so the plan is that we meet at the hall at nine and then we walk down to the river together"
        bob = "that sounds like a lovely plan to me"
        script = [
            Said("Ann", 1.0, ann, heard_by={"host": 0.1, "guest": 0.05, "another guest": 0.03}),
            Said("Bob", 13.0, bob, heard_by={"host": 0.03, "guest": 0.05, "another guest": 0.1}),
        ]
        guests = {
            name: SimulatedPhone(sound_at(script, name), clock_offset=offset, stamps_late_by=0.1)
            for name, offset in (("guest", 0.1), ("another guest", -0.2))
        }

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host")), **guests}, seconds=22)

        assert shown_by(played, "host") == [(1, ann), (2, bob)]

    def test_one_person_heard_on_two_phones_as_two_voices_not_yet_joined_has_each_word_kept_once(self) -> None:
        # Bob, heard by both Phones, lets the Clock match place them. Then Ann talks beside the Host's Phone; the Guest's
        # Phone hears her faintly, and its voiceprints of her sound like someone else's, so she is two voices there.
        ann = "so the plan is that we meet at the hall at nine"
        script = [
            Said("Bob", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 6.0, ann, heard_by={"host": 0.1}),
            Said("Ann as the Guest's Phone hears her", 6.0, ann, heard_by={"guest": 0.03}),
        ]
        across = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host")), "guest": across}, seconds=15)

        assert shown_by(played, "host") == [(1, "good morning everyone"), (2, ann)]
        # Her words are kept from the Host's Phone, and only one Live line at a time ever shows them.
        assert {word.phone for word in played.saved[1].words} == {"host"}
        assert all(
            sum(line[0] == "live" and line[1:] != ("", "") for line in showing) <= 1 for showing in showings(played)
        )

    def test_a_word_two_phones_heard_at_once_stays_with_the_voice_heard_most(self) -> None:
        # Bob, heard by both Phones, lets the Clock match place them. Ann talks a while beside the Host's Phone alone,
        # then turns to the Guest's, which hears her louder than the Host's does, but as a voice that isn't hers yet.
        script = [
            Said("Bob", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 5.0, "the hall is booked", heard_by={"host": 0.1}),
            Said("Ann", 9.0, "the keys are with me", heard_by={"host": 0.1}),
            Said("Ann", 13.0, "and lunch is at noon", heard_by={"host": 0.1}),
            Said("Ann", 17.0, "so bring your notes", heard_by={"host": 0.1}),
            Said("Ann as the Guest's Phone hears her", 17.0, "so bring your notes", heard_by={"guest": 0.3}),
        ]
        across = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host")), "guest": across}, seconds=25)

        # Her last words stay under her own voice, the one heard over more of her turns, not the new one.
        assert shown_by(played, "host")[-1] == (2, "so bring your notes")

    def test_a_person_heard_slightly_better_by_a_second_phone_stays_on_their_current_phone(self) -> None:
        # Ann starts beside the Host's Phone, then turns a little towards the Guest's, which now hears her a touch
        # louder than the Host's does, in the same quiet hiss.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.03}),
            Said("Ann", 6.0, "shall we start with the hall", heard_by={"host": 0.1, "guest": 0.11}),
        ]
        by_ann = SimulatedPhone(sound_at(script, "host", background=0.002))
        across = SimulatedPhone(sound_at(script, "guest", background=0.002), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": by_ann, "guest": across}, seconds=13)

        assert shown_by(played, "host") == [(1, "good morning everyone"), (1, "shall we start with the hall")]
        # Her first two words come from the Phone for anyone starting to talk, before her turn is heard; from then on
        # they come from the Host's Phone, her current one.
        assert [word.phone for word in played.saved[1].words[2:]] == ["host"] * 4

    def test_a_person_heard_clearly_better_by_a_second_phone_moves_to_it_and_stays_one_saved_line(self) -> None:
        # Ann starts beside the Host's Phone and, barely pausing, turns to the Guest's, which now hears her far louder
        # than the Host's does, in the same quiet hiss.
        first = "so the plan is that we meet at the hall at nine"
        then = "and then we walk down to the river together"
        script = [
            Said("Ann", 1.0, first, heard_by={"host": 0.1, "guest": 0.03}),
            Said("Ann", 7.0 + 0.4, then, heard_by={"host": 0.03, "guest": 0.1}),
        ]
        by_ann = SimulatedPhone(sound_at(script, "host", background=0.002))
        turned_to = SimulatedPhone(sound_at(script, "guest", background=0.002), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": by_ann, "guest": turned_to}, seconds=17)

        assert shown_by(played, "host") == [(1, f"{first} {then}")]
        # Her words come first from the Host's Phone and last from the Guest's.
        assert [played.saved[0].words[0].phone, played.saved[0].words[-1].phone] == ["host", "guest"]


class TestCloseCalls:
    @staticmethod
    def three_phones(script: Sequence[Said]) -> dict[str, SimulatedPhone]:
        """The Host's Phone, the Guest's and one across the table, each hearing `script` in the same quiet hiss."""
        return {
            "host": SimulatedPhone(sound_at(script, "host", background=0.002)),
            "guest": SimulatedPhone(sound_at(script, "guest", background=0.002), clock_offset=0.1, stamps_late_by=0.1),
            "across": SimulatedPhone(
                sound_at(script, "across", background=0.002), clock_offset=-0.2, stamps_late_by=0.1
            ),
        }

    def test_a_person_heard_about_equally_by_two_phones_has_both_transcribed_and_the_more_confident_words_shown_once(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        # Ann sits between the Host's Phone and the Guest's, which hear her about equally; the Host's Phone, a touch
        # louder, mishears her and is less sure of it. The Phone across the table hears her faintly.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.11, "guest": 0.1, "across": 0.01}),
            Said(
                "Ann",
                6.0,
                "shall we start with the hall",
                heard_by={"host": 0.11, "guest": 0.1, "across": 0.01},
                misheard_by={"host": "shall we stark with the hale"},
            ),
        ]

        with caplog.at_level(logging.INFO, logger="voicewell.hearing"):
            played = play(script, self.three_phones(script), seconds=13)

        assert shown_by(played, "host") == [(1, "good morning everyone"), (1, "shall we start with the hall")]
        # At a beat, both Phones that hear her about equally are transcribed, beside the one for anyone starting to
        # talk.
        assert any(trip["transcribed"] == trip["windows"] == 3 for trip in shared_trips(caplog))

    def test_a_person_heard_clearly_better_by_one_phone_has_only_that_phone_transcribed_for_them(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        # Ann sits by the Host's Phone, which hears her far better than the other two do.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.03, "across": 0.01}),
            Said(
                "Ann",
                6.0,
                "shall we start with the hall",
                heard_by={"host": 0.1, "guest": 0.03, "across": 0.01},
                misheard_by={"guest": "shall we stark with the hale"},
            ),
        ]

        with caplog.at_level(logging.INFO, logger="voicewell.hearing"):
            played = play(script, self.three_phones(script), seconds=13)

        assert shown_by(played, "host") == [(1, "good morning everyone"), (1, "shall we start with the hall")]
        # At each beat only her Phone and the one for anyone starting to talk are transcribed.
        trips = [trip for trip in shared_trips(caplog) if trip["windows"] == 3]
        assert trips
        assert all(trip["transcribed"] < 3 for trip in trips)


class TestTalkingAtOnce:
    def test_someone_talking_over_the_first_speaker_gets_a_saved_line_of_their_own_from_the_phone_that_hears_them_best(
        self,
    ) -> None:
        # Ann sits by the Host's Phone and Bob by the Guest's, and each Phone hears the other person faintly. Bob cuts
        # in while Ann is still talking. Each Phone's speech model writes the voice it hears loudest.
        ann = "so I think we should book the hall for friday"
        bob = "no wait the hall is taken"
        script = [
            Said("Ann", 1.0, ann, heard_by={"host": 0.1, "guest": 0.03}),
            Said("Bob", 4.0, bob, heard_by={"host": 0.03, "guest": 0.1}),
        ]
        by_ann = SimulatedPhone(sound_at(script, "host"))
        by_bob = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": by_ann, "guest": by_bob}, seconds=11)

        assert shown_by(played, "host") == [(1, ann), (2, bob)]

    def test_a_short_reply_inside_another_persons_turn_is_a_saved_line_of_its_own_credited_to_another_voice(
        self,
    ) -> None:
        # Bob's "yeah" drowns out Ann's "five" on the one Phone at the table.
        script = [
            Said("Ann", 1.0, "one two three four five six seven eight", heard_by={"host": 0.1}),
            Said("Bob", 3.0, "yeah", heard_by={"host": 0.2}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=9)

        assert transcript == [(1, "one two three four"), (2, "yeah"), (1, "six seven eight")]

    def test_two_people_talking_at_once_on_one_phone_are_credited_to_different_voices(self) -> None:
        # Ann sits by the Guest's Phone, which hears only her. Bob sits by the Host's Phone, which hears him talk all
        # through Ann's line, and her faintly beneath him.
        ann = "I would rather we met on monday morning"
        bob = "right I agree with that"
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.03, "guest": 0.1}),
            Said("Ann", 6.0, ann, heard_by={"host": 0.03, "guest": 0.1}),
            Said("Bob", 7.0, bob, heard_by={"host": 0.1}),
        ]
        by_bob = SimulatedPhone(sound_at(script, "host"))
        by_ann = SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1)

        played = play(script, {"host": by_bob, "guest": by_ann}, seconds=15)

        assert shown_by(played, "host") == [(1, "good morning everyone"), (1, ann), (2, bob)]


class TestSeparatingTwoAtOnce:
    # Ann and Bob sit at the one Phone, Ann nearer. Bob talks all through Ann's second line, so without separation
    # the speech model writes only Ann's louder voice there.
    ANN = "I would rather we met on monday morning"
    BOB = "right I agree with that"
    SCRIPT = (
        Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
        Said("Ann", 6.0, ANN, heard_by={"host": 0.1}),
        Said("Bob", 7.0, BOB, heard_by={"host": 0.05}),
    )

    def test_two_people_talking_at_once_on_one_phone_each_get_their_words_when_separating(self) -> None:
        transcript = the_hosts_phone_alone(
            self.SCRIPT, SimulatedPhone(sound_at(self.SCRIPT, "host")), seconds=15, separating=True
        )

        assert transcript == [(1, "good morning everyone"), (1, self.ANN), (2, self.BOB)]

    def test_one_person_talking_alone_is_heard_the_same_with_separating_on(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Bob", 3.5, "morning ann how was the weekend", heard_by={"host": 0.05}),
            Said("Ann", 7.0, "lovely thank you we went walking", heard_by={"host": 0.1}),
        ]

        def heard(separating: bool) -> list[tuple[int, str]]:
            phone = SimulatedPhone(sound_at(script, "host"))
            return the_hosts_phone_alone(script, phone, seconds=13, separating=separating)

        assert heard(separating=True) == heard(separating=False)

    def test_two_at_once_the_diarizer_misses_is_not_separated(self) -> None:
        script = [*self.SCRIPT[:2], replace(self.SCRIPT[2], missed_at_once=True)]

        transcript = the_hosts_phone_alone(
            script, SimulatedPhone(sound_at(script, "host")), seconds=15, separating=True
        )

        assert (2, self.BOB) not in transcript


class TestAListenerFailure:
    def test_a_listener_failure_ends_the_session_for_every_phone(self) -> None:
        # The Listener fails at the beat at 10 s. The Host's and the Guest's Phones are recording by then; another
        # Guest's Phone has its connections open but hasn't yet tapped to record.
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
            "another guest": SimulatedPhone(sound_at(script, "another guest"), taps_at_own_clock=30.0),
        }

        played = play(script, phones, seconds=16, fails_at_beat=5)

        assert played.closed == {
            "host": ("DROPPED", "DROPPED"),
            "guest": ("DROPPED", "DROPPED"),
            "another guest": ("DROPPED", "DROPPED"),
        }


def warnings_naming(caplog: pytest.LogCaptureFixture, phone: str) -> list[str]:
    """Each App log entry of a warning or worse that names the Phone named `phone`, in the order written."""
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno >= logging.WARNING and phone in record.getMessage()
    ]


class TestOnePhoneCantBreakASession:
    @pytest.mark.parametrize("rate", [0, -48_000, 10_000_000, 44_100.5])
    def test_a_phone_that_states_an_impossible_rate_has_its_audio_refused_and_every_other_phone_is_heard(
        self, rate: float, caplog: pytest.LogCaptureFixture
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1, "bad": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1, "bad": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1),
            "bad": SimulatedPhone(sound_at(script, "bad"), states_rate=rate),
        }

        played = play(script, phones, seconds=11)

        assert played.closed == {"host": (), "guest": (), "bad": (Close.NOT_LET_IN,)}
        expected = [(1, "good morning everyone"), (1, "shall we start")]
        assert shown_by(played, "host") == shown_by(played, "guest") == expected
        (refused,) = warnings_naming(caplog, "bad")
        assert f"{rate:,}" in refused

    def test_a_phone_whose_recording_fails_after_its_tap_leaves_hearing_and_every_other_phone_is_heard(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1, "bad": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1, "bad": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1),
            "bad": SimulatedPhone(sound_at(script, "bad"), sends_malformed_at=4.0),
        }

        played = play(script, phones, seconds=11)

        assert played.closed["host"] == played.closed["guest"] == ()
        expected = [(1, "good morning everyone"), (1, "shall we start")]
        assert shown_by(played, "host") == shown_by(played, "guest") == expected
        assert len(warnings_naming(caplog, "bad")) == 1

    def test_a_phone_whose_audio_jumps_far_past_the_away_limit_has_its_recording_ended_and_every_other_phone_is_heard(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1, "bad": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1, "bad": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1),
            # About 4.1 billion samples on, which as silence would be about 16 GB.
            "bad": SimulatedPhone(sound_at(script, "bad"), jumps_ahead=(4.0, 24 * 60 * 60.0)),
        }

        played = play(script, phones, seconds=11)

        assert played.closed["host"] == played.closed["guest"] == ()
        assert played.closed["bad"] != ()
        expected = [(1, "good morning everyone"), (1, "shall we start")]
        assert shown_by(played, "host") == shown_by(played, "guest") == expected
        (ended,) = warnings_naming(caplog, "bad")
        assert "Away limit" in ended

    def test_a_phone_whose_audio_jumps_a_minute_or_two_goes_on_recording_its_jump_heard_as_missing_audio(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1, "jumpy": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1, "jumpy": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1),
            "jumpy": SimulatedPhone(sound_at(script, "jumpy"), jumps_ahead=(4.0, 90.0)),
        }

        played = play(script, phones, seconds=11)

        assert played.closed == {"host": (), "guest": (), "jumpy": ()}
        expected = [(1, "good morning everyone"), (1, "shall we start")]
        assert shown_by(played, "host") == shown_by(played, "guest") == expected
        assert warnings_naming(caplog, "jumpy") == []

    def test_a_phone_whose_recording_ended_for_jumping_past_the_away_limit_can_record_again(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "bad": 0.1}),
            Said("Ann", 8.0, "welcome back", heard_by={"host": 0.1, "bad again": 0.1}),
            Said("Bob", 14.0, "sorry I dropped out", heard_by={"bad again": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "bad": SimulatedPhone(sound_at(script, "bad"), jumps_ahead=(3.0, 24 * 60 * 60.0)),
            # Its person, told the connection was lost, starts again and taps to record.
            "bad again": SimulatedPhone(sound_at(script, "bad again"), arrives_at=5.0, taps_at_own_clock=5.0),
        }

        played = play(script, phones, seconds=20)

        assert played.closed["bad again"] == ()
        assert shown_by(played, "host") == [
            (1, "good morning everyone"),
            (1, "welcome back"),
            (2, "sorry I dropped out"),
        ]


class TestNamingVoices:
    def test_a_voice_one_phone_names_shows_its_voice_name_on_every_phone(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        # The Guest's Phone names Ann's voice once her line is shown.
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(
                sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1, names_voices=((8.0, 1, "Ann"),)
            ),
        }

        played = play(script, phones, seconds=12)

        assert {name: played.shown[name][-1].names for name in phones} == {"host": {1: "Ann"}, "guest": {1: "Ann"}}

    def test_a_phone_let_in_late_is_told_every_voice_name_so_far(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1})]
        # The Guest's Phone is let in at 10 s, after the Host's Phone named Ann's voice, and never taps to record.
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), names_voices=((6.0, 1, "Ann"),)),
            "guest": SimulatedPhone(sound_at(script, "guest"), arrives_at=10.0, taps_at_own_clock=30.0),
        }

        played = play(script, phones, seconds=12)

        assert played.shown["guest"][-1].names == {1: "Ann"}

    def test_a_named_voice_is_kept_for_the_group_at_once_so_a_session_that_fails_loses_nothing(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1})]
        # The Host's Phone names Ann's voice at 6 s, and the Listener fails at the beat at 10 s.
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((6.0, 1, "Ann"),))
        shelf = FakeHomeShelf(SteppedClock())

        play(
            script,
            {"host": phone},
            seconds=16,
            fails_at_beat=5,
            voices=GroupVoices.on_the_home_shelf(shelf, "our group"),
        )

        assert [voice.name for voice in GroupVoices.on_the_home_shelf(shelf, "our group").remembered()] == ["Ann"]

    def test_a_named_voice_is_kept_again_as_its_person_goes_on_talking(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Ann", 6.0, "first we book the hall", heard_by={"host": 0.1}),
            Said("Ann", 12.0, "then we tell everyone the time", heard_by={"host": 0.1}),
        ]
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((5.0, 1, "Ann"),))

        def kept_if_the_listener_fails_at(beat: int) -> list[RememberedVoice]:
            voices = GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "our group")
            play(script, {"host": phone}, seconds=20, fails_at_beat=beat, voices=voices)
            return list(voices.remembered())

        # Failing at 6 s, before her second line, or at 18 s, after her third: what was kept differs.
        early, late = kept_if_the_listener_fails_at(3), kept_if_the_listener_fails_at(9)
        assert [voice.name for voice in early] == [voice.name for voice in late] == ["Ann"]
        assert early[0].voiceprint != late[0].voiceprint

    def test_a_name_given_to_two_voices_in_capitals_or_with_spaces_at_its_ends_joins_them(self) -> None:
        # Ann's two short lines, which the voiceprint is unsure of, are a voice of their own beside her full line's.
        script = ann_unsure_then_sure(heard_by={"host": 0.1})[:3]
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((16.0, 1, "Anna"), (17.0, 2, "anna ")))
        shelf = FakeHomeShelf(SteppedClock())

        played = play(script, {"host": phone}, seconds=20, voices=GroupVoices.on_the_home_shelf(shelf, "our group"))

        assert shown_by(played, "host", at=15.0) == [(1, "yes"), (1, "mm right"), (2, PLAN)]
        # Her full line's voice, pooled from fewer turns, is joined into the other, and shows the name as last given.
        assert shown_by(played, "host") == [(1, "yes"), (1, "mm right"), (1, PLAN)]
        assert played.shown["host"][-1].names == {1: "anna"}
        assert [voice.name for voice in GroupVoices.on_the_home_shelf(shelf, "our group").remembered()] == ["anna"]

    def test_two_voices_with_different_names_are_never_joined_however_alike_they_sound(self) -> None:
        # Unnamed, Ann's two voices are joined at 20.2 s, once her pooled speech clearly sounds alike.
        script = ann_unsure_then_sure(heard_by={"host": 0.1})
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((16.0, 1, "Anna"), (17.0, 2, "Annie")))

        played = play(script, {"host": phone}, seconds=31)

        assert shown_by(played, "host") == [(1, "yes"), (1, "mm right"), (2, PLAN), (2, HALL), (2, TIME), (2, FOOD)]


def a_group_that_named(*names: str) -> GroupVoices:
    """A Group whose last session, where Ann talked and then Bob, named their voices, in that order, each of `names`,
    and left the rest unnamed."""
    script = [
        Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
        Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
        Said("Ann", 7.0, "first we book the hall", heard_by={"host": 0.1}),
    ]
    voices = GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "our group")
    asks = tuple((12.0, voice, name) for voice, name in enumerate(names, start=1))
    play(script, {"host": SimulatedPhone(sound_at(script, "host"), names_voices=asks)}, seconds=16, voices=voices)
    return voices


class TestRecognisingVoices:
    def test_a_voice_named_in_one_session_is_recognised_by_sound_in_the_next_and_its_lines_shown_take_its_name(
        self,
    ) -> None:
        script = ann_unsure_then_sure(heard_by={"host": 0.1})

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, 31, voices=a_group_that_named("Ann"))

        # Her short first lines, which sound unlike her, are shown in an unnamed voice of their own, until it is joined
        # into the voice of her full lines, which sounds like her.
        assert shown_by(played, "host", at=15.0) == [(1, "yes"), (1, "mm right"), (2, PLAN)]
        assert [shown.names for shown in played.shown["host"] if shown.at <= 15.0][-1] == {2: "Ann"}
        assert shown_by(played, "host") == [(2, "yes"), (2, "mm right"), (2, PLAN), (2, HALL), (2, TIME), (2, FOOD)]
        assert played.shown["host"][-1].names == {2: "Ann"}

    def test_a_voice_the_group_has_never_heard_is_left_unnamed(self) -> None:
        # Cy, whom the Group has never heard, talks first.
        script = [
            Said("Cy", 1.0, "hello all", heard_by={"host": 0.1}),
            Said("Ann", 4.0, TIME, heard_by={"host": 0.1}),
            Said("Ann", 9.0, FOOD, heard_by={"host": 0.1}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, 16, voices=a_group_that_named("Ann"))

        assert shown_by(played, "host") == [(1, "hello all"), (2, TIME), (2, FOOD)]
        assert played.shown["host"][-1].names == {2: "Ann"}

    def test_each_remembered_voice_names_one_voice_at_a_time(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "first we book the hall", heard_by={"host": 0.1}),
        ]
        # The Group remembers only Sam, who sounds half like Ann and half like Bob, as kept from a session naming both.
        shelf = FakeHomeShelf(SteppedClock())
        named = SimulatedPhone(sound_at(script, "host"), names_voices=((12.0, 1, "Ann"), (12.0, 2, "Bob")))
        play(script, {"host": named}, seconds=16, voices=GroupVoices.on_the_home_shelf(shelf, "our group"))
        ann, bob = GroupVoices.on_the_home_shelf(shelf, "our group").remembered()
        sam = tuple(a + b for a, b in zip(ann.voiceprint.values, bob.voiceprint.values, strict=True))
        GroupVoices.on_the_home_shelf(shelf, "our group").keep(
            [RememberedVoice("Sam", replace(ann.voiceprint, values=sam))]
        )

        played = play(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"))},
            16,
            voices=GroupVoices.on_the_home_shelf(shelf, "our group"),
        )

        assert list(played.shown["host"][-1].names.values()) == ["Sam"]

    def test_a_name_the_group_already_remembers_makes_no_second_remembered_voice(self) -> None:
        script = [Said("Ann", 1.0, TIME, heard_by={"host": 0.1}), Said("Ann", 6.0, FOOD, heard_by={"host": 0.1})]
        voices = a_group_that_named("Ann")
        # Her voice, recognised, is named again, in other capitals.
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((12.0, 1, "ANN"),))

        played = play(script, {"host": phone}, seconds=16, voices=voices)

        assert played.shown["host"][-1].names == {1: "ANN"}
        assert [voice.name for voice in voices.remembered()] == ["ANN"]

    def test_a_recognised_voice_given_another_name_takes_that_name(self) -> None:
        script = [Said("Ann", 1.0, TIME, heard_by={"host": 0.1}), Said("Ann", 6.0, FOOD, heard_by={"host": 0.1})]
        voices = a_group_that_named("Ann")
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((12.0, 1, "Annie"),))

        played = play(script, {"host": phone}, seconds=16, voices=voices)

        assert [shown.names for shown in played.shown["host"] if shown.at < 12.0][-1] == {1: "Ann"}
        assert played.shown["host"][-1].names == {1: "Annie"}
        assert [voice.name for voice in voices.remembered()] == ["Ann", "Annie"]


# Ann talks twice in a session after the Group's first, where her voice was named "Ann".
ANN_AGAIN = [Said("Ann", 1.0, TIME, heard_by={"host": 0.1}), Said("Ann", 6.0, FOOD, heard_by={"host": 0.1})]


def kept_by_naming_ann_again(voices: GroupVoices) -> RememberedVoice:
    """The Remembered voice "Ann" as kept by the Group whose voices are `voices` from a session of ANN_AGAIN where a
    person names her voice "Ann" as she starts her second line."""
    phone = SimulatedPhone(sound_at(ANN_AGAIN, "host"), names_voices=((6.0, 1, "Ann"),))
    play(ANN_AGAIN, {"host": phone}, seconds=16, voices=voices)
    (ann,) = [voice for voice in voices.remembered() if voice.name == "Ann"]
    return ann


def half_and_half(one: RememberedVoice, other: RememberedVoice) -> tuple[float, ...]:
    """Half of each of two Remembered voices' Voiceprints, each scaled to a length of 1, as the spec defines a refresh."""
    lengths = [math.sqrt(sum(value * value for value in voice.voiceprint.values)) for voice in (one, other)]
    return tuple(
        a / lengths[0] / 2 + b / lengths[1] / 2
        for a, b in zip(one.voiceprint.values, other.voiceprint.values, strict=True)
    )


class TestGrowingRememberedVoices:
    @staticmethod
    def a_group_remembering_ann_as_mostly_bob() -> GroupVoices:
        """A Group whose Remembered voice "Ann" sounds more like Bob than like her: like enough her for her voice to be
        recognised, too little like her to be refreshed by it."""
        ann, bob = a_group_that_named("Ann", "Bob").remembered()
        mixed = tuple(a + 1.5 * b for a, b in zip(ann.voiceprint.values, bob.voiceprint.values, strict=True))
        voices = GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "our group")
        voices.keep([RememberedVoice("Ann", replace(ann.voiceprint, values=mixed))])
        return voices

    def test_a_voice_recognised_as_a_remembered_voice_it_only_somewhat_sounds_like_leaves_it_as_it_was(self) -> None:
        voices = self.a_group_remembering_ann_as_mostly_bob()
        (before,) = voices.remembered()

        played = play(ANN_AGAIN, {"host": SimulatedPhone(sound_at(ANN_AGAIN, "host"))}, 16, voices=voices)

        assert played.shown["host"][-1].names == {1: "Ann"}
        assert voices.remembered() == (before,)

    def test_a_voice_recognised_as_a_remembered_voice_it_clearly_sounds_like_refreshes_it_half_from_this_session(
        self,
    ) -> None:
        voices = a_group_that_named("Ann")
        (before,) = voices.remembered()
        # Ann's speech of this session alone, pooled: as kept by a Group that had never heard her.
        this_session = kept_by_naming_ann_again(
            GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a new group")
        )

        # Kept again at each beat her pooled speech grows, each time half from the Remembered voice as it was at the
        # session's start, not from the one kept a beat before.
        play(ANN_AGAIN, {"host": SimulatedPhone(sound_at(ANN_AGAIN, "host"))}, 16, voices=voices)

        ((name, values),) = [(voice.name, voice.voiceprint.values) for voice in voices.remembered()]
        assert name == "Ann"
        assert values == pytest.approx(half_and_half(before, this_session))

    def test_a_voice_a_person_names_refreshes_its_remembered_voice_however_little_it_sounds_like_it(self) -> None:
        voices = self.a_group_remembering_ann_as_mostly_bob()
        (before,) = voices.remembered()

        after = kept_by_naming_ann_again(voices)

        assert after.voiceprint.values == pytest.approx(
            half_and_half(
                before,
                kept_by_naming_ann_again(GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a new group")),
            )
        )

    def test_a_recognised_voice_given_another_name_leaves_the_remembered_voice_it_was_recognised_as_as_it_was(
        self,
    ) -> None:
        voices = a_group_that_named("Ann")
        (before,) = voices.remembered()
        # Her voice, recognised as Ann and clearly like her, is named Annie after both her lines.
        phone = SimulatedPhone(sound_at(ANN_AGAIN, "host"), names_voices=((12.0, 1, "Annie"),))

        play(ANN_AGAIN, {"host": phone}, seconds=16, voices=voices)

        assert [voice.name for voice in voices.remembered()] == ["Ann", "Annie"]
        assert voices.remembered()[0] == before
