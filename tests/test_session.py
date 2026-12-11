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

from voicewell.bubbles.translator.fake import FakeTranslator, said_in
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
    ShownWord,
    VoiceChanged,
    bubbles_shown,
    lines_shown,
)
from voicewell.played_table import (
    TODAYS_BUBBLE_DIALS,
    TODAYS_DIALS,
    BubbleDials,
    Dials,
    ClosedAs,
    ClosedBySession,
    LineSaved,
    Moment,
    PlayedTable,
    Shown,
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
    dials: Dials = TODAYS_DIALS,
) -> PlayedTable:
    """A session held to English, with Stand-in Phones playing each of `phones` at the table, by name, the
    first being the Host's Phone and the rest Guests' Phones, from the session's start until `seconds` after it, the
    Listener's fake hearing as `script` says, failing at the beat `fails_at_beat` if given; of the Group whose voices
    are `voices`, or of a Group that remembers nobody; the translator's fake answering each translation at once; its
    Listener colouring each Phone's voiceprints with its room's share in `rooms`, by its name; its Transcript made by
    `dials`, today's unless given."""
    played, _ = play_translating(
        script, phones, seconds, fails_at_beat=fails_at_beat, voices=voices, rooms=rooms, dials=dials
    )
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
    guesses_nothing: bool = False,
    dials: Dials = TODAYS_DIALS,
) -> tuple[PlayedTable, FakeTranslator]:
    """A session played as `play` plays it, its Transcript made by `dials` and its Bubbles by `bubble_dials`, each
    today's unless given, with the
    translator's fake answering each translation and each guess `translator_delay` seconds after it is asked for,
    failing each if `translator_fails`, guessing nothing was said at every "…" if `guesses_nothing`; and that fake, as
    the session left it."""
    listener = FakeListener(script, BUILDS, fails_at_beat=fails_at_beat, rooms=rooms)
    group = voices if voices is not None else GroupVoices.on_the_home_shelf(FakeHomeShelf(SteppedClock()), "a group")
    made: list[FakeTranslator] = []

    def translator(clock: SteppedClock) -> FakeTranslator:
        made.append(FakeTranslator(clock, translator_delay))
        made[0].fails = translator_fails
        made[0].guesses_nothing = guesses_nothing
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
            dials,
            bubble_dials=bubble_dials,
        )
    )
    return played, made[0]


def shown_by(played: PlayedTable, phone: str, at: float | None = None) -> list[tuple[int, str]]:
    """Each line the Phone named `phone` showed at `at` seconds on the session's clock, by default at the end, or
    when it left, its Temporary voice and words, in the order shown."""
    showing = [shown for shown in played.shown[phone] if at is None or shown.at <= at][-1]
    return [(line.voice, text(line.words)) for line in showing.lines if isinstance(line, LineSaved)]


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
            (line.voice, text(line.words))
            if isinstance(line, LineSaved)
            else ("live", text(line.final), text(line.provisional))
            for line in shown.lines
        ]
        for shown in played.shown["host"]
    ]


def bubble_showings(played: PlayedTable, phone: str) -> list[list[tuple[str, str]]]:
    """Every Bubble the Phone named `phone` showed, in turn, from when it was let in: each Bubble it showed, in the
    order shown, as its translated words and then its spoken words, shown in grey; only changes to its Bubbles
    count."""
    showings = [
        [(text(bubble.translated), text(bubble.spoken)) for bubble in shown.bubbles] for shown in played.shown[phone]
    ]
    return [showing for before, showing in zip([None, *showings], showings, strict=False) if showing != before]


def text(words: Sequence[ShownWord]) -> str:
    """`words` as one line of text, each followed by one space but the last, a Guessed word in square brackets."""
    return " ".join(f"[{word.text}]" if word.kind == "guessed" else word.text for word in words)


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


# Just before a session ending at 12 s ends.
BEFORE_THE_END = 11.9
# Word scorer numbers that show a word only where the speech model is all but sure of it, at least 99%, and "…"
# wherever it is not, never "nothing said here": whatever the learned numbers are, a misheard word is surely "…".
SURE_WORDS_OR_DROWNED = Dials.trusting_the_speech_model(0.99)
# Ann sits by the Host's Phone and Bob by the Guest's, each Phone hearing the other faintly. Bob talks over Ann's first
# three words of her last line: the Host's Phone, hearing two at once, mishears them, unsure, and the Guest's writes
# Bob's. Her last word, once Bob has stopped, the Guest's Phone hears right. So her last line shows as "… … … hall".
ANNS_WORDS_DROWNED_BY_BOB = [
    Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.05}),
    Said("Bob", 3.0, "and to you", heard_by={"host": 0.05, "guest": 0.1}),
    Said("Bob", 5.0, "well no wait stop now", heard_by={"host": 0.05, "guest": 0.1}),
    Said(
        "Ann",
        6.0,
        "we book the hall",
        heard_by={"host": 0.1, "guest": 0.05},
        misheard_by={"host": "wa bak tha hell"},
    ),
]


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

    def test_a_word_misheard_by_one_phone_but_heard_right_by_the_others_shows_right(self) -> None:
        # Ann sits by the Host's Phone, which hears her loudest but mishears "simple"; the two Guests' Phones hear her
        # less loudly, and right.
        script = [
            Said(
                "Ann",
                1.0,
                PLAN,
                heard_by={"host": 0.1, "guest": 0.05, "another guest": 0.05},
                misheard_by={"host": "so the plan for today is sample"},
            )
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
            "another guest": SimulatedPhone(sound_at(script, "another guest"), clock_offset=-0.2, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=12)

        assert shown_by(played, "host") == [(1, PLAN)]

    def test_one_person_heard_by_three_phones_has_each_word_shown_once(self) -> None:
        script = [
            Said("Ann", 1.0, PLAN, heard_by={"host": 0.1, "guest": 0.05, "another guest": 0.03}),
            Said("Ann", 6.0, HALL, heard_by={"host": 0.1, "guest": 0.05, "another guest": 0.03}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
            "another guest": SimulatedPhone(sound_at(script, "another guest"), clock_offset=-0.2, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=12)

        for phone in phones:
            assert shown_by(played, phone) == [(1, PLAN), (1, HALL)]

    def test_a_spot_no_phone_could_make_out_shows_a_drowned_word_in_its_place_where_a_phone_heard_the_rest(
        self,
    ) -> None:
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=12, dials=SURE_WORDS_OR_DROWNED)

        # Until its guess, asked for as the session ends at 12 s.
        expected = [(1, "good morning everyone"), (2, "and to you well no wait stop now"), (1, "… … … hall")]
        for phone in phones:
            assert shown_by(played, phone, at=BEFORE_THE_END) == expected
            # Read as heard, in the Spoken language, her Bubble shows each "…" in its place too.
            before_the_end = [shown for shown in played.shown[phone] if shown.at <= BEFORE_THE_END][-1]
            assert [text(bubble.translated) for bubble in before_the_end.bubbles][-1] == "… … … hall"
        # Each "…" keeps what was heard there, for a guess to be made from.
        assert [
            [spelling for spelling, _ in word.said.heard]
            for line in played.saved
            for word in line.words
            if not isinstance(word.said, str)
        ] == [
            ["wa"],
            ["bak"],
            ["tha"],
        ]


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
        # middle of its window, from 3 s to 1 s before the beat, has heard it (ADR 167). Each word lasts half a second.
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

    def test_what_each_phone_heard_is_a_hearing_moment_by_live_line_and_each_word_picked_says_how_likely(self) -> None:
        # Ann, then after a pause Ann again, heard by both Phones; the Host's Phone, nearer her, mishears her "house" as
        # "hause", unsure, and the Guest's hears it right.
        script = [
            Said("Ann", 0.2, "one two", heard_by={"host": 0.1, "guest": 0.05}),
            Said(
                "Ann",
                2.5,
                "the house",
                heard_by={"host": 0.1, "guest": 0.05},
                misheard_by={"host": "the hause"},
                unsure=True,
            ),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=8)

        # "one two" fed one Live line, the one its Saved line replaced; each beat that heard some of it said so.
        saved = next(moment for moment in played.intestines if moment.label == "saved line")
        heard = [moment for moment in played.intestines if moment.lane == "Hearing" and moment.live_line is not None]
        assert {moment.phone for moment in heard} <= {"host", "guest"}
        of_one_two = [moment for moment in heard if moment.live_line in numbers_in(saved)]
        assert {word for moment in of_one_two for word in moment.label.split()} == {"one", "two"}
        assert all(moment.at <= saved.at for moment in of_one_two)
        # Each word shown was picked by the word scorer, once, saying how likely it found it and what else: "house",
        # from the Guest's Phone, which heard it surest, over the Host's "hause" and nothing said there.
        picked = [moment for moment in played.intestines if moment.label.startswith("word picked")]
        assert [moment.label for moment in picked] == [
            f"word picked: {word}" for word in ("one", "two", "the", "house")
        ]
        house = picked[-1]
        assert (house.lane, house.phone, house.live_line) == ("Hearing", "guest", None)
        assert {"house", "hause"} <= set(quoted_in(house))
        assert 3.0 < house.at < 7.0

    def test_two_voices_joined_is_a_cleanup_moment_for_the_whole_session_with_their_likeness(self) -> None:
        script = ann_unsure_then_sure()

        played = play(script, at_anns_table(script), seconds=ANNS_SECONDS)

        joined, *_ = [moment for moment in played.intestines if moment.label == "voices joined"]
        assert (joined.lane, joined.phone) == ("Cleanup", None)
        # The voice of her full lines, Voice 5, is joined into her first, Voice 1, as whole voices of at least 10 s,
        # one spoken in the last 15 s, likely one person at least the join dial 0.8.
        assert {5, 1, 10, 15, 0.8} <= set(numbers_in(joined))
        assert all(score >= 0.8 for score in scores_in(joined))
        assert 30.0 < joined.at < ANNS_SECONDS

    def test_each_turn_found_and_credited_is_a_who_said_it_moment_on_its_phone_with_its_chances(self) -> None:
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
        # The first turn credited has nothing to be asked against, so no chance. Every other says how likely the
        # speaker scorer found it the same person as the likeliest voice so far, or as another Phone's turn at the
        # same moment, against the join dial 0.8: Ann's turn on the other Phone is likely her, and Bob's first turn
        # is unlikely anyone before.
        first, *rest = credited
        assert first.label == "credited to a new voice"
        assert not scores_in(first)
        assert all(0.8 in numbers_in(moment) for moment in rest)
        anns = [moment for moment in rest if numbers_in(moment)[:1] == [1.0]]
        bobs = [moment for moment in rest if numbers_in(moment)[:1] == [5.0]]
        assert len(anns) == 1 and len(bobs) == 2
        assert anns[0].label == "credited to Voice 1"
        assert max(scores_in(anns[0])) > 0.8
        assert all(min(scores_in(moment)) < 0.8 for moment in bobs)
        assert len({moment.label for moment in bobs} - {"credited to a new voice"}) == 1

    def test_a_voice_recognised_is_a_who_said_it_moment_for_the_whole_session_with_its_likeness(self) -> None:
        script = ann_unsure_then_sure()

        played = play(script, at_anns_table(script), ANNS_SECONDS, voices=a_group_that_named_ann())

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
        heard = [tuple(text(bubble.heard) for bubble in shown.bubbles) for shown in played.shown["host"]]
        assert list(dict.fromkeys(heard)) == [(), ("",), ("good morning",), ("good morning everyone.",)]

    def test_a_reader_in_korean_sees_each_drowned_word_grey_in_its_place_in_the_translated_bubble(self) -> None:
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, translator = play_translating(script, phones, seconds=12, dials=SURE_WORDS_OR_DROWNED)

        # The translator is asked for Ann's words with each "…" in its place, and its fake keeps each where it was, as
        # the translator is told to; the Phone page greys every "…" in a Bubble's words.
        assert "… … … hall" in [said_in(asked.speech) for asked in translator.asked]
        # Until its guess, asked for as the session ends at 12 s.
        before_the_end = [shown for shown in played.shown["host"] if shown.at <= BEFORE_THE_END][-1]
        assert [text(bubble.translated) for bubble in before_the_end.bubbles][-1] == "[kor_Hang] … … … HALL"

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
        # that may still change.
        assert showings(played)[1:] == [
            [("live", "", "good morning")],
            [("live", "good morning everyone.", ""), ("live", "", "shall")],
            [(1, "good morning everyone."), ("live", "shall we start", "")],
            [(1, "good morning everyone."), (1, "shall we start")],
        ]
        expected = [
            [],
            [("", "good morning")],
            [("good morning everyone.", "shall")],
            [("good morning everyone. shall we start", "")],
        ]
        assert bubble_showings(played, "host") == expected
        assert bubble_showings(played, "guest") == expected
        # Nothing shows beneath, and the translator is never asked.
        for phone in phones:
            assert {text(bubble.heard) for shown in played.shown[phone] for bubble in shown.bubbles} == {""}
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
        assert [said_in(asked.speech) for asked in translator.asked] == ["good morning", "good morning everyone"]


# Ann's last line, "… … … hall", ends at 8 s; her Bubble ends once the 1.5 s pause after it has been heard, and its
# guess is asked for once the 10 s after it have been heard too: by the beat at 18 s.
BEFORE_ANNS_GUESS = 17.0


class TestGuessedWords:
    def test_each_drowned_word_is_replaced_by_its_guess_marked_guessed_in_the_bubble_and_the_saved_line(self) -> None:
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, translator = play_translating(script, phones, seconds=25, dials=SURE_WORDS_OR_DROWNED)

        # The translator's fake guesses each "…" as the likeliest word heard there; each guess shows in square
        # brackets, as guessed, in its place, once Ann's Bubble and the 10 s after it have been heard.
        for phone in phones:
            assert shown_by(played, phone, at=BEFORE_ANNS_GUESS)[-1] == (1, "… … … hall")
            assert shown_by(played, phone)[-1] == (1, "[wa] [bak] [tha] hall")
            bubbles = [text(bubble.translated) for bubble in played.shown[phone][-1].bubbles]
            assert bubbles[-1] == "[wa] [bak] [tha] hall"
        # The Saved line keeps each guess as a word, marked guessed.
        assert [(word.text, word.kind) for word in played.saved[-1].words] == [
            ("wa", "guessed"),
            ("bak", "guessed"),
            ("tha", "guessed"),
            ("hall", "heard"),
        ]
        # One guess is asked for, of Ann's Bubble, the only one with a "…", with what was said before it.
        (asked,) = translator.guessed
        assert [said_in(line.spoken) for line in asked.meeting] == [
            "good morning everyone",
            "and to you well no wait stop now",
        ]

    def test_a_reader_in_korean_sees_each_guess_marked_guessed_in_place_of_its_drowned_word_with_no_new_translation(
        self,
    ) -> None:
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, translator = play_translating(script, phones, seconds=25, dials=SURE_WORDS_OR_DROWNED)

        # Each guess, the word as heard, fills its "…" in the translation, marked guessed; no translated word around
        # it changes, as her Bubble is not translated again.
        before_the_guess = [shown for shown in played.shown["host"] if shown.at <= BEFORE_ANNS_GUESS][-1]
        assert text(before_the_guess.bubbles[-1].translated) == "[kor_Hang] … … … HALL"
        assert text(played.shown["host"][-1].bubbles[-1].translated) == "[kor_Hang] [wa] [bak] [tha] HALL"
        assert [said_in(asked.speech) for asked in translator.asked].count("… … … hall") == 1

    def test_a_drowned_word_a_join_brings_into_a_bubble_already_guessed_is_guessed_too(self) -> None:
        # Ann's unsure line, two words drowned by Cat, is guessed once its Bubble and the 10 s after it are heard; her
        # full lines, a voice of their own until it is joined to hers, have a word drowned by Dan, and join her Bubble
        # after its guess.
        script: list[Said] = []
        for said in anns_unsure_line_then_full_lines():
            if said.words == ANNS_UNSURE[2]:
                said = replace(said, at=20.0, misheard_by={"host": "and I lake tha idea a lot"})
                script.append(Said("Cat", said.at + 1.0, "me too", heard_by={"host": 0.05, "guest": 0.1}))
            if said.words == HALL:
                said = replace(said, misheard_by={"host": "first wa bak tha hall"})
                script.append(Said("Dan", said.at + 0.5, "great", heard_by={"host": 0.05, "guest": 0.1}))
            script.append(said)
        script.sort(key=lambda said: said.at)
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, translator = play_translating(
            script, phones, seconds=ANNS_SECONDS, bubble_dials=BubbleDials(pause=4.0), dials=SURE_WORDS_OR_DROWNED
        )

        (first, joined) = translator.guessed
        assert said_in(first.speech) == "and I … … idea a lot"
        assert said_in(joined.speech).startswith(
            "and I [lake] [tha] idea a lot so the plan for today is simple first …"
        )
        for phone in phones:
            assert (1, "first [wa] book the hall") in shown_by(played, phone)

    @pytest.mark.parametrize(
        ("delay", "fails", "nothing"),
        [(0.0, False, True), (0.0, True, False), (30.0, False, False)],
        ids=["nothing was said", "failing", "past the time limit"],
    )
    def test_a_guess_that_nothing_was_said_or_failed_or_late_leaves_each_drowned_word(
        self, delay: float, fails: bool, nothing: bool
    ) -> None:
        script = ANNS_WORDS_DROWNED_BY_BOB
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, translator = play_translating(
            script,
            phones,
            seconds=25,
            translator_delay=delay,
            translator_fails=fails,
            guesses_nothing=nothing,
            dials=SURE_WORDS_OR_DROWNED,
        )

        assert len(translator.guessed) == 1
        for phone in phones:
            assert shown_by(played, phone)[-1] == (1, "… … … hall")
            assert [text(bubble.translated) for bubble in played.shown[phone][-1].bubbles][-1] == "… … … hall"
        assert [word.text for word in played.saved[-1].words] == ["…", "…", "…", "hall"]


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

    def test_two_people_talking_at_once_on_one_phone_are_two_voices_each_keeping_their_words(self) -> None:
        # Only the Host's Phone hears, and Bob cuts in, louder, over Ann's last two words, which the speech model hears
        # as his. The Diarizer hears both talking at once.
        script = [
            Said("Ann", 1.0, "so I think we should book the hall", heard_by={"host": 0.05}),
            Said("Bob", 4.0, "no wait the hall is taken", heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=11)

        assert transcript == [(1, "so I think we should book"), (2, "no wait the hall is taken")]

    def test_a_noise_only_turn_shows_no_voice(self) -> None:
        # A door bangs between Ann's line and Bob's: the Diarizer hears a speaker, too faint for the speech model to hear
        # a word.
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("door", 3.5, "bang bang", heard_by={"host": 0.005}),
            Said("Bob", 6.0, "yes please", heard_by={"host": 0.1}),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=11)

        assert shown_by(played, "host") == [(1, "shall we start"), (2, "yes please")]
        assert [bubble.voice for bubble in played.shown["host"][-1].bubbles] == [1, 2]

    def test_a_lines_voice_never_changes_once_shown_but_by_a_join(self) -> None:
        # Ann talks beside the Host's Phone, then walks to the far end, where only the Guest's Phone hears her, unsure of
        # her voice; Bob answers beside the Host's Phone, then the Guest's hears him too. Once a turn has ended its
        # voice is fixed, so whatever voice each line is shown in, it stays in.
        script = [
            Said("Ann", 1.0, PLAN, heard_by={"host": 0.1, "guest": 0.03}),
            Said("Ann", 6.0, HALL, heard_by={"host": 0.1}),
            Said("Bob", 10.0, "and what about lunch then", heard_by={"host": 0.1}),
            Said("Ann", 14.0, TIME, heard_by={"guest": 0.1}, voice_unsure=True),
            Said("Bob", 19.0, "we could have sandwiches", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Ann", 23.0, FOOD, heard_by={"guest": 0.1}, voice_unsure=True),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=32, rooms={"guest": 0.2})

        renamed = {renamed.line.live_line for renamed in played.renamed}
        joined = {number for number, line in enumerate(played.saved) if line.live_line in renamed}
        for phone in phones:
            voices: dict[int, list[int]] = {}
            for shown in played.shown[phone]:
                for line in shown.lines:
                    if isinstance(line, LineSaved):
                        voices.setdefault(line.id, []).append(line.voice)
            assert len(voices) == len(played.saved) >= 6
            for number, shown_in in voices.items():
                assert len(set(shown_in)) == (2 if number in joined else 1)


class TestJoiningVoices:
    def test_a_person_whose_first_turns_started_two_voices_is_shown_as_one_on_every_phone_once_both_have_said_enough(
        self,
    ) -> None:
        script = ann_unsure_then_sure()

        played = play(script, at_anns_table(script), seconds=ANNS_SECONDS)

        # Her first lines, which sound unlike her, were shown in a voice of their own, and her full lines, murmured
        # over, in another.
        before = {words: voice for voice, words in shown_by(played, "host", at=36.0)}
        assert before[ANNS_UNSURE[0]] == before[ANNS_UNSURE[1]] == before[ANNS_UNSURE[2]]
        assert before[PLAN] not in {voice for words, voice in before.items() if words != PLAN}
        # Once both her voices hold 10 s of speech and sound like one person, while the smaller spoke recently, every
        # line she said shows one voice, on every Phone, its words as she said them.
        for phone in ("host", "guest"):
            hers = [(voice, words) for voice, words in shown_by(played, phone) if words not in OTHERS_WORDS]
            assert " ".join(words for _, words in hers) == " ".join([*ANNS_UNSURE, PLAN, HALL, TIME, FOOD])
            assert len({voice for voice, _ in hers}) == 1
            # Her Bubbles, read as heard, keep their words and show her one voice too.
            bubbles = [
                bubble for bubble in played.shown[phone][-1].bubbles if text(bubble.translated) not in OTHERS_WORDS
            ]
            assert " ".join(text(bubble.translated) for bubble in bubbles) == " ".join(words for _, words in hers)
            assert {bubble.voice for bubble in bubbles} == {voice for voice, _ in hers}

    def test_two_bubbles_of_a_person_split_into_two_voices_become_one_bubble_on_every_phone_retranslated_whole(
        self,
    ) -> None:
        # Ann's last unsure line, then Bob's "okay", then her full lines, murmured over, which start a voice of their
        # own: her two Bubbles lie within a Bubble pause of each other, but are two voices' until the two are joined.
        script = anns_unsure_line_then_full_lines()
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played, translator = play_translating(script, phones, seconds=ANNS_SECONDS, bubble_dials=WIDER_PAUSE)

        joined_at = played.renamed[0].at
        merged = f"{ANNS_UNSURE[2]} {PLAN} {HALL}"
        for phone, read in (("host", korean_bubble), ("guest", english_bubble)):
            before = [read(bubble) for bubble in _shown_at(played, phone, joined_at - 0.1).bubbles]
            assert ANNS_UNSURE[2] in before and any(words.startswith(PLAN) for words in before)
            after = [read(bubble) for bubble in played.shown[phone][-1].bubbles]
            assert [words for words in after if ANNS_UNSURE[2] in words or PLAN in words][0].startswith(merged)
        # The Bubble that now holds both is translated again whole, and highlighted for a moment on the Phone reading
        # its translation.
        assert any(said_in(asked.speech).startswith(merged) for asked in translator.asked)
        (bubble,) = [bubble for bubble in played.shown["host"][-1].bubbles if text(bubble.heard).startswith(merged)]
        assert text(bubble.translated) == f"[kor_Hang] {text(bubble.heard).upper()}"
        assert any(bubble.id in shown.bubbles_corrected for shown in played.shown["host"])
        # The joined voice's Saved lines read as one voice's, each word as she said it.
        voice = played.renamed[0].line.voice
        assert {renamed.line.voice for renamed in played.renamed} == {voice}
        theirs = " ".join(word.text for line in played.saved if line.voice == voice for word in line.words)
        assert theirs.startswith(" ".join([*ANNS_UNSURE, PLAN, HALL, TIME]))

    def test_a_voice_silent_for_more_than_15_s_is_not_joined(self) -> None:
        # As above, but Ann's first voice holds less speech, and her full lines start with a long one: once both voices
        # hold 10 s, the smaller, her first, has been silent for over 15 s.
        script = ann_unsure_then_sure(first_lines=2, full_lines=(f"{PLAN} {HALL} {TIME}", FOOD))

        played = play(script, at_anns_table(script), seconds=ANNS_SECONDS)

        assert not played.renamed
        for phone in ("host", "guest"):
            shown = {words: voice for voice, words in shown_by(played, phone)}
            assert shown[ANNS_UNSURE[0]] == shown[ANNS_UNSURE[1]] != shown[FOOD]

    def test_a_line_kept_partly_from_a_faint_far_phone_is_shown_and_never_lost(
        self,
    ) -> None:
        # Ann's last word, misheard by the Host's Phone, is taken from the far Phone, whose room colours her voice.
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

        assert played.closed == {"host": (), "far": ()}
        for phone in ("host", "far"):
            assert shown_by(played, phone) == [(1, PLAN)]


PLAN, HALL, TIME, FOOD = (
    "so the plan for today is simple",
    "first we book the hall",
    "then we tell everyone the time",
    "and then we bring the food",
)


def ann_unsure_then_sure(first_lines: int = 3, full_lines: tuple[str, ...] = (PLAN, HALL, TIME, FOOD)) -> list[Said]:
    """Ann's script at a table of four, each line heard by the Host's Phone and a Guest's, the Guest's fainter: her
    `first_lines` of ANNS_UNSURE, which the voiceprint is unsure of, between the others' short replies; then the others
    talk a while, so each Phone's room holds them all; and then, from 27 s, her `full_lines`, one after another, a
    second apart, murmured over, which sound so unlike her first that they start a voice of their own."""
    heard_by = {"host": 0.1, "guest": 0.05}
    unsure = [
        Said("Ann", at, words, heard_by=heard_by, voice_unsure=True)
        for at, words in list(zip((1.0, 5.0, 10.0), ANNS_UNSURE, strict=True))[:first_lines]
    ]
    others = [Said(who, at, words, heard_by=heard_by) for who, at, words in OTHERS]
    full: list[Said] = []
    for words in full_lines:
        at = full[-1].end + 1.0 if full else 27.0
        full.append(Said("Ann", at, words, heard_by=heard_by, murmured_over=0.4))
    return sorted([*unsure, *others, *full], key=lambda said: said.at)


def anns_unsure_line_then_full_lines() -> list[Said]:
    """Ann's script at a table of four, as `ann_unsure_then_sure` with her first two unsure lines, but her last unsure
    line said just before her full lines, with only Bob's "okay" between them, and her full lines murmured over a
    little more, so they start a voice of their own though she spoke a moment before."""
    heard_by = {"host": 0.1, "guest": 0.05}
    script = ann_unsure_then_sure(first_lines=2)
    return sorted(
        [
            *(said for said in script if said.at < 21.0),
            *(replace(said, murmured_over=0.45) for said in script if said.at >= 27.0),
            Said("Ann", 21.8, ANNS_UNSURE[2], heard_by=heard_by, voice_unsure=True),
            Said("Bob", 25.3, "okay", heard_by=heard_by),
        ],
        key=lambda said: said.at,
    )


# A Bubble pause wide enough that Ann's unsure line and her full lines after Bob's "okay" lie within it.
WIDER_PAUSE = BubbleDials(pause=2.5)


def korean_bubble(bubble: Bubble) -> str:
    """The words heard behind a Bubble read in Korean, translated or not yet."""
    return text((*bubble.heard, *bubble.spoken))


def english_bubble(bubble: Bubble) -> str:
    """The words of a Bubble read as heard, final or not."""
    return text((*bubble.translated, *bubble.spoken))


def _shown_at(played: PlayedTable, phone: str, at: float) -> Shown:
    """What the Phone named `phone` showed at `at` seconds on the session's clock."""
    return [shown for shown in played.shown[phone] if shown.at <= at][-1]


def at_anns_table(script: Sequence[Said]) -> dict[str, SimulatedPhone]:
    """The Host's Phone and a Guest's at Ann's table, hearing `script`."""
    return {
        "host": SimulatedPhone(sound_at(script, "host")),
        "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
    }


ANNS_UNSURE = ("yes I think so too", "mm right I agree with all that", "and I like the idea a lot")
# The others' lines at Ann's table: who, when and what.
OTHERS = (
    ("Bob", 4.0, "okay"),
    ("Cat", 9.0, "sure thing"),
    ("Dan", 14.5, "good idea"),
    ("Bob", 16.0, "lets begin"),
    ("Cat", 17.5, "go on then"),
    ("Dan", 19.5, "yes please"),
    ("Bob", 21.0, "we are ready"),
    ("Cat", 22.5, "me too"),
    ("Dan", 24.0, "great"),
    ("Bob", 25.5, "off you go"),
)
OTHERS_WORDS = {words for _, _, words in OTHERS}
# How long a session at Ann's table is played for: until all her lines are heard.
ANNS_SECONDS = 50


class TestTalkingAtOnce:
    def test_someone_talking_over_the_first_speaker_gets_a_saved_line_of_their_own_and_each_keeps_their_words(
        self,
    ) -> None:
        # Ann sits by the Host's Phone and Bob by the Guest's, and each Phone hears the other person faintly. Bob cuts
        # in while Ann is still talking. Each Phone's speech model writes the voice it hears loudest, and each word is
        # shown once, under whoever said it.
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

    def test_voices_given_different_voice_names_are_never_one_and_voices_given_one_name_are(self) -> None:
        # Ann's first lines and her full lines are two voices, Voice 1 and Voice 5, until her voices are joined whole;
        # the Host's Phone names them first.
        script = ann_unsure_then_sure()

        def named(names: tuple[tuple[float, int, str], ...]) -> list[int]:
            phones = at_anns_table(script)
            phones["host"] = replace(phones["host"], names_voices=names)
            played = play(script, phones, seconds=ANNS_SECONDS)
            return [voice for voice, words in shown_by(played, "host") if words not in OTHERS_WORDS]

        apart = named(((34.0, 1, "Ann"), (34.0, 5, "Annie")))
        together = named(((34.0, 1, "Ann"), (34.0, 5, " ann")))

        assert set(apart) == {1, 5}
        assert len(set(together)) == 1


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
        script = ann_unsure_then_sure()

        played = play(script, at_anns_table(script), ANNS_SECONDS, voices=a_group_that_named_ann())

        # Her first lines, which sound partly unlike her, and her full lines are shown in two voices, until they are
        # joined whole; then every line she said shows one voice, with her name.
        before = {words: voice for voice, words in shown_by(played, "host", at=36.0)}
        assert before[PLAN] != before[ANNS_UNSURE[0]]
        hers = [(voice, words) for voice, words in shown_by(played, "host") if words not in OTHERS_WORDS]
        assert " ".join(words for _, words in hers) == " ".join([*ANNS_UNSURE, PLAN, HALL, TIME, FOOD])
        (voice,) = {voice for voice, _ in hers}
        assert played.shown["host"][-1].names[voice] == "Ann"
        assert set(played.shown["host"][-1].names.values()) == {"Ann"}
