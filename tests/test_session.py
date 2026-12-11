"""A session, from the outside, entered two ways. Joining and the Front desk asks enter by its startup, put together
with the Listener's fake and the stepped clock: the asks are made as the Front desk makes them, and Stand-in Phones join
as Phones join. Everything heard enters by playing a table of Simulated Phones."""

import asyncio
import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace

import httpx2
import pytest
from starlette.applications import Starlette

from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.phone_link import (
    Bubble,
    BubbleEnded,
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Close,
    GuestsPhone,
    HostsPhone,
    LiveLine,
    LiveLineEnded,
    VoiceChanged,
    bubbles_shown,
    lines_shown,
)
from voicewell.played_table import (
    TODAYS_BUBBLE_DIALS,
    BubbleDials,
    ClosedAs,
    ClosedBySession,
    LineSaved,
    Moment,
    PlayedTable,
    SimulatedPhone,
    StandInPhones,
    play_table,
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
    fails_at_beat: int | None = None,
    voices: GroupVoices | None = None,
    rooms: Mapping[str, float] | None = None,
) -> PlayedTable:
    """A session held to English, with Stand-in Phones playing each of `phones` at the table, by name, the
    first being the Host's Phone and the rest Guests' Phones, from the session's start until `seconds` after it, the
    Listener's fake hearing as `script` says, failing at the beat `fails_at_beat` if given; of the Group whose voices
    are `voices`, or of a Group that remembers nobody; the translator's fake answering each translation at once; its
    Listener colouring each Phone's voiceprints with its room's share in `rooms`, by its name."""
    played, _ = play_translating(script, phones, seconds, fails_at_beat=fails_at_beat, voices=voices, rooms=rooms)
    return played


def play_translating(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    translator_delay: float = 0.0,
    translator_fails: bool = False,
    bubble_dials: BubbleDials = TODAYS_BUBBLE_DIALS,
    fails_at_beat: int | None = None,
    voices: GroupVoices | None = None,
    rooms: Mapping[str, float] | None = None,
) -> tuple[PlayedTable, FakeTranslator]:
    """A session played as `play` plays it, its Bubbles made by `bubble_dials`, today's unless given, with the
    translator's fake answering each translation `translator_delay` seconds after it is asked for, failing each if
    `translator_fails`; and that fake, as the session left it."""
    listener = FakeListener(script, BUILDS, fails_at_beat=fails_at_beat, rooms=rooms)
    group = voices if voices is not None else GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group")
    made: list[FakeTranslator] = []

    def translator(clock: SteppedClock) -> FakeTranslator:
        made.append(FakeTranslator(clock, translator_delay))
        made[0].fails = translator_fails
        return made[0]

    played = asyncio.run(
        play_table(
            listener,
            phones,
            seconds,
            group,
            translator,
            lambda _: {},
            ENGLISH,
            bubble_dials=bubble_dials,
        )
    )
    return played, made[0]


def shown_by(played: PlayedTable, phone: str, at: float | None = None) -> list[tuple[int, str]]:
    """Each line the Phone named `phone` showed at `at` seconds on the session's clock, by default at the end, or
    when it left, its Temporary voice and words, in the order shown."""
    showing = [shown for shown in played.shown[phone] if at is None or shown.at <= at][-1]
    return [(line.voice, line.words) for line in showing.lines if isinstance(line, LineSaved)]


def the_hosts_phone_alone(
    script: Sequence[Said],
    phone: SimulatedPhone,
    seconds: float,
) -> list[tuple[int, str]]:
    """Each line shown at the end of a session played as `play` plays it, with `phone`, named "host", alone at the
    table, as the Host's Phone: its Temporary voice and words, in the order shown."""
    played = play(script, {"host": phone}, seconds)
    return shown_by(played, "host")


async def closed_with(phones: StandInPhones, arrival: Arrival) -> ClosedAs:
    """How the session closes the text connection of a Phone arriving with `arrival`, before telling it anything."""
    try:
        phone = await phones.arrive(arrival)
    except ClosedBySession as closed:
        return closed.close
    raise AssertionError(f"the Phone was told {phone.told} rather than closed")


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
            async with StandInPhones(session, clock, clock.now()) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                assert isinstance(hosts_phone.told, HostsPhone)
                assert hosts_phone.told == HostsPhone(hosts_phone.told.invite, hosts_phone.told.audio_path)

                guests_phone = await phones.arrive(ArrivalWithInvite(hosts_phone.told.invite))
                assert guests_phone.told == GuestsPhone(guests_phone.told.audio_path)

        asyncio.run(joining())

    def test_a_phone_that_arrives_with_another_invite_is_refused(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock)
            async with StandInPhones(session, clock, clock.now()) as phones:
                assert await closed_with(phones, ArrivalWithInvite("another-invite")) is Close.NOT_LET_IN

        asyncio.run(joining())

    def test_an_audio_connection_opened_with_another_key_is_refused(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock)
            async with StandInPhones(session, clock, clock.now()) as phones:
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
    def test_a_phones_spoken_words_are_saved_lines_each_credited_to_a_temporary_voice_per_person(self) -> None:
        # Ann and Bob take turns on one Phone.
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1}),
            Said("Bob", 10.0, "it is booked", heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=15)

        assert transcript == [(1, "shall we start"), (2, "yes please"), (1, "first the hall"), (2, "it is booked")]

    def test_a_phones_last_words_are_saved_when_the_session_ends_with_no_pause_after_them(self) -> None:
        # Ann's words become final at the beat at 8 s, and the session ends at 8.5 s, before any pause after them. Her
        # line is saved once its Recording has been heard to the end.
        script = [Said("Ann", 6.0, "good night", heard_by={"host": 0.1})]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=8.5)

        assert [(line.voice, [word.text for word in line.words]) for line in played.saved] == [(1, ["good", "night"])]


class TestPhonesShowSavedLines:
    def test_every_phone_in_a_session_is_sent_each_saved_line_and_one_let_in_late_every_saved_line_so_far(
        self,
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
            # Let in at 12 s, and never taps to record.
            "late guest": SimulatedPhone(sound_at(script, "late guest"), arrives_at=12.0, taps_at_own_clock=30.0),
        }

        played = play(script, phones, seconds=16)

        assert {name: shown_by(played, name) for name in phones} == {
            "host": [(1, "good morning everyone"), (1, "shall we start")],
            "guest": [(1, "good morning everyone"), (1, "shall we start")],
            "late guest": [(1, "good morning everyone"), (1, "shall we start")],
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


# Five translated words held back, so a test of what is held back sees it whatever today's count is.
FIVE_HELD_BACK = BubbleDials(held_back=5)


# Every translated word shown, none held back, so a test of how Bubbles are cut sees each translation whole.
EVERY_WORD_SHOWN = BubbleDials(held_back=0)


class TestReceived:
    def test_each_phone_gives_back_every_message_it_received_in_order_and_rebuilding_from_them_gives_its_last_screen(
        self,
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 4.0, "and to you.", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), arrives_at=3.0),
        }

        played, _ = play_translating(script, phones, seconds=8, translator_delay=1.0)

        for name in phones:
            received = played.received[name]
            # Its state first, as it was let in, then everything after it, each at its moment, in arrival order.
            assert isinstance(received[0].message, HostsPhone if name == "host" else GuestsPhone)
            assert received[0].at == played.shown[name][0].at
            moments = [one.at for one in received]
            assert moments == sorted(moments)
            # Built again by the Phone link's rules, the messages give the screen the Phone last showed.
            messages = [one.message for one in received[1:]]
            last = played.shown[name][-1]
            assert (
                lines_shown(m for m in messages if isinstance(m, LineSaved | LiveLine | LiveLineEnded | VoiceChanged))
                == last.lines
            )
            assert bubbles_shown(m for m in messages if isinstance(m, Bubble | BubbleEnded)) == last.bubbles
            assert last.lines
        assert played.shown["host"][-1].bubbles


class TestIntestines:
    def test_a_played_table_keeps_its_moments_on_the_session_clock_its_phones_received_on(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "and to you.", heard_by={"host": 0.1}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=8)

        saved_at = [moment.at for moment in played.intestines if moment.label == "saved line"]
        sent_at = [one.at for one in played.received["host"] if isinstance(one.message, LineSaved)]
        # Each line reaches the Phone at most a step after it was saved, both timed from the one session start.
        assert len(saved_at) == len(sent_at) == 2
        assert all(0 <= sent - saved <= 0.1 + 1e-9 for saved, sent in zip(saved_at, sent_at, strict=True))

    # Each Moment is checked by its lane, label, Phone and the numbers and words heard its explanation gives, never its
    # wording, so an explanation can be reworded for the owner without breaking these tests.

    def test_each_line_saved_is_a_lines_moment_on_its_phone_with_the_pause_that_cut_it(self) -> None:
        # Only the Host's Phone hears: Ann, then after a 1.3-second pause Ann again, then at once Bob.
        script = [
            Said("Ann", 0.2, "one two", heard_by={"host": 0.1}),
            Said("Ann", 2.5, "three", heard_by={"host": 0.1}),
            Said("Bob", 3.0, "four five", heard_by={"host": 0.1}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=8)

        saved = [moment for moment in played.intestines if moment.label == "saved line"]
        assert {(moment.lane, moment.phone) for moment in saved} == {("Lines", "host")}
        one_two, three, four_five = saved
        assert [quoted_in(moment)[0] for moment in saved] == ["one two", "three", "four five"]
        # "one two" is cut by the 1.3 s pause after it, at least the pause of 0.7 s, once "three" is heard; "three" by
        # Bob's "four" at once, with no pause, each within the 3 s or so Hearing and crediting take.
        assert {1.3, 0.7} <= set(numbers_in(one_two))
        assert not {1.3, 0.7} & set(numbers_in(three))
        assert "speaker" in three.explanation
        assert "speaker" not in one_two.explanation
        assert 3.0 < one_two.at <= three.at <= four_five.at < 6.5

    def test_what_each_phone_heard_is_a_hearing_moment_by_live_line_and_each_word_picked_says_how_sure(self) -> None:
        # Ann, then after a pause Ann again, her "house" heard by the speech model as "hause", though it is unsure
        # enough for word statistics to pick "house".
        script = [
            Said("Ann", 0.2, "one two", heard_by={"host": 0.1}),
            Said("Ann", 2.5, "the house", heard_by={"host": 0.1}, misheard_by={"host": "the hause"}, unsure=True),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=8)

        # "one two" fed one Live line, the one its Saved line replaced; each beat that heard some of it said so.
        saved = next(moment for moment in played.intestines if moment.label == "saved line")
        heard = [moment for moment in played.intestines if moment.lane == "Hearing" and moment.live_line is not None]
        assert {moment.phone for moment in heard} == {"host"}
        of_one_two = [moment for moment in heard if moment.live_line in numbers_in(saved)]
        assert {word for moment in of_one_two for word in moment.label.split()} == {"one", "two"}
        assert all(moment.at <= saved.at for moment in of_one_two)
        # The speech model's top guess "hause", 1.0 less likely in log score over a word misheard, so e^-1, 37% sure;
        # word statistics picked "house", a little less likely still.
        (picked,) = [moment for moment in played.intestines if moment.label.startswith("word picked")]
        assert (picked.lane, picked.label, picked.phone, picked.live_line) == (
            "Hearing",
            "word picked: house",
            "host",
            None,
        )
        assert {"house", "hause"} <= set(quoted_in(picked))
        assert 37 in numbers_in(picked)
        assert 3.0 < picked.at < 7.0

    def test_a_correction_pass_re_credit_is_a_cleanup_moment_with_its_room_removed_likeness(self) -> None:
        script = TestCorrectionPass.ann_walks_to_the_far_end()

        played = play(script, TestCorrectionPass().phones(script), seconds=32, rooms=TestCorrectionPass.ROOMS)

        (re_credit,) = [moment for moment in played.intestines if moment.label == "re-credited"]
        assert (re_credit.lane, re_credit.phone) == ("Cleanup", "guest")
        assert quoted_in(re_credit)[0] == TIME
        # From Voice 3 to Voice 1, alike with rooms removed at least the Room-removed line 0.25.
        assert {3, 1} <= set(numbers_in(re_credit))
        assert 0.25 in scores_in(re_credit)
        assert all(score >= 0.25 for score in scores_in(re_credit))
        # Once Bob's voice reaches the Guest's Phone at 19 s and is heard there.
        assert 19.0 < re_credit.at < 32.0

    def test_two_voices_joined_is_a_cleanup_moment_for_the_whole_session_with_their_likeness(self) -> None:
        script = ann_unsure_then_sure(heard_by={"host": 0.1, "guest": 0.05})
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=31)

        (joined,) = [moment for moment in played.intestines if moment.label == "voices joined"]
        assert (joined.lane, joined.phone) == ("Cleanup", None)
        # The voice of her full lines, Voice 2, is joined into Voice 1, alike at least the Joining line 0.42.
        assert {2, 1} <= set(numbers_in(joined))
        assert 0.42 in scores_in(joined)
        assert all(score >= 0.42 for score in scores_in(joined))
        assert 15.0 < joined.at < 31.0

    def test_a_correction_pass_split_is_a_cleanup_moment_on_its_phone_never_said_as_re_credited(self) -> None:
        # The Host's Phone's room colours its voices so much that Bob, answering Ann there with no pause, is credited
        # to her voice, so one Saved line holds both; the Guest's Phone hears Bob and Cat apart, so with rooms removed
        # he sounds like himself, and the Correction pass splits the line where the Diarizer marked him start. Each
        # Phone's microphone picks up the whole table, as a Test clip's Recordings do, for the Clock match.
        script = [
            Said("Bob", 1.0, "good morning to you all", heard_by={"guest": 0.1}),
            Said("Cat", 4.0, "hello there my friends", heard_by={"guest": 0.1}),
            Said("Ann", 9.0, "plan for today", heard_by={"host": 0.1}),
            Said("Bob", 10.5, "and what about lunch then", heard_by={"host": 0.1}),
            Said("Ann", 16.0, HALL, heard_by={"host": 0.1}),
            Said("Bob", 20.0, "we could have sandwiches", heard_by={"guest": 0.1}),
        ]
        table = [replace(said, heard_by={"host": 0.1, "guest": 0.1}) for said in script]
        phones = {
            "host": SimulatedPhone(sound_at(table, "host")),
            "guest": SimulatedPhone(sound_at(table, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=30, rooms={"host": 0.7})

        (split,) = [moment for moment in played.intestines if moment.label == "split"]
        assert (split.lane, split.phone) == ("Cleanup", "host")
        assert quoted_in(split) == [
            "plan for today and what about lunch then",
            "plan for today",
            "and what about lunch then",
        ]
        assert 2 in numbers_in(split)
        re_credited = [moment for moment in played.intestines if moment.label == "re-credited"]
        assert not [moment for moment in re_credited if quoted_in(moment)[0] == quoted_in(split)[0]]
        assert 13.0 < split.at < 30.0

    def test_each_turn_found_and_credited_is_a_who_said_it_moment_on_its_phone_with_its_likeness(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 5.0, "and to you all", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=10)

        who_said_it = [moment for moment in played.intestines if moment.lane == "Who said it"]
        # Each person's turn is found on each Phone, once, from its start to its end, once that end is known: when its
        # speaker's next turn starts there, or the Recording ends.
        found = [moment for moment in who_said_it if moment.label == "turn found"]
        spans = [(moment.phone, *numbers_in(moment)) for moment in found]
        assert sorted(spans) == [("guest", 1.0, 2.5), ("guest", 5.0, 7.0), ("host", 1.0, 2.5), ("host", 5.0, 7.0)]
        assert all(max(numbers_in(moment)) <= moment.at + 0.05 for moment in found)
        # Each credited turn says which voice: a new one, one a Phone shows, or one no Phone shows yet.
        credited = [moment for moment in who_said_it if moment.label.startswith("credited")]
        assert {moment.phone for moment in credited} == {"host", "guest"}
        assert all(
            re.fullmatch(r"credited to (a new voice|Voice \d|Temporary voice \d+)", moment.label) for moment in credited
        )
        # The first turn credited has no voice to sound like, so no likeness; Bob's first sounds like nobody before,
        # below the Same-voice line 0.38; each turn heard on the other Phone sounds like its person, at or above it.
        first, *rest = credited
        assert first.label == "credited to a new voice"
        assert not scores_in(first)
        (new,) = [moment for moment in rest if moment.label == "credited to a new voice"]
        assert 0.38 in scores_in(new)
        assert min(scores_in(new)) < 0.38
        known = [moment for moment in rest if moment is not new]
        assert len(known) == 2
        assert all(0.38 in scores_in(moment) and min(scores_in(moment)) >= 0.38 for moment in known)

    def test_a_voice_recognised_is_a_who_said_it_moment_for_the_whole_session_with_its_likeness(self) -> None:
        script = ann_unsure_then_sure(heard_by={"host": 0.1})

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, 31, voices=a_group_that_named_ann())

        (recognised,) = [moment for moment in played.intestines if moment.label.startswith("recognised")]
        assert (recognised.lane, recognised.label, recognised.phone) == ("Who said it", 'recognised as "Ann"', None)
        # Alike at or above the Recognising line 0.5.
        assert 0.5 in numbers_in(recognised)
        assert all(score >= 0.5 for score in scores_in(recognised))

    def test_each_ask_of_the_translator_and_its_answer_are_translation_moments_for_the_whole_session(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1})]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=7,
            translator_delay=0.5,
        )

        translation = [moment for moment in played.intestines if moment.lane == "Translation"]
        assert {moment.phone for moment in translation} == {None}
        asks = translation[::2]
        answers = translation[1::2]
        assert {moment.label for moment in asks} == {"asked"}
        assert {moment.label for moment in answers} == {"answered"}
        # Each ask names the Reading language and what was asked, the whole line last; each answer comes the fake's
        # 0.5 s later, saying so.
        assert all("kor_Hang" in ask.explanation for ask in asks)
        assert [quoted_in(ask)[0] for ask in asks] == ["good morning", "good morning everyone."]
        for ask, answer in zip(asks, answers, strict=True):
            assert answer.at == pytest.approx(ask.at + 0.5)
            assert 0.5 in numbers_in(answer)
        # A table read as heard asks nothing.
        as_heard = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=7)
        assert not [moment for moment in as_heard.intestines if moment.lane == "Translation"]

    @pytest.mark.parametrize(
        ("delay", "fails", "after", "numbers"),
        [(30.0, False, 2.0, {2.0}), (0.0, True, 0.0, {2.0, 0.0})],
        ids=["timed out", "no translation"],
    )
    def test_no_answer_is_a_translation_moment_at_the_time_limit_or_when_the_translator_gave_nothing(
        self, delay: float, fails: bool, after: float, numbers: set[float]
    ) -> None:
        # One answers past the time limit of 2 s, so is given up at it; the other answers at once, with nothing, said
        # with how long it took, 0.0 s.
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=7,
            translator_delay=delay,
            translator_fails=fails,
        )

        translation = [moment for moment in played.intestines if moment.lane == "Translation"]
        asks, no_answers = translation[::2], translation[1::2]
        assert {moment.label for moment in asks} == {"asked"}
        assert {(moment.label, moment.phone) for moment in no_answers} == {("no answer", None)}
        for ask, no_answer in zip(asks, no_answers, strict=True):
            assert quoted_in(no_answer)[0] == quoted_in(ask)[0]
            assert no_answer.at == pytest.approx(ask.at + after)
            assert set(numbers_in(no_answer)) == numbers


def numbers_in(moment: Moment) -> list[float]:
    """Every number `moment`'s explanation gives, in order, whatever its wording: the times, voices and scores that
    decided it."""
    return [float(number) for number in re.findall(r"-?\d+(?:\.\d+)?", moment.explanation)]


def scores_in(moment: Moment) -> list[float]:
    """The likenesses and the lines they were held to that `moment`'s explanation gives, each written to two places."""
    return [float(number) for number in re.findall(r"-?\d+\.\d\d\b", moment.explanation)]


def quoted_in(moment: Moment) -> list[str]:
    """Each run of words `moment`'s explanation quotes, in order: the words heard, asked or picked."""
    return re.findall(r'"([^"]*)"', moment.explanation)


class TestBubbles:
    def test_a_reader_in_korean_sees_spoken_words_in_grey_in_a_bubble_until_their_translation_replaces_them(
        self,
    ) -> None:
        # The Guest's Phone hasn't chosen a Reading language.
        script = [Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest")),
        }

        played, _ = play_translating(script, phones, seconds=7, translator_delay=1.0, bubble_dials=FIVE_HELD_BACK)

        # The translator's fake answers with the words in capitals, tagged with the Reading language. Until the sentence
        # is finished, the last few words of its translation are held back, and their spoken words with them. Ann heard
        # on the Guest's Phone too shows one Bubble, as she shows one Live line.
        assert bubble_showings(played, "host") == [
            [],
            [("", "good morning")],
            [("", "")],
            [("", "everyone.")],
            [("[kor_Hang] GOOD MORNING EVERYONE.", "")],
        ]
        # Beneath it, in small text, the words heard behind its translation, those asked for included; none before.
        heard = [tuple(bubble.heard for bubble in shown.bubbles) for shown in played.shown["host"]]
        assert list(dict.fromkeys(heard)) == [(), ("",), ("good morning",), ("good morning everyone.",)]

    def test_a_reader_in_the_spoken_language_sees_bubbles_as_heard_final_words_then_grey_with_nothing_beneath(
        self,
    ) -> None:
        # The Host's Phone reads English, the Spoken language, by choosing it; the Guest's by never choosing.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 3.5, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn"),
            "guest": SimulatedPhone(sound_at(script, "guest")),
        }

        played, translator = play_translating(script, phones, seconds=10, translator_delay=1.0)

        # Her Bubble shows what her Live lines show, nothing held back: the words final so far, then in grey those
        # that may still change. A word heard and taken back leaves it. A Live line whose voice isn't known yet begins
        # a Bubble of its own.
        assert showings(played)[1:] == [
            [("live", "", "good morning")],
            [("live", "good morning everyone.", ""), ("live", "", "shall")],
            [("live", "good morning everyone.", "")],
            [(1, "good morning everyone."), ("live", "shall we start", "")],
            [(1, "good morning everyone."), (1, "shall we start")],
        ]
        expected = [
            [],
            [("", "good morning")],
            [("good morning everyone.", "shall")],
            [("good morning everyone.", "")],
            [("good morning everyone.", ""), ("shall we start", "")],
        ]
        assert bubble_showings(played, "host") == expected
        assert bubble_showings(played, "guest") == expected
        # Nothing shows beneath, and the translator is never asked.
        for phone in phones:
            assert {bubble.heard for shown in played.shown[phone] for bubble in shown.bubbles} == {""}
        assert translator.asked == []

    def test_a_persons_bubble_runs_on_past_a_short_pause_and_ends_whole_once_they_pause_past_the_bubble_pause(
        self,
    ) -> None:
        # Each word lasts half a second. Ann pauses 1 s after her first line, past the pause a Saved line is cut at but
        # short of the Bubble pause, though her first line ends a sentence; then 3.5 s, past it. The translator's fake
        # translates each finished sentence on its own.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Ann", 3.5, "shall we start", heard_by={"host": 0.1}),
            Said("Ann", 8.5, "first the budget", heard_by={"host": 0.1}),
        ]

        played, _ = play_translating(
            script, {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")}, seconds=14
        )

        assert shown_by(played, "host") == [
            (1, "good morning everyone."),
            (1, "shall we start"),
            (1, "first the budget"),
        ]
        showings = bubble_showings(played, "host")
        # Once Ann has paused past the Bubble pause, her Bubble ends, and its unfinished sentence's last translated
        # words, held back until then, show, before she speaks again.
        assert [("[kor_Hang] GOOD MORNING EVERYONE. [kor_Hang] SHALL WE START", "")] in showings
        assert showings[-1] == [
            ("[kor_Hang] GOOD MORNING EVERYONE. [kor_Hang] SHALL WE START", ""),
            ("[kor_Hang] FIRST THE BUDGET", ""),
        ]

    def test_a_speaker_heard_on_a_phone_lagging_the_others_keeps_one_bubble_across_a_short_pause(self) -> None:
        # Both Phones hear Bob; only the Host's hears Ann. The Host's Phone goes quiet for 5 s, from just after Ann's
        # first line, while the Guest's keeps sending, so Ann's words after her 1 s pause, short of the Bubble pause,
        # reach the session well after the Guest's Phone's.
        script = [
            Said("Bob", 1.0, "hello everyone", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 2.5, "good morning and welcome", heard_by={"host": 0.1}),
            Said("Ann", 5.5, "shall we start", heard_by={"host": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), stalls=((5.0, 10.0),)),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=14)

        assert bubble_showings(played, "guest")[-1] == [
            ("hello everyone", ""),
            ("good morning and welcome shall we start", ""),
        ]

    def test_a_speaker_talked_over_at_length_keeps_one_bubble_and_whoever_cut_in_gets_their_own(self) -> None:
        # Ann sits by the Host's Phone and Bob by the Guest's, which hears Ann faintly. Bob cuts in with a whole
        # sentence while Ann is talking, and Ann goes on 1 s after her first line, short of the Bubble pause.
        script = [
            Said("Ann", 1.0, "hey my name is michael", heard_by={"host": 0.1, "guest": 0.03}),
            Said("Bob", 2.5, "sorry is this seat taken", heard_by={"guest": 0.1}),
            Said("Ann", 4.5, "what is your name", heard_by={"host": 0.1, "guest": 0.03}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, _ = play_translating(script, phones, seconds=12)

        assert bubble_showings(played, "host")[-1] == [
            ("[kor_Hang] HEY MY NAME IS MICHAEL WHAT IS YOUR NAME", ""),
            ("[kor_Hang] SORRY IS THIS SEAT TAKEN", ""),
        ]
        # The Guest's Phone, reading English as heard, gets the same Bubble breaks.
        assert bubble_showings(played, "guest")[-1] == [
            ("hey my name is michael what is your name", ""),
            ("sorry is this seat taken", ""),
        ]

    def test_speech_running_past_the_longest_bubble_length_starts_a_new_bubble_at_the_speakers_next_live_line(
        self,
    ) -> None:
        # Ann pauses 1 s between lines, short of the Bubble pause. Her third line begins 6 s after her first word.
        script = [
            Said("Ann", 1.0, "one two three four", heard_by={"host": 0.1}),
            Said("Ann", 4.0, "five six seven eight", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "nine ten eleven", heard_by={"host": 0.1}),
        ]

        played, _ = play_translating(
            script,
            {"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")},
            seconds=13,
            bubble_dials=replace(TODAYS_BUBBLE_DIALS, longest=5.0),
        )

        assert bubble_showings(played, "host")[-1] == [
            ("[kor_Hang] ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT", ""),
            ("[kor_Hang] NINE TEN ELEVEN", ""),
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
            # Her Bubbles, read as heard, keep their words and show her one voice too.
            bubbles = played.shown[phone][-1].bubbles
            assert [bubble.translated for bubble in bubbles] == ["yes", "mm right", PLAN, HALL, TIME, FOOD]
            assert len({bubble.voice for bubble in bubbles}) == 1


class TestCorrectionPass:
    # The Guest's Phone's room colours every voice it hears.
    ROOMS = {"guest": 0.2}

    @staticmethod
    def ann_walks_to_the_far_end() -> list[Said]:
        """Ann talks beside the Host's Phone, which the Guest's Phone hears faintly enough to place it; Bob answers
        beside the Host's Phone; then Ann walks to the far end, where only the Guest's Phone hears her, unsure of her
        voice: a voice of its own. Only once Bob's voice reaches the Guest's Phone too, at 19 s, does each Phone's room
        have more than one voice in it to take out."""
        return [
            Said("Ann", 1.0, PLAN, heard_by={"host": 0.1}),
            Said("Ann", 1.0, PLAN, heard_by={"guest": 0.03}, voice_unsure=True),
            Said("Ann", 6.0, HALL, heard_by={"host": 0.1}),
            Said("Bob", 10.0, "and what about lunch then", heard_by={"host": 0.1}),
            Said("Ann", 14.0, TIME, heard_by={"guest": 0.1}, voice_unsure=True),
            Said("Bob", 19.0, "we could have sandwiches", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Ann", 23.0, FOOD, heard_by={"guest": 0.1}, voice_unsure=True),
        ]

    def phones(self, script: Sequence[Said]) -> dict[str, SimulatedPhone]:
        return {
            "host": SimulatedPhone(sound_at(script, "host")),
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
        # Read as heard, the Bubble the line was in moves to her voice too, and is highlighted as it changes.
        for phone in ("host", "guest"):
            [highlighted] = [shown for shown in played.shown[phone] if shown.bubbles_corrected]
            [moved] = [bubble for bubble in highlighted.bubbles if bubble.id in highlighted.bubbles_corrected]
            assert (moved.voice, moved.translated) == (1, TIME)
            assert [(bubble.voice, bubble.translated) for bubble in played.shown[phone][-1].bubbles] == [
                (1, PLAN),
                (1, HALL),
                (2, bob),
                (1, TIME),
                (2, "we could have sandwiches"),
                (1, FOOD),
            ]

    def test_a_line_kept_partly_from_a_phone_whose_turns_were_all_credited_by_louder_twin_is_shown_and_never_lost(
        self,
    ) -> None:
        # A close call keeps Ann's misheard last word from the far Phone, whose turn is credited only by Louder twin.
        script = [
            Said(
                "Ann",
                1.0,
                PLAN,
                heard_by={"host": 0.1, "far": 0.09},
                misheard_by={"host": "so the plan for today is sample"},
            ),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "far": SimulatedPhone(sound_at(script, "far"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=12, rooms={"far": 0.9})

        on_far = [
            moment for moment in played.intestines if moment.label.startswith("credited") and moment.phone == "far"
        ]
        assert on_far and all("Louder twin" in moment.explanation for moment in on_far)
        assert played.closed == {"host": (), "far": ()}
        for phone in ("host", "far"):
            assert shown_by(played, phone) == [(1, PLAN)]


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


class TestTalkingAtOnce:
    def test_someone_talking_over_the_first_speaker_gets_a_saved_line_of_their_own_from_the_phone_that_hears_them_best(
        self,
    ) -> None:
        # Ann sits by the Host's Phone and Bob by the Guest's, and each Phone hears the other person faintly. Bob cuts
        # in while Ann is still talking. Each Phone's speech model writes the voice it hears loudest, and each word is
        # kept once, with no overheard copies.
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


class TestNamingVoices:
    def test_a_voice_one_phone_names_shows_its_name_on_every_phone_and_is_kept_for_the_group_at_once(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        # The Guest's Phone names Ann's voice once her line is shown, and the Listener fails at the beat at 10 s, so a
        # session that fails loses nothing.
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(
                sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1, names_voices=((8.0, 1, "Ann"),)
            ),
        }
        shelf = FakeHomeShelf(SteppedClock())

        played = play(
            script, phones, seconds=16, fails_at_beat=5, voices=GroupVoices.on_the_home_shelf(shelf, "our group")
        )

        assert {name: played.shown[name][-1].names for name in phones} == {"host": {1: "Ann"}, "guest": {1: "Ann"}}
        assert [voice.name for voice in GroupVoices.on_the_home_shelf(shelf, "our group").remembered()] == ["Ann"]


def a_group_that_named_ann() -> GroupVoices:
    """A Group whose last session, where Ann talked and then Bob, named Ann's voice and left Bob's unnamed."""
    script = [
        Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
        Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
        Said("Ann", 7.0, "first we book the hall", heard_by={"host": 0.1}),
    ]
    voices = GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "our group")
    phone = SimulatedPhone(sound_at(script, "host"), names_voices=((12.0, 1, "Ann"),))
    play(script, {"host": phone}, seconds=16, voices=voices)
    return voices


class TestRecognisingVoices:
    def test_a_voice_named_in_one_session_is_recognised_by_sound_in_the_next_and_its_lines_shown_take_its_name(
        self,
    ) -> None:
        script = ann_unsure_then_sure(heard_by={"host": 0.1})

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, 31, voices=a_group_that_named_ann())

        # Her short first lines, which sound unlike her, are shown in an unnamed voice of their own, until it is joined
        # into the voice of her full lines, which sounds like her.
        assert shown_by(played, "host", at=15.0) == [(1, "yes"), (1, "mm right"), (2, PLAN)]
        assert [shown.names for shown in played.shown["host"] if shown.at <= 15.0][-1] == {2: "Ann"}
        assert shown_by(played, "host") == [(2, "yes"), (2, "mm right"), (2, PLAN), (2, HALL), (2, TIME), (2, FOOD)]
        assert played.shown["host"][-1].names == {2: "Ann"}
