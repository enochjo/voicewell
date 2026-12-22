"""A session, from the outside, entered two ways. Joining and the Front desk asks enter by its startup, put together
with the Listener's fake and the stepped clock: the asks are made as the Front desk makes them, and Stand-in Phones join
as Phones join. Everything heard enters by playing a table of Simulated Phones."""

import asyncio
import dataclasses
import re
from datetime import datetime, timedelta
from collections.abc import Awaitable, Callable, Mapping, Sequence

import httpx2
import pytest
from starlette.applications import Starlette

from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.home_shelf.fake import FakeHomeShelf
from voicewell.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.phone_link import (
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Close,
    CreditsRunningLow,
    GuestsPhone,
    HostsPhone,
    SessionEnded,
    SessionLanguages,
    VoicesNotRead,
)
from voicewell.played_table import (
    Bubble,
    ClosedAs,
    Config,
    Dials,
    ClosedBySession,
    LineSaved,
    PlayedTable,
    Received,
    SimulatedPhone,
    StandInPhones,
    play_table,
    shipped_config,
)
from voicewell.renting import (
    CREDITS_LOW_ASK,
    END_ASK,
    HAIKU_USED_ASK,
    HOST_PASS_ASK,
    INVITE_ASK,
    CreditsLowAnswer,
    EndingAnswer,
    HaikuUsedAnswer,
    HostPassAnswer,
)
from voicewell.startups.session_gpu import SessionGpu, session_gpu
from voicewell.voice_files import on_the_home_shelf

# What a run of these tests reserves of the Mac's memory budget, in MB, for GlotLID and torch: its most resident memory,
# 928 MB under /usr/bin/time -l, less a bare pytest run's 42 MB.
MEMORY_MB = 890

SHARED_SECRET = "shared-secret-1"
# The name of the Group every session in these tests is held for.
GROUP_NAME = "독서 모임"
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
    speakable: frozenset[str] = ENGLISH,
    config: Config | None = None,
) -> PlayedTable:
    """A session of Stand-in Phones `phones`, the first the Host's, played for `seconds`, the Listener's fake hearing
    as `script` says and the translator's fake answering at once; each other input as its name says, or the usual."""
    played, _ = play_translating(
        script,
        phones,
        seconds,
        fails_at_beat=fails_at_beat,
        voices=voices,
        speakable=speakable,
        config=config,
    )
    return played


def play_translating(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    translator_delay: float = 0.0,
    translator_fails: bool = False,
    fails_at_beat: int | None = None,
    voices: GroupVoices | None = None,
    speakable: frozenset[str] = ENGLISH,
    config: Config | None = None,
) -> tuple[PlayedTable, FakeTranslator]:
    """A session played as `play` plays it, but the translator's fake answering `translator_delay` seconds after each
    ask, or failing each if `translator_fails`; and that fake, as the session left it."""
    listener = FakeListener(script, BUILDS, fails_at_beat=fails_at_beat)
    group = voices if voices is not None else voices_on(FakeHomeShelf(SteppedClock()), "a group")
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
            speakable,
            Dials.of(config or shipped_config()),
            translation=(config or shipped_config()).translation,
        )
    )
    return played, made[0]


def shown_by(played: PlayedTable, phone: str) -> list[tuple[int, str]]:
    """Each line the Phone named `phone` showed at the end, or when it left, its Voice and words, in the order shown."""
    return [(line.voice, text(line.words)) for line in played.shown[phone][-1].lines if isinstance(line, LineSaved)]


def the_hosts_phone_alone(
    script: Sequence[Said],
    phone: SimulatedPhone,
    seconds: float,
) -> list[tuple[int, str]]:
    """Each line shown at the end of a session played as `play` plays it, with `phone`, named "host", alone at the
    table, as the Host's Phone: its Voice and words, in the order shown."""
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
    """Everything the Host's Phone showed, in turn, from when it was let in: each Saved line as its Voice and words,
    and the Live line as "live", its final words, then those that may still change."""
    return [
        [
            (line.voice, text(line.words))
            if isinstance(line, LineSaved)
            else ("live", text(line.final), text(line.provisional))
            for line in shown.lines
        ]
        for shown in played.shown["host"]
    ]


def reader_showings(played: PlayedTable, phone: str) -> list[list[str]]:
    """Every Bubble the Phone named `phone` showed, in turn, from when it was let in, as a reader in translation sees
    it: its translated words, then "• • •" while it shows the Speaking cue; only changes to its Bubbles count."""
    showings = [
        [
            " ".join(filter(None, (text(bubble.translated), "• • •" if bubble.speaking else "")))
            for bubble in shown.bubbles
        ]
        for shown in played.shown[phone]
    ]
    return [showing for before, showing in zip([None, *showings], showings, strict=False) if showing != before]


def asked_about(played: PlayedTable) -> list[str]:
    """The words of each Translation request, in the order asked, as the Translation lane says them."""
    return [
        moment.explanation.split('"')[1]
        for moment in played.trace
        if moment.lane == "Translation" and moment.label == "requested"
    ]


def text(words: Sequence[str]) -> str:
    """`words` as one line of text, each followed by one space but the last."""
    return " ".join(words)


def voices_on(shelf: FakeHomeShelf, group: str, clock: SteppedClock | None = None) -> GroupVoices:
    """The Enrolled voices of the Group whose permanent id is `group`, kept on `shelf` as the Front desk keeps them, a
    failed save tried again after a wait on `clock`, or at once unless given."""
    return GroupVoices.kept_in(on_the_home_shelf(shelf, group), clock or SteppedClock())


def a_session(clock: SteppedClock, stop_at: datetime | None = None, config: Config | None = None) -> SessionGpu:
    """A session as its startup puts it together, on `clock`, hearing nothing through the Listener's fake, its GPU
    stopped by RunPod at `stop_at`, or a while off, playing `config`, or the shipped Config."""
    return session_gpu(
        SHARED_SECRET,
        FakeListener([], BUILDS),
        clock,
        voices_on(FakeHomeShelf(SteppedClock()), "a group"),
        GROUP_NAME,
        FakeTranslator(clock, delay=0),
        stop_at or a_while_off(clock),
        config or shipped_config(),
    )


def a_while_off(clock: SteppedClock) -> datetime:
    """A time long after `clock`'s now, past any test's end."""
    return clock.now() + timedelta(days=1)


class TestJoining:
    def test_the_hosts_phone_and_the_front_desk_are_told_the_invite_and_a_guests_phone_that_arrives_with_it_is_let_in_each_told_the_groups_name(
        self,
    ) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            session = a_session(clock).web_interface
            async with StandInPhones(session, clock, clock.now()) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                assert isinstance(hosts_phone.told, HostsPhone)
                assert hosts_phone.told == HostsPhone(hosts_phone.told.invite, hosts_phone.told.audio_path, GROUP_NAME)
                front_desks = await INVITE_ASK.make(
                    "https://session.voicewell.test", SHARED_SECRET, httpx2.ASGITransport(app=session)
                )
                assert front_desks is not None
                assert front_desks.invite == hosts_phone.told.invite

                guests_phone = await phones.arrive(ArrivalWithInvite(hosts_phone.told.invite))
                assert guests_phone.told == GuestsPhone(guests_phone.told.audio_path, GROUP_NAME)

        asyncio.run(joining())

    def test_a_phone_without_this_sessions_invite_or_a_host_pass_it_gave_is_refused(self) -> None:
        async def joining() -> None:
            clock = SteppedClock()
            earlier = a_session(clock).web_interface
            async with StandInPhones(earlier, clock, clock.now()) as phones:
                earlier_host = await phones.arrive(ArrivalWithHostPass(await a_host_pass(earlier)))
                assert isinstance(earlier_host.told, HostsPhone)
                earlier_invite = earlier_host.told.invite
            session = a_session(clock).web_interface
            async with StandInPhones(session, clock, clock.now()) as phones:
                assert await closed_with(phones, ArrivalWithInvite(earlier_invite)) is Close.NOT_LET_IN
                assert await closed_with(phones, ArrivalWithHostPass("a-made-up-host-pass")) is Close.NOT_LET_IN

        asyncio.run(joining())


# Ann, then Bob, on one Phone.
TWO_TURNS = [
    Said("Ann", 1.0, "shall we start with the hall", heard_by={"host": 0.1}),
    Said("Bob", 6.0, "yes it is booked", heard_by={"host": 0.1}),
]


class TestTheTranscript:
    def test_a_phones_spoken_words_are_saved_lines_each_credited_to_a_voice_per_person(self) -> None:
        # Ann and Bob take turns on one Phone.
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1}),
            Said("Bob", 10.0, "it is booked", heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=15)

        assert transcript == [(1, "shall we start"), (2, "yes please"), (1, "first the hall"), (2, "it is booked")]

    def test_one_person_heard_for_minutes_with_short_scraps_shows_as_one_voice(self) -> None:
        # Ann talks for three minutes by the Host's Phone: long lines, and between them a word or two the voiceprint is
        # unsure of.
        script: list[Said] = []
        while not script or script[-1].end < 180:
            at = script[-1].end + 1.5 if script else 1.0
            if len(script) % 3 == 2:
                script.append(
                    Said(
                        "Ann",
                        at,
                        ["yes", "right", "okay then"][len(script) % 9 // 3],
                        heard_by={"host": 0.1},
                        voice_unsure=True,
                    )
                )
            else:
                script.append(Said("Ann", at, "and so we go on with the plan for the day", heard_by={"host": 0.1}))

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), script[-1].end + 6)

        assert {voice for voice, _ in transcript} == {1}
        assert len(transcript) == len(script)

    def test_two_people_talking_at_once_on_one_phone_are_two_voices(self) -> None:
        # Bob starts talking while Ann is still talking, and goes on after she stops; then each talks alone.
        at_once_first = [
            Said("Ann", 1.0, "shall we start with the hall and the food", heard_by={"host": 0.1}),
            Said("Bob", 3.0, "yes and then the music for the night", heard_by={"host": 0.1}),
            Said("Ann", 9.0, "first the hall", heard_by={"host": 0.1}),
            Said("Bob", 12.0, "it is booked", heard_by={"host": 0.1}),
        ]
        # Bob sounds like Ann, so is first shown as her; later he talks while she is still talking.
        alike_until_at_once = [
            Said("Ann", 1.0, "shall we start with the hall", heard_by={"host": 0.1}),
            Said("Bob", 5.0, "yes it is booked", heard_by={"host": 0.1}, sounds_like="Ann"),
            Said("Ann", 9.0, "and then the food for the night", heard_by={"host": 0.1}),
            Said("Bob", 11.0, "the music comes at nine on friday", heard_by={"host": 0.1}, sounds_like="Ann"),
            Said("Ann", 18.0, "good", heard_by={"host": 0.1}),
        ]

        for script in [at_once_first, alike_until_at_once]:
            transcript = the_hosts_phone_alone(
                script, SimulatedPhone(sound_at(script, "host")), seconds=script[-1].end + 6
            )

            voices = {said.speaker: {voice for voice, words in transcript if words in said.words} for said in script}
            assert len(voices["Ann"]) == len(voices["Bob"]) == 1
            assert voices["Ann"] != voices["Bob"]

    def test_one_person_heard_by_two_phones_is_one_voice(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Ann", 4.0, "yes", heard_by={"host": 0.1, "guest": 0.05}, voice_unsure=True),
            Said("Ann", 6.0, "shall we start with the hall", heard_by={"host": 0.05, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=14)

        assert {name: {voice for voice, _ in shown_by(played, name)} for name in phones} == {
            "host": {1},
            "guest": {1},
        }

    def test_a_person_who_moves_from_one_phones_hearing_to_anothers_stays_one_voice(self) -> None:
        # Bob, between the Phones, opens so both hear him; Ann talks by the Host's Phone, which alone hears her, then
        # walks over to the Guest's, which alone hears her from then on.
        by_the_host = {"host": 0.1}
        by_the_guest = {"guest": 0.1}
        script = [
            Said("Bob", 1.0, "over to you then", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 4.0, "good morning everyone", heard_by=by_the_host),
            Said("Ann", 7.0, "let me get the plans", heard_by=by_the_host),
            Said("Ann", 12.0, "here they are", heard_by=by_the_guest),
            Said("Ann", 15.0, "the hall is on the left", heard_by=by_the_guest),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=23)

        assert shown_by(played, "host") == [(1 if said.speaker == "Bob" else 2, said.words) for said in script]

    def test_a_person_given_a_second_local_speaker_partway_through_stays_one_voice_on_every_phone(self) -> None:
        # Ann talks by the Host's Phone; partway through, its Diarizer hears her as a second Local speaker, whose first
        # word sounds like nobody heard yet, as a short stretch's voiceprint can.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Ann", 4.0, "shall we start with the hall", heard_by={"host": 0.1}),
            Said("Ann", 9.0, "right", heard_by={"host": 0.1}, heard_as="Ann again", sounds_like="Zed"),
            Said(
                "Ann",
                11.0,
                "the hall is booked for the friday night",
                heard_by={"host": 0.1},
                heard_as="Ann again",
            ),
            Said("Ann", 17.0, "and the food comes at noon", heard_by={"host": 0.1}, heard_as="Ann again"),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=25)

        for name in phones:
            assert shown_by(played, name) == [(1, said.words) for said in script]
            assert {bubble.voice for bubble in played.shown[name][-1].bubbles} == {1}

    def test_a_local_speaker_that_moves_to_another_voice_takes_its_earlier_lines_and_bubbles_on_every_phone(
        self,
    ) -> None:
        # Bob, between the Phones, opens so both hear him; Ann talks by the Host's, then by the Guest's, which alone
        # hears her, and her first word there sounds like Bob, as a short stretch's voiceprint can, so shows as his.
        by_the_host = {"host": 0.1}
        by_the_guest = {"guest": 0.1}
        script = [
            Said("Bob", 1.0, "morning shall we start", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 4.0, "good morning everyone", heard_by=by_the_host),
            Said("Ann", 8.0, "yes let us begin with the hall", heard_by=by_the_host),
            Said("Bob", 13.0, "the hall is booked for friday", heard_by=by_the_host),
            Said("Ann", 18.0, "right", heard_by=by_the_guest, sounds_like="Bob"),
            Said("Ann", 24.0, "and the food is coming from the place on the corner", heard_by=by_the_guest),
            Said("Ann", 31.0, "they bring it at noon on the day", heard_by=by_the_guest),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=39)

        for name in phones:
            assert shown_by(played, name) == [(1 if said.speaker == "Bob" else 2, said.words) for said in script]
            for bubble in played.shown[name][-1].bubbles:
                heard = text(bubble.translated)
                assert bubble.voice == (
                    1 if heard in {"morning shall we start", "the hall is booked for friday"} else 2
                )
        # "right" was shown as Bob's before it moved.
        assert any((1, "right") in showing for showing in showings(played))

    def test_the_trace_says_each_move_of_a_local_speaker_and_each_merge_it_makes_and_when(self) -> None:
        # Ann's second Local speaker on the Host's Phone first sounds like nobody heard yet, so is a Voice of its own,
        # then moves into hers, leaving its Voice with nobody, so merged into hers.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1}),
            Said("Ann", 4.0, "shall we start with the hall", heard_by={"host": 0.1}),
            Said("Ann", 9.0, "right", heard_by={"host": 0.1}, heard_as="Ann again", sounds_like="Zed"),
            Said(
                "Ann",
                11.0,
                "the hall is booked for the friday night",
                heard_by={"host": 0.1},
                heard_as="Ann again",
            ),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=18)

        said = [moment for moment in played.trace if moment.lane == "Who said it"]
        moved = [moment for moment in said if moment.label.startswith("Local speaker 1 moved")]
        merged = [moment for moment in said if moment.label == "voices merged"]
        assert len(moved) == len(merged) == 1
        assert 9.0 < moved[0].at == merged[0].at < 18.0
        assert "merged into Voice 1" in merged[0].explanation

    def test_a_word_heard_with_no_diarizer_mark_near_it_is_shown_under_a_voice(self) -> None:
        # Ann opens with "right then", which the Diarizer misses, over a second before any speech it marks.
        script = [
            Said("Ann", 1.0, "right then", heard_by={"host": 0.1}, marked=False),
            Said("Ann", 4.0, "shall we start", heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=9)

        assert transcript == [(1, "right then"), (1, "shall we start")]

    def test_a_word_heard_by_a_later_grid_run_after_an_earlier_one_covered_its_moment_is_shown(self) -> None:
        # Ann's "the", loud by the Host's Phone, runs into "hall", which both hear: the Grid run at 6 s hears "the" over
        # "hall", so "all"; the one at 8 s hears "hall" alone, as the Guest's Phone does in both.
        script = [
            Said("Ann", 1.0, "good morning", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 3.65, "the", heard_by={"host": 0.2}),
            Said("Ann", 4.0, "hall", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=12)

        assert shown_by(played, "host") == [(1, "good morning"), (1, "the hall")]

    def test_partial_words_show_before_their_line_is_saved(self) -> None:
        played = play(TWO_TURNS, {"host": SimulatedPhone(sound_at(TWO_TURNS, "host"))}, seconds=13)

        shown = showings(played)
        assert shown_by(played, "host") == [(1, "shall we start with the hall"), (2, "yes it is booked")]
        for saved in shown_by(played, "host"):
            at = next(n for n, showing in enumerate(shown) if saved in showing)
            # Before it is saved, its Live line shows some of its words that may still change.
            assert any(
                line[0] == "live" and line[2] and saved[1].startswith(f"{line[1]} {line[2]}".strip())
                for showing in shown[:at]
                for line in showing
            )

    def test_a_saved_line_never_changes(self) -> None:
        played = play(TWO_TURNS, {"host": SimulatedPhone(sound_at(TWO_TURNS, "host"))}, seconds=13)

        shown = showings(played)
        for saved in shown_by(played, "host"):
            at = next(n for n, showing in enumerate(shown) if saved in showing)
            assert all(saved in showing for showing in shown[at:])

    def test_a_word_heard_on_every_phone_with_a_sure_top_guess_is_shown(self) -> None:
        script = [Said("Ann", 1.0, "good morning", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest")),
        }

        played = play(script, phones, seconds=8)

        assert shown_by(played, "host") == [(1, "good morning")]

    def test_the_last_words_of_a_recording_are_in_a_saved_line(self) -> None:
        # Ann talks until moments before a Phone that alone hears her last words leaves: the Guest's, while the Host's
        # stays; or the Host's, as both leave at once. A reader's Phone, which never records, stays.
        for last_heard_by, leaving in [("guest", ("guest",)), ("host", ("host", "guest"))]:
            script = [
                Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1, "guest": 0.1}),
                Said("Ann", 4.3, "shall we start", heard_by={last_heard_by: 0.1}),
            ]
            phones = {
                name: SimulatedPhone(sound_at(script, name), leaves_at=7.0 if name in leaving else None)
                for name in ("host", "guest")
            }
            phones["reader"] = SimulatedPhone(sound_at([], "reader"), taps_at_own_clock=60.0)

            played = play(script, phones, seconds=12)

            assert shown_by(played, "reader")[-1] == (1, "shall we start")

    def test_a_word_heard_while_its_phone_had_no_diarizer_speaker_is_shown_under_a_voice(self) -> None:
        # Ann opens with "right then", which the Diarizer misses, long before any speech it marks on her Phone.
        script = [
            Said("Ann", 1.0, "right then", heard_by={"host": 0.1}, marked=False),
            Said("Ann", 16.0, "shall we start", heard_by={"host": 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(sound_at(script, "host")), seconds=21)

        assert transcript == [(1, "right then"), (1, "shall we start")]

    def test_the_trace_says_which_local_speaker_each_shown_word_went_to(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
            Said("Ann", 7.0, "right then", heard_by={"host": 0.1}, marked=False),
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=12)

        went = {
            moment.label.split('"')[1]: moment
            for moment in played.trace
            if moment.lane == "Who said it" and moment.label.startswith('"')
        }
        # Ann is the Phone's first Local speaker, Bob its second; Bob was the last heard before Ann's unmarked words.
        assert {word: int(re.findall(r"\d+", moment.label)[-1]) for word, moment in went.items()} == {
            "shall": 0,
            "we": 0,
            "start": 0,
            "yes": 1,
            "please": 1,
            "right": 1,
            "then": 1,
        }
        assert {moment.phone for moment in went.values()} == {"host"}
        # A marked word went by the Diarizer's chance over it, which the Trace gives; an unmarked one by none.
        assert {word for word, moment in went.items() if re.search(r"\d+%", moment.explanation)} == {
            "shall",
            "we",
            "start",
            "yes",
            "please",
        }

    def test_the_trace_gives_each_final_spots_candidates_and_their_chances_the_one_shown_likeliest(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest")),
        }

        played = play(script, phones, seconds=10)

        weighed = [moment.weighed for moment in played.trace if moment.weighed is not None]
        # Each spot shows its likeliest candidate, among them nothing said here, None, their chances adding up to 1.
        shown = [spot.candidates[0].word for spot in weighed if spot.candidates[0].word is not None]
        assert shown == ["shall", "we", "start", "yes", "please"]
        for spot in weighed:
            chances = [candidate.chance for candidate in spot.candidates]
            assert chances == sorted(chances, reverse=True)
            assert sum(chances) == pytest.approx(1)
            assert None in [candidate.word for candidate in spot.candidates]
            assert spot.start < spot.end

    def test_the_trace_says_once_which_voice_each_phones_local_speakers_joined_and_when(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=12)

        joined = [
            moment
            for moment in played.trace
            if moment.lane == "Who said it" and moment.label.startswith("Local speaker") and "joined" in moment.label
        ]
        # Ann and Bob on each Phone, each once, Ann before Bob, as she spoke first; each a new voice on one Phone, and
        # joining that voice on the other.
        assert sorted((moment.phone or "") for moment in joined) == ["guest", "guest", "host", "host"]
        for phone in phones:
            hers, his = [moment for moment in joined if moment.phone == phone]
            assert hers.at < his.at
        assert sum("joined a new voice" in moment.label for moment in joined) == 2

    def test_a_local_speaker_that_changes_person_partway_is_flagged_in_the_trace_and_shown_as_before(self) -> None:
        # Ann and Bob take turns by the Host's Phone for a while; then the Diarizer hears Bob as Ann's Local speaker.
        script = [
            Said("Ann" if number % 2 == 0 else "Bob", 1.0 + 5 * number, "shall we go over the plan", {"host": 0.1})
            for number in range(8)
        ] + [
            Said("Bob", 41.0 + 5 * number, "the food is on its way now", {"host": 0.1}, heard_as="Ann")
            for number in range(6)
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=script[-1].end + 6)

        # Bob's later lines stay with Ann's, as her Local speaker's: the flag splits nothing. Her Local speaker, by now
        # mostly Bob's speech, may move whole to the Voice it sounds most like, as any Local speaker may.
        shown = shown_by(played, "host")
        assert [words for _, words in shown] == [said.words for said in script]
        assert (
            len(
                {
                    voice
                    for (voice, _), said in zip(shown, script, strict=True)
                    if said.speaker == "Ann" or said.heard_as
                }
            )
            == 1
        )
        flags = [moment for moment in played.trace if moment.drift is not None]
        assert [moment.phone for moment in flags] == ["host"]
        assert flags[0].at > 41.0

    def test_the_trace_flags_no_drift_while_each_local_speaker_is_one_person(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start with the hall", heard_by={"host": 0.1}),
            Said("Bob", 5.0, "yes the hall is booked", heard_by={"host": 0.1}),
            Said("Ann", 9.0, "and then the food for the night", heard_by={"host": 0.1}),
            Said("Ann", 14.0, "yes", heard_by={"host": 0.1}, voice_unsure=True),
        ] + [
            Said("Ann" if number % 2 == 0 else "Bob", 16.0 + 5 * number, "the food is on its way", {"host": 0.1})
            for number in range(10)
        ]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=script[-1].end + 6)

        assert [moment for moment in played.trace if moment.drift is not None] == []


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


def reading_in(script: Sequence[Said], reads: Mapping[str, str]) -> dict[str, SimulatedPhone]:
    """A Phone for each of `reads`, by name, the first the Host's, hearing `script` and reading in its Target language
    there; each Guest's clock a little off, as a real one's is."""
    return {
        name: SimulatedPhone(sound_at(script, name), reads_in=language)
        if number == 0
        else SimulatedPhone(sound_at(script, name), clock_offset=0.1 * number, stamps_late_by=0.1, reads_in=language)
        for number, (name, language) in enumerate(reads.items())
    }


def beside_a_listener(phones: Mapping[str, SimulatedPhone]) -> dict[str, SimulatedPhone]:
    """`phones` with a Guest's Phone that hears none of the script but says it speaks English, so that is a Source
    language and their readers have it translated."""
    listener = SimulatedPhone(sound_at([], "listener"), clock_offset=0.1, stamps_late_by=0.1, reads_in="eng_Latn")
    return {**phones, "listener": listener}


def last_bubbles_sent(played: PlayedTable, phone: str) -> list[tuple[str, bool]]:
    """Each Bubble the Phone named `phone` was last sent, by id, as its words and whether it was marked not
    translated."""
    sent = {
        received.message.id: received.message
        for received in played.received[phone]
        if isinstance(received.message, Bubble)
    }
    return [(text(bubble.translated + bubble.spoken), bubble.not_translated) for bubble in sent.values()]


def last_bubbles(played: PlayedTable, phone: str) -> list[str]:
    """Each Bubble the Phone named `phone` showed last, as `reader_showings` gives it."""
    return reader_showings(played, phone)[-1]


class TestTargetLanguages:
    def test_each_reader_sees_their_own_language_as_heard_and_the_other_source_language_translated(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Minji", 5.0, "안녕하세요 여러분 반갑습니다.", heard_by={"host": 0.05, "guest": 0.1}),
        ]
        phones = reading_in(script, {"host": "eng_Latn", "guest": "kor_Hang"})

        played, translator = play_translating(script, phones, seconds=12, speakable=frozenset({"eng_Latn", "kor_Hang"}))

        assert last_bubbles(played, "host") == ["good morning everyone.", "[eng_Latn] 안녕하세요 여러분 반갑습니다."]
        assert last_bubbles(played, "guest") == ["[kor_Hang] GOOD MORNING EVERYONE.", "안녕하세요 여러분 반갑습니다."]
        # Each Translation request names its Source language and its Target language.
        assert {(request.source_language, request.target_language) for request in translator.requests} == {
            ("kor_Hang", "eng_Latn"),
            ("eng_Latn", "kor_Hang"),
        }

    def test_speech_in_a_language_no_phone_speaks_is_shown_as_heard_to_every_reader_marked_not_translated(self) -> None:
        script = [
            Said("Minji", 1.0, "안녕하세요 여러분.", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Ann", 5.0, "good morning everyone.", heard_by={"host": 0.05, "guest": 0.1}),
        ]
        phones = reading_in(script, {"host": "kor_Hang", "guest": "zho_Hans"})

        played, translator = play_translating(script, phones, seconds=12, speakable=frozenset({"kor_Hang", "zho_Hans"}))

        assert last_bubbles(played, "host") == ["안녕하세요 여러분.", "good morning everyone."]
        assert last_bubbles(played, "guest") == ["[zho_Hans] 안녕하세요 여러분.", "good morning everyone."]
        assert [text(request.speech) for request in translator.requests] == ["안녕하세요 여러분."]
        # What the Phones are sent marks Ann's Bubble, and only hers, not translated.
        assert last_bubbles_sent(played, "host") == [("안녕하세요 여러분.", False), ("good morning everyone.", True)]
        assert last_bubbles_sent(played, "guest") == [
            ("[zho_Hans] 안녕하세요 여러분.", False),
            ("good morning everyone.", True),
        ]


KOREAN_AND_ENGLISH = frozenset({"eng_Latn", "kor_Hang"})


class TestSourceLanguagesFollowEachPhone:
    def test_changing_my_language_mid_session_changes_the_source_languages_from_then_on_keeping_bubbles_shown(
        self,
    ) -> None:
        # Both Phones speak English until the Guest's chooses 한국어 as My language at 7 s.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1, "guest": 0.05}),
            Said("Minji", 9.0, "안녕하세요 여러분.", heard_by={"host": 0.05, "guest": 0.1}),
            Said("Ann", 13.0, "shall we begin.", heard_by={"host": 0.1, "guest": 0.05}),
        ]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn"),
            "guest": SimulatedPhone(
                sound_at(script, "guest"),
                clock_offset=0.1,
                stamps_late_by=0.1,
                reads_in="eng_Latn",
                speaks_from=((7.0, "kor_Hang"),),
            ),
        }

        played, translator = play_translating(script, phones, seconds=19, speakable=KOREAN_AND_ENGLISH)

        assert source_languages_told(played, "host") == [
            ((), 1),
            (("eng_Latn",), 1),
            # The Guest's Phone is let in, then says it speaks English.
            (("eng_Latn",), 2),
            (("eng_Latn",), 2),
            (("eng_Latn", "kor_Hang"), 2),
        ]
        assert last_bubbles(played, "host") == [
            "good morning everyone.",
            "[eng_Latn] 안녕하세요 여러분.",
            "shall we begin.",
        ]
        # The Guest's Phone reads in Korean from then on: Ann's Bubble it showed before stays as it was, and only speech
        # after its change follows Korean.
        assert last_bubbles(played, "guest") == [
            "good morning everyone.",
            "안녕하세요 여러분.",
            "[kor_Hang] SHALL WE BEGIN.",
        ]
        assert {(text(request.speech), request.target_language) for request in translator.requests} == {
            ("안녕하세요 여러분.", "eng_Latn"),
            ("shall we begin.", "kor_Hang"),
        }


class TestRejoining:
    def test_a_phone_let_in_again_is_sent_every_bubble_said_before_and_while_it_was_away_then_that_it_is_here(
        self,
    ) -> None:
        # The Guest's Phone, the only one reading Korean, drops at 4 s and is back at 12 s.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Ann", 5.0, "shall we begin.", heard_by={"host": 0.1}),
        ]
        guest = SimulatedPhone(sound_at([], "guest"), clock_offset=0.1, stamps_late_by=0.1, reads_in="kor_Hang")
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn"),
            "guest": dataclasses.replace(guest, leaves_at=4.0),
            "guest again": dataclasses.replace(guest, arrives_at=12.0, taps_at_own_clock=12.5),
        }

        played = play(script, phones, seconds=13, speakable=KOREAN_AND_ENGLISH)

        again = [received.message for received in played.received["guest again"]]
        here = SessionLanguages(("eng_Latn", "kor_Hang"), 2, "joined", "kor_Hang", True)
        before_here = [message for message in again[: again.index(here)] if isinstance(message, Bubble)]
        assert [text(bubble.translated) for bubble in before_here] == [
            "[kor_Hang] GOOD MORNING EVERYONE.",
            "[kor_Hang] SHALL WE BEGIN.",
        ]

    def test_speech_a_phone_showed_in_one_language_is_the_same_bubble_when_sent_in_another(self) -> None:
        # The Guest's Phone reads English, changes to Korean at 7 s, which the Host's reads, then drops and is back.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Ann", 5.0, "shall we begin.", heard_by={"host": 0.1}),
        ]
        guest = SimulatedPhone(sound_at([], "guest"), clock_offset=0.1, stamps_late_by=0.1)
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang"),
            "guest": dataclasses.replace(guest, speaks_from=((7.5, "kor_Hang"),), leaves_at=9.0),
            "guest again": dataclasses.replace(guest, reads_in="kor_Hang", arrives_at=12.0, taps_at_own_clock=12.5),
        }

        played = play(script, phones, seconds=13, speakable=KOREAN_AND_ENGLISH)

        # So its page, showing each Bubble once by its id, shows neither twice.
        sent = [*played.received["guest"], *played.received["guest again"]]
        shown = {received.message.id: received.message for received in sent if isinstance(received.message, Bubble)}
        assert [text(bubble.translated) for bubble in shown.values()] == [
            "[kor_Hang] GOOD MORNING EVERYONE.",
            "[kor_Hang] SHALL WE BEGIN.",
        ]

    def test_a_minute_after_the_last_phone_reading_a_language_leaves_nothing_more_is_translated_into_it(self) -> None:
        # One Guest's Phone reading Korean leaves at 4 s; another reads it from 30 s to 40 s, so its minute runs to 100 s.
        script = [
            Said("Ann", at, words, heard_by={"host": 0.1})
            for at, words in ((1.0, "one."), (50.0, "two."), (70.0, "three."), (94.0, "four."), (102.0, "five."))
        ]
        guest = SimulatedPhone(sound_at([], "guest"), clock_offset=0.1, stamps_late_by=0.1, reads_in="kor_Hang")
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn"),
            "guest": dataclasses.replace(guest, leaves_at=4.0),
            "guest again": dataclasses.replace(guest, arrives_at=30.0, taps_at_own_clock=30.5, leaves_at=40.0),
        }

        _, translator = play_translating(script, phones, seconds=106, speakable=KOREAN_AND_ENGLISH)

        assert [text(request.speech) for request in translator.requests] == ["one.", "two.", "three.", "four."]

    def test_a_phone_back_within_a_minute_misses_nothing_though_another_read_its_language_for_a_moment_meanwhile(
        self,
    ) -> None:
        # The Guest's Phone, the only one reading Korean, leaves at 4 s and is back at 30 s. A new Phone chooses Korean
        # at 8 s, then English at 11 s.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said("Ann", 15.0, "shall we begin.", heard_by={"host": 0.1}),
        ]
        guest = SimulatedPhone(sound_at([], "guest"), clock_offset=0.1, stamps_late_by=0.1, reads_in="kor_Hang")
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn"),
            "guest": dataclasses.replace(guest, leaves_at=4.0),
            "newcomer": dataclasses.replace(
                guest, arrives_at=8.0, taps_at_own_clock=8.5, speaks_from=((11.0, "eng_Latn"),)
            ),
            "guest again": dataclasses.replace(guest, arrives_at=30.0, taps_at_own_clock=30.5),
        }

        played = play(script, phones, seconds=32, speakable=KOREAN_AND_ENGLISH)

        assert last_bubbles(played, "guest again") == [
            "[kor_Hang] GOOD MORNING EVERYONE.",
            "[kor_Hang] SHALL WE BEGIN.",
        ]

    def test_a_phone_back_after_more_than_a_minute_keeps_every_bubble_it_had_and_gets_what_is_said_from_then_on(
        self,
    ) -> None:
        # The Guest's Phone, the only one reading Korean, leaves at 4 s and is back at 90 s. Ann is still talking as its
        # minute ends, at 64 s.
        script = [
            Said("Ann", 1.0, "good morning everyone.", heard_by={"host": 0.1}),
            Said(
                "Ann",
                57.0,
                "we begin. then we go on talking for a while with no pause for breath at all.",
                heard_by={"host": 0.1},
            ),
            Said("Ann", 75.0, "nobody reads this.", heard_by={"host": 0.1}),
            Said("Ann", 95.0, "welcome back.", heard_by={"host": 0.1}),
        ]
        guest = SimulatedPhone(sound_at([], "guest"), clock_offset=0.1, stamps_late_by=0.1, reads_in="kor_Hang")
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), reads_in="eng_Latn"),
            "guest": dataclasses.replace(guest, leaves_at=4.0),
            "guest again": dataclasses.replace(guest, arrives_at=90.0, taps_at_own_clock=90.5),
        }

        played, translator = play_translating(script, phones, seconds=100, speakable=KOREAN_AND_ENGLISH)

        # None shows as still being translated.
        assert last_bubbles(played, "guest again") == [
            "[kor_Hang] GOOD MORNING EVERYONE.",
            "[kor_Hang] WE BEGIN.",
            "[kor_Hang] WELCOME BACK.",
        ]
        assert [text(request.speech) for request in translator.requests] == [
            "good morning everyone.",
            "we begin.",
            "welcome back.",
        ]

    def test_a_phone_let_in_once_the_session_has_ended_is_told_so(self) -> None:
        async def running() -> list[object]:
            clock = SteppedClock.moved_only_by_steps()
            session = a_session(clock)
            ended = asyncio.ensure_future(session.ended())
            async with StandInPhones(session.web_interface, clock, clock.now()) as phones:
                host = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session.web_interface)))
                assert isinstance(host.told, HostsPhone)
                await END_ASK.make(
                    "https://session.voicewell.test", SHARED_SECRET, httpx2.ASGITransport(app=session.web_interface)
                )
                await ended
                back = await phones.arrive(ArrivalWithInvite(host.told.invite))
                await clock.step(0)
                return told(back.received)

        assert asyncio.run(running())[-1] == SessionEnded()


def source_languages_told(played: PlayedTable, phone: str) -> list[tuple[tuple[str, ...], int]]:
    """Each time the Phone named `phone` was told the session's Source languages, in order: them, and how many Phones
    were here."""
    return [
        (received.message.spoken, received.message.here)
        for received in played.received[phone]
        if isinstance(received.message, SessionLanguages)
    ]


class TestSlowTranslations:
    @pytest.mark.parametrize(("delay", "fails"), [(30.0, False), (0.0, True)], ids=["past the time limit", "failing"])
    def test_a_translation_past_the_time_limit_or_failed_shows_nothing_and_is_given_up_unretried(
        self, delay: float, fails: bool
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]

        played, _ = play_translating(
            script,
            beside_a_listener({"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")}),
            seconds=12,
            translator_delay=delay,
            translator_fails=fails,
        )

        # Nothing half-done ever shows: the Speaking cue, until her Bubble's one ask, once it is done, gives no answer.
        assert reader_showings(played, "host") == [[], ["• • •"], [""]]
        assert asked_about(played) == ["good morning everyone"]
        said = [moment.label for moment in played.trace if moment.lane == "Translation" and not moment.bubble_language]
        assert said == ["requested", "no answer"]

    def test_a_session_gives_up_a_translation_at_the_time_limit_of_the_config_it_plays(self) -> None:
        # Haiku takes 3 s: within the shipped Config's time limit, past one of 2 s.
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]
        shipped = shipped_config()
        impatient = dataclasses.replace(
            shipped, translation=dataclasses.replace(shipped.translation, time_limit_seconds=2.0)
        )

        shown = {
            name: reader_showings(
                play_translating(
                    script,
                    beside_a_listener({"host": SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")}),
                    seconds=12,
                    translator_delay=3.0,
                    config=config,
                )[0],
                "host",
            )[-1]
            for name, config in (("shipped", None), ("impatient", impatient))
        }

        assert shown == {"shipped": ["[kor_Hang] GOOD MORNING EVERYONE"], "impatient": [""]}


PLAN, HALL, TIME, FOOD = (
    "so the plan for today is simple",
    "first we book the hall",
    "then we tell everyone the time",
    "and then we bring the food",
)


def at_anns_table(script: Sequence[Said]) -> dict[str, SimulatedPhone]:
    """The Host's Phone and a Guest's at Ann's table, hearing `script`."""
    return {
        "host": SimulatedPhone(sound_at(script, "host")),
        "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
    }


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


class TestNamingVoices:
    def test_a_voice_a_guest_names_shows_its_name_on_every_phone_and_is_kept_for_the_group_at_once(self) -> None:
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

        played = play(script, phones, seconds=16, fails_at_beat=5, voices=voices_on(shelf, "our group"))

        assert {name: played.shown[name][-1].names for name in phones} == {"host": {1: "Ann"}, "guest": {1: "Ann"}}
        assert names_enrolled(shelf) == ["Ann"]

    def test_renaming_a_voice_leaves_one_enrolled_voice_under_the_new_name(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
        ]
        # Ann's name is mistyped, then put right.
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((8.0, 1, "Anm"), (10.0, 1, "Ann")))
        shelf = FakeHomeShelf(SteppedClock())

        play(script, {"host": phone}, seconds=14, voices=voices_on(shelf, "our group"))

        assert names_enrolled(shelf) == ["Ann"]

    def test_naming_two_voices_the_same_merges_them_on_every_phone(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={"host": 0.1, "guest": 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={"host": 0.1, "guest": 0.1}),
        ]
        # The Guest's Phone gives both Voices one name, as if they were one person split in two.
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(
                sound_at(script, "guest"),
                clock_offset=0.1,
                stamps_late_by=0.1,
                names_voices=((10.0, 1, "Sam"), (11.0, 2, "Sam")),
            ),
        }

        played = play(script, phones, seconds=15)

        for name in phones:
            shown = shown_by(played, name)
            assert [words for _, words in shown] == [said.words for said in script]
            assert len({voice for voice, _ in shown}) == 1
            assert played.shown[name][-1].names == {shown[0][0]: "Sam"}

    def test_when_the_groups_voices_cant_be_read_the_session_runs_and_the_host_is_told(self) -> None:
        shelf = FakeHomeShelf(SteppedClock())
        shelf.unreachable = True
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), names_voices=((5.0, 1, "Ann"),)),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }

        played = play(script, phones, seconds=8, voices=voices_on(shelf, "our group"))

        told = {name: [each.message for each in played.received[name]] for name in phones}
        assert VoicesNotRead() in told["host"]
        assert VoicesNotRead() not in told["guest"]
        assert {name: played.shown[name][-1].names for name in phones} == {"host": {1: "Ann"}, "guest": {1: "Ann"}}
        assert shown_by(played, "guest") == [(1, "shall we start")]


def played_to(
    script: Sequence[Said],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    shelf: FakeHomeShelf,
    elsewhere: tuple[float, Callable[[], Awaitable[None]]] | None = None,
) -> tuple[dict[str, tuple[Received, ...]], bool]:
    """Every message each Stand-in Phone of `phones`, the first the Host's, was sent in `seconds` of a session of "our
    group" (voices on `shelf`) hearing `script`, with `elsewhere` done at its time; and whether the session ended."""

    async def playing() -> tuple[dict[str, tuple[Received, ...]], bool]:
        clock = SteppedClock.moved_only_by_steps()
        voices = voices_on(shelf, "our group", clock)
        session = session_gpu(
            SHARED_SECRET,
            FakeListener(script, BUILDS),
            clock,
            voices,
            GROUP_NAME,
            FakeTranslator(clock, 0),
            a_while_off(clock),
            shipped_config(),
        )
        ended = asyncio.ensure_future(session.ended())
        async with StandInPhones(session.web_interface, clock, clock.now()) as stand_ins:
            table = await stand_ins.seat_simulated(await a_host_pass(session.web_interface), phones)
            if elsewhere is not None:
                at, done_meanwhile = elsewhere
                await table.play_until(at)
                await done_meanwhile()
            await table.play_until(seconds)
            await voices.saved()
            received = dict(zip(phones, table.received, strict=True))
        done = ended.done()
        ended.cancel()
        return received, done

    return asyncio.run(playing())


def told(received: Sequence[Received]) -> list[object]:
    """Each message in `received`, in the order it arrived."""
    return [each.message for each in received]


class TestEndingASession:
    def test_the_hosts_end_tells_every_phone_the_session_has_ended_and_ends_it_once_the_last_name_given_is_saved(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1})]
        # The Host names Ann's voice, then at once ends the session, while the Home shelf is slow to save.
        phones = {
            "host": SimulatedPhone(sound_at(script, "host"), names_voices=((8.0, 1, "Ann"),), ends_session_at=8.0),
            "guest": SimulatedPhone(sound_at(script, "guest"), clock_offset=0.1, stamps_late_by=0.1),
        }
        shelf = FakeHomeShelf(SteppedClock())
        shelf.hold()

        async def ending() -> tuple[bool, dict[str, tuple[Received, ...]]]:
            clock = SteppedClock.moved_only_by_steps()
            voices = voices_on(shelf, "our group", clock)
            session = session_gpu(
                SHARED_SECRET,
                FakeListener(script, BUILDS),
                clock,
                voices,
                GROUP_NAME,
                FakeTranslator(clock, 0),
                a_while_off(clock),
                shipped_config(),
            )
            ended = asyncio.ensure_future(session.ended())
            async with StandInPhones(session.web_interface, clock, clock.now()) as stand_ins:
                table = await stand_ins.seat_simulated(await a_host_pass(session.web_interface), phones)
                try:
                    await table.play_until(10)
                    ended_while_saving = ended.done()
                finally:
                    shelf.release()
                await ended
                return ended_while_saving, dict(zip(phones, table.received, strict=True))

        ended_while_saving, received = asyncio.run(ending())

        assert not ended_while_saving
        assert {name: told(each).count(SessionEnded()) for name, each in received.items()} == {"host": 1, "guest": 1}
        assert names_enrolled(shelf) == ["Ann"]

    def test_a_name_given_while_the_front_desk_is_unreachable_is_saved_once_it_is_back_and_the_session_waits_for_it(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1})]
        # The Host names Ann's voice, then at once ends the session, while the Front desk can't be reached.
        phone = SimulatedPhone(sound_at(script, "host"), names_voices=((8.0, 1, "Ann"),), ends_session_at=8.0)
        shelf = FakeHomeShelf(SteppedClock())

        async def ending() -> tuple[bool, bool, list[str]]:
            clock = SteppedClock.moved_only_by_steps()
            voices = voices_on(shelf, "our group", clock)
            session = session_gpu(
                SHARED_SECRET,
                FakeListener(script, BUILDS),
                clock,
                voices,
                GROUP_NAME,
                FakeTranslator(clock, 0),
                a_while_off(clock),
                shipped_config(),
            )
            ended = asyncio.ensure_future(session.ended())
            async with StandInPhones(session.web_interface, clock, clock.now()) as stand_ins:
                table = await stand_ins.seat_simulated(
                    await a_host_pass(session.web_interface), beside_a_listener({"host": phone})
                )
                await table.play_until(7.5)
                shelf.unreachable = True
                await table.play_until(60)
                ended_while_unreachable = ended.done()
                kept_while_unreachable = shelf.files == {}
                shelf.unreachable = False
                await clock.step(10)
                await ended
                return ended_while_unreachable, kept_while_unreachable, names_enrolled(shelf)

        ended_while_unreachable, kept_while_unreachable, names = asyncio.run(ending())

        assert not ended_while_unreachable
        assert kept_while_unreachable
        assert names == ["Ann"]

    def test_a_guest_cant_end_a_session(self) -> None:
        script = [Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1, "guest": 0.1})]
        phones = {
            "host": SimulatedPhone(sound_at(script, "host")),
            "guest": SimulatedPhone(sound_at(script, "guest"), ends_session_at=4.0),
        }

        received, ended = played_to(script, phones, 8, FakeHomeShelf(SteppedClock()))

        assert not ended
        assert all(SessionEnded() not in told(each) for each in received.values())

    def test_a_session_ends_itself_at_1_h_55_min_from_its_gpus_rental_5_min_before_runpod_stops_it(self) -> None:
        async def running() -> tuple[bool, list[object], list[object]]:
            clock = SteppedClock.moved_only_by_steps()
            # Its GPU was rented 3 minutes before the session started, so RunPod stops it 1 h 57 min from the start.
            session = a_session(clock, stop_at=clock.now() + timedelta(hours=1, minutes=57))
            ended = asyncio.ensure_future(session.ended())
            async with StandInPhones(session.web_interface, clock, clock.now()) as phones:
                host = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session.web_interface)))
                assert isinstance(host.told, HostsPhone)
                guest = await phones.arrive(ArrivalWithInvite(host.told.invite))
                await clock.step(1 * 60 * 60 + 51 * 60 + 59)
                ended_early = ended.done() or SessionEnded() in told(host.received)
                await clock.step(1)
                await ended
                return ended_early, told(host.received), told(guest.received)

        ended_early, hosts, guests = asyncio.run(running())

        assert not ended_early
        assert hosts[-1] == guests[-1] == SessionEnded()

    def test_the_front_desks_end_ask_ends_the_session_as_at_the_longest_run(self) -> None:
        async def running() -> tuple[EndingAnswer | None, list[object], list[object]]:
            clock = SteppedClock.moved_only_by_steps()
            session = a_session(clock)
            ended = asyncio.ensure_future(session.ended())
            async with StandInPhones(session.web_interface, clock, clock.now()) as phones:
                host = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session.web_interface)))
                assert isinstance(host.told, HostsPhone)
                guest = await phones.arrive(ArrivalWithInvite(host.told.invite))
                answer = await END_ASK.make(
                    "https://session.voicewell.test", SHARED_SECRET, httpx2.ASGITransport(app=session.web_interface)
                )
                await ended
                return answer, told(host.received), told(guest.received)

        answer, hosts, guests = asyncio.run(running())

        assert answer == EndingAnswer()
        assert hosts[-1] == guests[-1] == SessionEnded()

    def test_the_front_desks_credits_low_ask_warns_the_hosts_phone_alone(self) -> None:
        async def running() -> tuple[CreditsLowAnswer | None, list[object], list[object]]:
            clock = SteppedClock()
            session = a_session(clock).web_interface
            async with StandInPhones(session, clock, clock.now()) as phones:
                host = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                assert isinstance(host.told, HostsPhone)
                guest = await phones.arrive(ArrivalWithInvite(host.told.invite))
                answer = await CREDITS_LOW_ASK.make(
                    "https://session.voicewell.test", SHARED_SECRET, httpx2.ASGITransport(app=session)
                )
                return answer, told(host.received), told(guest.received)

        answer, hosts, guests = asyncio.run(running())

        assert answer == CreditsLowAnswer()
        assert hosts.count(CreditsRunningLow()) == 1
        assert CreditsRunningLow() not in guests


class TestReportingHaiku:
    def test_the_front_desks_haiku_ask_gets_every_token_haiku_was_charged_for_so_far_only_with_the_shared_secret(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]
        phone = SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")
        clock = SteppedClock.moved_only_by_steps()
        translator = FakeTranslator(clock, 0)

        async def asking() -> tuple[HaikuUsedAnswer | None, HaikuUsedAnswer | None]:
            session = session_gpu(
                SHARED_SECRET,
                FakeListener(script, BUILDS),
                clock,
                voices_on(FakeHomeShelf(SteppedClock()), "a group"),
                GROUP_NAME,
                translator,
                a_while_off(clock),
                shipped_config(),
            )
            async with StandInPhones(session.web_interface, clock, clock.now()) as stand_ins:
                table = await stand_ins.seat_simulated(
                    await a_host_pass(session.web_interface), beside_a_listener({"host": phone})
                )
                await table.play_until(12)
                address, app = "https://session.voicewell.test", session.web_interface
                return (
                    await HAIKU_USED_ASK.make(address, SHARED_SECRET, httpx2.ASGITransport(app=app)),
                    await HAIKU_USED_ASK.make(address, "another-secret", httpx2.ASGITransport(app=app)),
                )

        answered, refused = asyncio.run(asking())

        # One translation, of 1,000 tokens read and 200 written.
        assert answered == HaikuUsedAnswer(1000, 200)
        assert refused is None

    def test_an_ended_session_waits_to_be_asked_for_haikus_tokens_so_its_last_minute_of_haiku_is_charged_too(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", heard_by={"host": 0.1})]
        phone = SimulatedPhone(sound_at(script, "host"), reads_in="kor_Hang")
        clock = SteppedClock.moved_only_by_steps()

        async def ending() -> tuple[bool, HaikuUsedAnswer | None, bool]:
            session = session_gpu(
                SHARED_SECRET,
                FakeListener(script, BUILDS),
                clock,
                voices_on(FakeHomeShelf(SteppedClock()), "a group"),
                GROUP_NAME,
                FakeTranslator(clock, 0),
                a_while_off(clock),
                shipped_config(),
            )
            address, app = "https://session.voicewell.test", session.web_interface
            async with StandInPhones(app, clock, clock.now()) as stand_ins:
                table = await stand_ins.seat_simulated(await a_host_pass(app), beside_a_listener({"host": phone}))
                await table.play_until(12)
                await END_ASK.make(address, SHARED_SECRET, httpx2.ASGITransport(app=app))
                await session.ended()
                reported = asyncio.ensure_future(session.haiku_reported())
                await asyncio.sleep(0)
                reported_before_asked = reported.done()
                answer = await HAIKU_USED_ASK.make(address, SHARED_SECRET, httpx2.ASGITransport(app=app))
                await reported
                return reported_before_asked, answer, reported.done()

        reported_before_asked, answer, reported = asyncio.run(ending())

        assert not reported_before_asked
        assert answer == HaikuUsedAnswer(1000, 200)
        assert reported


def names_enrolled(shelf: FakeHomeShelf) -> list[str]:
    """The Voice name of each Enrolled voice the Group named "our group" has on `shelf`, in alphabetical order."""
    voices = voices_on(shelf, "our group").read(lambda *_: None)
    assert voices is not None
    return sorted(voice.name for voice in voices)


def a_group_that_named_ann() -> GroupVoices:
    """A Group, its voices on a shelf of its own, whose last session, where Ann talked and then Bob, named Ann's voice
    "Ann" and left Bob's unnamed."""
    script = [
        Said("Ann", 1.0, "shall we start", heard_by={"host": 0.1}),
        Said("Bob", 4.0, "yes please", heard_by={"host": 0.1}),
        Said("Ann", 7.0, "first we book the hall", heard_by={"host": 0.1}),
    ]
    voices = voices_on(FakeHomeShelf(SteppedClock()), "our group")
    phone = SimulatedPhone(sound_at(script, "host"), names_voices=((12.0, 1, "Ann"),))
    play(script, {"host": phone}, seconds=16, voices=voices)
    return voices


class TestEnrolledVoices:
    def test_a_voice_named_in_one_session_shows_its_name_on_every_line_its_speaker_says_in_the_next_from_the_first(
        self,
    ) -> None:
        # Ann, named last session, by the Host's Phone, Bob by the Guest's: after good morning she talks most, in short
        # phrases the voiceprint is unsure of, lines so soft only the far Phone hears them, and long ones murmured over.
        script: list[Said] = []
        for who, words, heard_by, unsure, murmured_over in ANN_NEXT_SESSION:
            at = script[-1].end + 1.5 if script else 1.0
            script.append(Said(who, at, words, heard_by, voice_unsure=unsure, murmured_over=murmured_over))

        played = play(script, at_anns_table(script), script[-1].end + 6, voices=a_group_that_named_ann())

        for phone in ("host", "guest"):
            for shown in played.shown[phone]:
                for line in shown.lines:
                    # At every moment each Phone showed, each line of hers it showed had her name, and no other did.
                    if isinstance(line, LineSaved):
                        hers = text(line.words) in {said.words for said in script if said.speaker == "Ann"}
                        assert (shown.names.get(line.voice) == "Ann") == hers, (phone, shown.at, text(line.words))
            assert [words for _, words in shown_by(played, phone)] == [said.words for said in script]

    def test_at_a_table_of_two_with_one_enrolled_voice_the_other_person_never_takes_its_name(self) -> None:
        # Bob, never named, talks first and most, by both Phones, in long lines and short ones the voiceprint is unsure
        # of, some only the far Phone hears; Ann, named last session, says a little.
        script: list[Said] = []
        for who, words, heard_by, unsure in BOB_TALKS_MOST:
            at = script[-1].end + 1.5 if script else 1.0
            script.append(Said(who, at, words, heard_by, voice_unsure=unsure))

        played = play(script, at_anns_table(script), script[-1].end + 6, voices=a_group_that_named_ann())

        bobs = {said.words for said in script if said.speaker == "Bob"}
        for phone in ("host", "guest"):
            for shown in played.shown[phone]:
                for line in shown.lines:
                    # At every moment each Phone showed, no line of Bob's it showed had a name.
                    if isinstance(line, LineSaved) and text(line.words) in bobs:
                        assert shown.names.get(line.voice) is None, (phone, shown.at, text(line.words))
        assert set(played.shown["host"][-1].names.values()) == {"Ann"}


# What Ann and Bob say in the Group's session after Ann was named: who, what, which Phones hear it how loud, whether
# the voiceprint is unsure of it, and the chance the Diarizer gives of someone else talking over it.
NEAR_ANN = {"host": 0.1, "guest": 0.05}
NEAR_BOB = {"host": 0.05, "guest": 0.1}
ONLY_FAR = {"guest": 0.05}
ANN_NEXT_SESSION = (
    ("Ann", "good morning", NEAR_ANN, False, 0.0),
    ("Bob", "morning to you and now I will talk a long while about the weather and the news", NEAR_BOB, False, 0.0),
    ("Bob", "and more about the hall and the food and the time", NEAR_BOB, False, 0.0),
    ("Ann", "yes", ONLY_FAR, True, 0.0),
    ("Ann", "right", NEAR_ANN, True, 0.0),
    ("Ann", "so the plan for today is simple", NEAR_ANN, False, 0.4),
    ("Ann", "first we book the hall", NEAR_ANN, False, 0.4),
    ("Bob", "fine by me", NEAR_BOB, False, 0.0),
    ("Ann", "and", NEAR_ANN, True, 0.0),
    ("Ann", "that is all for now", ONLY_FAR, False, 0.0),
)


# What Bob and Ann say at a table of two where only Ann is enrolled: who, what, which Phones hear it how loud, and
# whether the voiceprint is unsure of it.
BOB_TALKS_MOST = (
    ("Bob", "hello there", NEAR_BOB, False),
    ("Bob", "yes", NEAR_BOB, True),
    ("Bob", "so I was thinking about the hall for friday", NEAR_BOB, False),
    ("Bob", "right", {"host": 0.05}, True),
    ("Ann", "good morning", NEAR_ANN, False),
    ("Bob", "and the food is ready too", NEAR_BOB, False),
    ("Bob", "okay", NEAR_BOB, True),
    ("Ann", "fine by me", NEAR_ANN, False),
    ("Bob", "then that is settled", {"host": 0.05}, False),
)
