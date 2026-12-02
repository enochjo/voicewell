"""A session, from the outside, entered two ways. Joining and the Front desk asks enter by its startup, put together
with the Listener's fake and the stepped clock: the asks are made as the Front desk makes them, and Stand-in Phones join
as Phones join. Everything heard enters by playing a table of Simulated Phones."""

import asyncio
from collections.abc import Mapping, Sequence

import httpx2
import pytest
from starlette.applications import Starlette

from voicewell.clock.fake import SteppedClock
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
    spoken_languages: frozenset[str] = ENGLISH,
    fails_at_beat: int | None = None,
) -> PlayedTable:
    """A session held to `spoken_languages`, with Stand-in Phones playing each of `phones` at the table, by name, the
    first being the Host's Phone and the rest Guests' Phones, from the session's start until `seconds` after it, the
    Listener's fake hearing as `script` says, failing at the beat `fails_at_beat` if given."""
    return asyncio.run(
        play_table(FakeListener(script, BUILDS, fails_at_beat=fails_at_beat), phones, seconds, spoken_languages)
    )


def shown_by(played: PlayedTable, phone: str, at: float | None = None) -> list[tuple[int, str]]:
    """Each line the Phone named `phone` showed at `at` seconds on the session's clock, by default at the end, or
    when it left, its Temporary voice and words, in the order shown."""
    showing = [shown for shown in played.shown[phone] if at is None or shown.at <= at][-1]
    return shown_by_line(showing.lines)


def the_hosts_phone_alone(
    script: Sequence[Said], phone: SimulatedPhone, seconds: float, spoken_languages: frozenset[str] = ENGLISH
) -> list[tuple[int, str]]:
    """Each line shown at the end of a session played as `play` plays it, with `phone`, named "host", alone at the
    table, as the Host's Phone: its Temporary voice and words, in the order shown."""
    return shown_by(play(script, {"host": phone}, seconds, spoken_languages=spoken_languages), "host")


async def closed_with(phones: StandInPhones, arrival: Arrival) -> ClosedAs:
    """How the session closes the text connection of a Phone arriving with `arrival`, before telling it anything."""
    try:
        phone = await phones.arrive(arrival)
    except ClosedBySession as closed:
        return closed.close
    raise AssertionError(f"the Phone was told {phone.told} rather than closed")


def shown_by_line(shown: Sequence[LineSaved]) -> list[tuple[int, str]]:
    """Each line a Phone shows, its Temporary voice and words, in the order shown."""
    return [(line.voice, line.words) for line in shown]


def a_session(clock: SteppedClock) -> Starlette:
    """A session's web interface, as its startup puts it together, hearing through the Listener's fake, which hears
    nothing, on the stepped clock `clock`."""
    return session_gpu(SHARED_SECRET, FakeListener([], BUILDS), clock, ENGLISH)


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
        # line is saved once the Phone has left, so no Phone shows it.
        script = [Said("Ann", 6.0, "good night", heard_by={"host": 0.1})]

        played = play(script, {"host": SimulatedPhone(sound_at(script, "host"))}, seconds=8.5)

        assert [(line.voice, [word.text for word in line.words]) for line in played.saved] == [(1, ["good", "night"])]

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
