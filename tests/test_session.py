"""A session, from the outside, entered two ways. Joining and the Front desk asks enter by its startup, put together
with the Listener's fake and the stepped clock: the asks are made as the Front desk makes them, and Stand-in Phones join
as Phones join. Everything heard enters by playing a table of Simulated Phones."""

import asyncio
import logging
from collections.abc import Mapping, Sequence

import httpx2
import pytest
from starlette.applications import Starlette

from voicewell.bubbles.translator.fake import FakeTranslator
from voicewell.clock.fake import SteppedClock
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
            intestines=False,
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
            async with StandInPhones(session, clock) as phones:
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
        # A Phone with no Reading language reads English as heard, with no Bubble.
        assert bubble_showings(played, "guest") == [[]]
        assert shown_by(played, "guest") == [(1, "good morning everyone.")]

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
