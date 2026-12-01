"""A session, from the outside: the Front desk asks, made as the Front desk makes them, and Stand-in Phones, joining
as Phones join, at a session put together with the Listener's fake and the stepped clock."""

import asyncio
import functools
import zlib
from collections.abc import Sequence
from dataclasses import dataclass

import httpx2
import numpy as np
import pytest
import torch
from starlette.applications import Starlette

from voicewell.clock import SteppedClock
from voicewell.hearing.listener.fake import WORD_SECONDS, FakeListener, Said
from voicewell.phone_link import (
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    Close,
    GuestsPhone,
    HostsPhone,
)
from voicewell.phone_link.stand_in_phone import ClosedBySession, Mic, SimulatedPhone, StandInPhones
from voicewell.renting import HOST_PASS_ASK, HostPassAnswer
from voicewell.session_app import SessionApp
from voicewell.startups.session_gpu import main, session_gpu
from voicewell.transcript import SavedLine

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


# Every person's voice, as the tests play it: a hiss of their own, the same at every Phone that hears them, so the
# Clock match can find it in two Phones' audio.
VOICE_RATE = 48_000


@functools.cache
def hiss(speaker: str, second: int) -> torch.Tensor:
    """`speaker`'s hiss over one second of the session, the `second`th, at VOICE_RATE."""
    generator = torch.Generator().manual_seed(zlib.crc32(f"{speaker} {second}".encode()))
    return torch.randn(VOICE_RATE, generator=generator, dtype=torch.float64)


def voice(speaker: str, times: torch.Tensor) -> torch.Tensor:
    """What `speaker` sounds like at each of `times`, in session seconds, heard at full scale's loudness."""
    places = times * VOICE_RATE
    first = places.floor().long()
    from_second = int(first.min()) // VOICE_RATE
    seconds = range(from_second, int(first.max()) // VOICE_RATE + 2)
    sound = torch.cat([hiss(speaker, second) for second in seconds])
    first -= from_second * VOICE_RATE
    between = places - places.floor()
    sounds: torch.Tensor = sound[first] * (1 - between) + sound[first + 1] * between
    return sounds


def hearing(script: Sequence[Said], number: int, background: float = 0.0) -> Mic:
    """What Phone `number` hears at each moment of the session: the voice of whoever `script` has it hear talking, over a
    hiss of its own at `background`, as a share of full scale."""

    def hears(first: int, at: np.ndarray) -> np.ndarray:
        times = torch.from_numpy(at)
        sound = background * voice(f"the hiss of Phone {number}", times)
        for said in script:
            if number in said.heard_by:
                talking = (times >= said.at) & (times < said.at + len(said.words.split()) * WORD_SECONDS)
                sound += talking * said.heard_by[number] * voice(said.speaker, times)
        return (sound * 32767).round().short().numpy()

    return hears


@dataclass(frozen=True)
class Played:
    """A played session's Transcript at its end, and as it stood at the moment the test looked."""

    transcript: tuple[SavedLine, ...]
    looked: tuple[SavedLine, ...]


async def play(
    script: Sequence[Said],
    phones: Sequence[SimulatedPhone],
    seconds: float,
    look_at: float | None = None,
    spoken_languages: frozenset[str] = ENGLISH,
) -> Played:
    """A session held to `spoken_languages`, played with Stand-in Phones playing each of `phones` at the table, the
    first being the Host's Phone and the rest Guests' Phones that arrive with its invite, from the session's start
    until `seconds` after it, the Listener's fake hearing as `script` says. The test looks at the Transcript once
    the session has been played until `look_at`, when it names a moment."""
    clock = SteppedClock()
    session = SessionApp(FakeListener(script, BUILDS), clock, spoken_languages)
    web = session_gpu(SHARED_SECRET, session)
    looked: tuple[SavedLine, ...] = ()
    async with StandInPhones(web) as stand_ins:
        table = await stand_ins.seat_simulated(await a_host_pass(web), phones, clock)
        if look_at is not None:
            await table.play_until(look_at)
            looked = await session.transcript_so_far()
        await table.play_until(seconds)
    return Played(await session.transcript_so_far(), looked)


def the_hosts_phone_alone(
    script: Sequence[Said], phone: SimulatedPhone, seconds: float, spoken_languages: frozenset[str] = ENGLISH
) -> tuple[SavedLine, ...]:
    """The Transcript of a session played as `play` plays it, with `phone` alone at the table, as the Host's Phone."""
    return asyncio.run(play(script, [phone], seconds, spoken_languages=spoken_languages)).transcript


async def closed_with(phones: StandInPhones, arrival: Arrival) -> Close:
    """How the session closes the text connection of a Phone arriving with `arrival`, before telling it anything."""
    try:
        phone = await phones.arrive(arrival)
    except ClosedBySession as closed:
        return closed.close
    raise AssertionError(f"the Phone was told {phone.told} rather than closed")


def words_by_line(transcript: Sequence[SavedLine]) -> list[tuple[int, str]]:
    """Each Saved line's Temporary voice and words, in order."""
    return [(line.voice, " ".join(word.text for word in line.words)) for line in transcript]


def a_session() -> Starlette:
    return session_gpu(SHARED_SECRET, SessionApp(FakeListener([], BUILDS), SteppedClock(), ENGLISH))


class TestJoining:
    def test_the_hosts_phone_is_told_the_invite_and_a_guests_phone_that_arrives_with_it_is_let_in(self) -> None:
        async def joining() -> None:
            session = a_session()
            async with StandInPhones(session) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                assert isinstance(hosts_phone.told, HostsPhone)
                assert hosts_phone.told == HostsPhone(hosts_phone.told.invite, hosts_phone.told.audio_path)

                guests_phone = await phones.arrive(ArrivalWithInvite(hosts_phone.told.invite))
                assert guests_phone.told == GuestsPhone(guests_phone.told.audio_path)

        asyncio.run(joining())

    def test_a_host_pass_lets_in_only_the_first_phone_that_arrives_with_it(self) -> None:
        async def joining() -> None:
            session = a_session()
            host_pass = await a_host_pass(session)
            async with StandInPhones(session) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(host_pass))
                await hosts_phone.leave()

                assert await closed_with(phones, ArrivalWithHostPass(host_pass)) is Close.NOT_LET_IN

        asyncio.run(joining())

    def test_a_phone_that_arrives_with_another_invite_is_refused(self) -> None:
        async def joining() -> None:
            session = a_session()
            async with StandInPhones(session) as phones:
                assert await closed_with(phones, ArrivalWithInvite("another-invite")) is Close.NOT_LET_IN

        asyncio.run(joining())

    def test_an_audio_connection_opened_with_another_key_is_refused(self) -> None:
        async def joining() -> None:
            session = a_session()
            async with StandInPhones(session) as phones:
                hosts_phone = await phones.arrive(ArrivalWithHostPass(await a_host_pass(session)))
                await hosts_phone.open_audio_at("/phone/audio?key=another-key")
                await hosts_phone.settled()

                with pytest.raises(ClosedBySession) as closed:
                    hosts_phone.timing_checks()
                assert closed.value.close is Close.NOT_LET_IN

        asyncio.run(joining())


class TestFrontDeskAsks:
    def test_an_ask_with_another_shared_secret_gets_no_host_pass(self) -> None:
        assert asyncio.run(ask_host_pass(a_session(), "another-shared-secret")) is None


class TestStartingOnAGpu:
    def test_a_session_started_without_a_working_gpu_refuses_to_start_and_says_why(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The checks run on a machine with no GPU the GPU listener can use (ADR 24).
        monkeypatch.setenv("SHARED_SECRET", SHARED_SECRET)
        with pytest.raises(SystemExit) as refused:
            main()
        assert "no working GPU" in str(refused.value.code)


class TestTheTranscript:
    def test_a_phones_spoken_words_are_saved_lines_each_credited_to_a_temporary_voice(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={1: 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={1: 0.1}),
            Said("Bob", 12.0, "sounds good", heard_by={1: 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(hearing(script, 1)), seconds=17)

        assert words_by_line(transcript) == [(1, "good morning everyone"), (1, "shall we start"), (2, "sounds good")]

    def test_a_phone_that_sends_at_44_1_khz_is_transcribed_like_one_that_sends_at_48_khz(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={1: 0.1}),
            Said("Ann", 6.0, "shall we start", heard_by={1: 0.1}),
        ]

        at_44_1_khz = the_hosts_phone_alone(script, SimulatedPhone(hearing(script, 1), rate=44_100), seconds=11)
        at_48_khz = the_hosts_phone_alone(script, SimulatedPhone(hearing(script, 1), rate=48_000), seconds=11)

        assert at_44_1_khz == at_48_khz
        assert words_by_line(at_44_1_khz) == [(1, "good morning everyone"), (1, "shall we start")]

    def test_a_phones_last_words_are_saved_when_the_session_ends_with_no_pause_after_them(self) -> None:
        # Ann's words become final at the beat at 8 s, and the session ends at 8.5 s, before any pause after them.
        script = [Said("Ann", 6.0, "good night", heard_by={1: 0.1})]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(hearing(script, 1)), seconds=8.5)

        assert words_by_line(transcript) == [(1, "good night")]

    def test_audio_a_phone_sends_before_it_taps_to_record_is_not_heard(self) -> None:
        script = [
            Said("Ann", 1.0, "before the tap", heard_by={1: 0.1}),
            Said("Ann", 7.0, "after it", heard_by={1: 0.1}),
        ]
        sends_before_its_tap = SimulatedPhone(hearing(script, 1), taps_at_own_clock=5.0, sends_before_its_tap=True)

        transcript = the_hosts_phone_alone(script, sends_before_its_tap, seconds=11)

        assert words_by_line(transcript) == [(1, "after it")]

    def test_transcription_is_held_to_the_scripts_of_the_spoken_languages(self) -> None:
        script = [
            # The speech model's likeliest guesses spell this English in Cyrillic letters, its next in Latin ones.
            Said("Ann", 1.0, "good morning", heard_by={1: 0.1}, misheard_by={1: "гоод морнинг"}),
            Said("Ann", 6.0, "안녕하세요", heard_by={1: 0.1}),
        ]

        hosts_phone = SimulatedPhone(hearing(script, 1))
        in_english = the_hosts_phone_alone(script, hosts_phone, seconds=11)
        in_english_and_korean = the_hosts_phone_alone(
            script, hosts_phone, seconds=11, spoken_languages=frozenset({"eng_Latn", "kor_Hang"})
        )

        assert words_by_line(in_english) == [(1, "good morning")]
        assert words_by_line(in_english_and_korean) == [(1, "good morning"), (1, "안녕하세요")]


class TestEveryPhoneOnOneSessionClock:
    def test_a_phone_with_its_own_clock_and_varied_round_trips_has_its_words_heard_at_the_right_session_time(
        self,
    ) -> None:
        # Ann, heard by both Phones, gives the Clock match shared sound; Bob is heard by the Guest's Phone alone, and
        # is heard at all only where its audio is placed within a few milliseconds of the session's clock. Each Phone
        # answers its timing checks over round trips of anything from 20 ms to 200 ms, as a busy network carries them.
        script = [
            *(Said("Ann", at, "good morning everyone", heard_by={1: 0.1, 2: 0.1}) for at in (1, 21, 41)),
            Said("Bob", 55.0, "hello from the far end", heard_by={2: 0.1}),
        ]
        hosts_phone = SimulatedPhone(hearing(script, 1), round_trips=(0.02, 0.2), seed=1)
        guest = SimulatedPhone(
            hearing(script, 2), clock_offset=0.21, drift_ppm=300, stamps_late_by=0.12, round_trips=(0.02, 0.2), seed=2
        )

        played = asyncio.run(play(script, [hosts_phone, guest], seconds=62))

        assert [words for _, words in words_by_line(played.transcript)] == [
            *(["good morning everyone"] * 3),
            "hello from the far end",
        ]

    def test_a_phone_that_taps_in_late_is_heard_from_the_latest_stretch_kept_before_it_was_placed(self) -> None:
        # Bob talks to the late Phone alone, before anything both Phones hear lets the Clock match place it.
        script = [
            Said("Bob", 11.0, "sorry I am late", heard_by={2: 0.1}),
            Said("Ann", 16.0, "welcome to the table", heard_by={1: 0.1, 2: 0.1}),
        ]
        # It taps when its own clock reads 9.91 s, which it reaches just before 10 s on the session's.
        late = SimulatedPhone(
            hearing(script, 2), taps_at_own_clock=9.91, clock_offset=-0.08, drift_ppm=-100, stamps_late_by=0.2
        )

        played = asyncio.run(play(script, [SimulatedPhone(hearing(script, 1)), late], seconds=22))

        assert [words for _, words in words_by_line(played.transcript)] == [
            "sorry I am late",
            "welcome to the table",
        ]

    def test_the_transcript_keeps_going_on_an_unjumped_clock_after_the_reference_phone_leaves(self) -> None:
        # The Host's Phone, the reference, leaves at 10 s. The Guest's Phone keeps its place, so Bob, heard by it alone,
        # is heard where he spoke; a Phone joining afterwards is placed by what it and the Guest's Phone both hear.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={1: 0.1, 2: 0.1}),
            Said("Cy", 16.0, "can you hear me", heard_by={2: 0.1, 3: 0.1}),
            Said("Bob", 22.0, "we can hear you", heard_by={2: 0.1}),
            Said("Dee", 26.0, "good to be here", heard_by={3: 0.1}),
        ]
        leaves = SimulatedPhone(hearing(script, 1), leaves_at=10.0)
        guest = SimulatedPhone(hearing(script, 2), clock_offset=0.21, drift_ppm=100, stamps_late_by=0.15)
        # It taps when its own clock reads 13.9 s, which it reaches just before 14 s on the session's.
        joins_later = SimulatedPhone(
            hearing(script, 3), taps_at_own_clock=13.9, clock_offset=-0.05, drift_ppm=-60, stamps_late_by=0.1
        )

        played = asyncio.run(play(script, [leaves, guest, joins_later], seconds=32))

        assert [words for _, words in words_by_line(played.transcript)] == [
            "good morning everyone",
            "can you hear me",
            "we can hear you",
            "good to be here",
        ]

    def test_a_stalled_phone_holds_the_others_words_back_only_briefly_and_is_heard_once_it_catches_up(self) -> None:
        # The Host's Phone, the reference, sends nothing from 8 s to 20 s, then everything it heard meanwhile; quiet
        # past the handover, it is matched against the Guest's Phone when it comes back.
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={1: 0.1, 2: 0.1}),
            Said("Bob", 10.0, "are you still there", heard_by={2: 0.1}),
            Said("Ann", 14.0, "my signal dropped", heard_by={1: 0.1}),
        ]
        stalls = SimulatedPhone(hearing(script, 1), stalls=((8.0, 20.0),))
        guest = SimulatedPhone(hearing(script, 2), clock_offset=0.1, drift_ppm=50, stamps_late_by=0.1)

        played = asyncio.run(play(script, [stalls, guest], seconds=24, look_at=18.0))

        assert [words for _, words in words_by_line(played.looked)] == [
            "good morning everyone",
            "are you still there",
        ]
        assert [words for _, words in words_by_line(played.transcript)] == [
            "good morning everyone",
            "are you still there",
            "my signal dropped",
        ]

    def test_missing_audio_cuts_a_saved_line_and_adds_no_words(self) -> None:
        # Ann doesn't pause, but the Phone never sends the half second in which she says "three".
        script = [Said("Ann", 2.0, "one two three four five six", heard_by={1: 0.1})]

        transcript = the_hosts_phone_alone(
            script, SimulatedPhone(hearing(script, 1), missing=((3.0, 3.5),)), seconds=10
        )

        assert words_by_line(transcript) == [(1, "one two"), (1, "four five six")]


class TestWhoIsTalking:
    def test_one_person_heard_by_three_phones_is_one_temporary_voice(self) -> None:
        # Bob, heard by every Phone, lets the Clock match place them. Then Ann walks round the table, heard by one Phone
        # at a time, and sits down by the third, where all three hear her at once.
        script = [
            Said("Bob", 1.0, "good morning everyone", heard_by={1: 0.1, 2: 0.1, 3: 0.1}),
            Said("Ann", 6.0, "hello from here", heard_by={1: 0.1}),
            Said("Ann", 11.0, "and from here", heard_by={2: 0.1}),
            Said("Ann", 16.0, "and here too", heard_by={3: 0.1}),
            Said("Ann", 21.0, "now you all hear me", heard_by={1: 0.03, 2: 0.05, 3: 0.1}),
        ]
        guests = [
            SimulatedPhone(hearing(script, number), clock_offset=offset, stamps_late_by=0.1)
            for number, offset in ((2, 0.1), (3, -0.2))
        ]

        played = asyncio.run(play(script, [SimulatedPhone(hearing(script, 1)), *guests], seconds=27))

        assert words_by_line(played.transcript) == [
            (1, "good morning everyone"),
            (2, "hello from here"),
            (2, "and from here"),
            (2, "and here too"),
            (2, "now you all hear me"),
        ]

    def test_two_people_taking_turns_on_one_phone_are_two_voices(self) -> None:
        script = [
            Said("Ann", 1.0, "shall we start", heard_by={1: 0.1}),
            Said("Bob", 4.0, "yes please", heard_by={1: 0.1}),
            Said("Ann", 7.0, "first the hall", heard_by={1: 0.1}),
            Said("Bob", 10.0, "it is booked", heard_by={1: 0.1}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(hearing(script, 1)), seconds=15)

        assert words_by_line(transcript) == [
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
            Said("Ann", 1.0, "good morning everyone", heard_by={1: 0.1, 2: 0.05}),
            Said("Ann", 8.0, "shall we start", heard_by={1: 0.1, 2: 0.05}, misheard_by={1: "shall we stark"}),
        ]
        noisy_and_near = SimulatedPhone(hearing(script, 1, background=0.05))
        quiet_and_far = SimulatedPhone(hearing(script, 2, background=0.002), clock_offset=0.1, stamps_late_by=0.1)

        played = asyncio.run(play(script, [noisy_and_near, quiet_and_far], seconds=13))

        assert words_by_line(played.transcript) == [(1, "good morning everyone"), (1, "shall we start")]
        # Her second line's words say they were taken from the Guest's Phone, which heard them right.
        assert [word.phone for word in played.transcript[1].words] == [2, 2, 2]

    def test_several_phones_hearing_one_person_keep_each_word_once_with_no_overheard_copies(self) -> None:
        # Ann talks on and on beside the Host's Phone, and every Phone hears her, more faintly the further away; Bob
        # answers beside the third Phone, which every Phone hears too. Each word is kept once, in one voice.
        ann = "so the plan is that we meet at the hall at nine and then we walk down to the river together"
        bob = "that sounds like a lovely plan to me"
        script = [
            Said("Ann", 1.0, ann, heard_by={1: 0.1, 2: 0.05, 3: 0.03}),
            Said("Bob", 13.0, bob, heard_by={1: 0.03, 2: 0.05, 3: 0.1}),
        ]
        guests = [
            SimulatedPhone(hearing(script, number), clock_offset=offset, stamps_late_by=0.1)
            for number, offset in ((2, 0.1), (3, -0.2))
        ]

        played = asyncio.run(play(script, [SimulatedPhone(hearing(script, 1)), *guests], seconds=20))

        assert words_by_line(played.transcript) == [(1, ann), (2, bob)]


class TestTalkingAtOnce:
    def test_someone_talking_over_the_first_speaker_gets_a_saved_line_of_their_own_from_the_phone_that_hears_them_best(
        self,
    ) -> None:
        # Ann sits by the Host's Phone and Bob by the Guest's, and each Phone hears the other person faintly. Bob cuts
        # in while Ann is still talking. Each Phone's speech model writes the voice it hears loudest.
        ann = "so I think we should book the hall for friday"
        bob = "no wait the hall is taken"
        script = [
            Said("Ann", 1.0, ann, heard_by={1: 0.1, 2: 0.03}),
            Said("Bob", 4.0, bob, heard_by={1: 0.03, 2: 0.1}),
        ]
        by_ann = SimulatedPhone(hearing(script, 1))
        by_bob = SimulatedPhone(hearing(script, 2), clock_offset=0.1, stamps_late_by=0.1)

        played = asyncio.run(play(script, [by_ann, by_bob], seconds=11))

        assert words_by_line(played.transcript) == [(1, ann), (2, bob)]

    def test_a_short_reply_inside_another_persons_turn_is_a_saved_line_of_its_own_credited_to_another_voice(
        self,
    ) -> None:
        # Bob's "yeah" drowns out Ann's "five" on the one Phone at the table.
        script = [
            Said("Ann", 1.0, "one two three four five six seven eight", heard_by={1: 0.1}),
            Said("Bob", 3.0, "yeah", heard_by={1: 0.2}),
        ]

        transcript = the_hosts_phone_alone(script, SimulatedPhone(hearing(script, 1)), seconds=9)

        assert words_by_line(transcript) == [(1, "one two three four"), (2, "yeah"), (1, "six seven eight")]

    def test_two_people_talking_at_once_on_one_phone_are_credited_to_different_voices(self) -> None:
        # Ann sits by the Guest's Phone, which hears only her. Bob sits by the Host's Phone, which hears him talk all
        # through Ann's line, and her faintly beneath him.
        ann = "I would rather we met on monday morning"
        bob = "right I agree with that"
        script = [
            Said("Ann", 1.0, "good morning everyone", heard_by={1: 0.03, 2: 0.1}),
            Said("Ann", 6.0, ann, heard_by={1: 0.03, 2: 0.1}),
            Said("Bob", 7.0, bob, heard_by={1: 0.1}),
        ]
        by_bob = SimulatedPhone(hearing(script, 1))
        by_ann = SimulatedPhone(hearing(script, 2), clock_offset=0.1, stamps_late_by=0.1)

        played = asyncio.run(play(script, [by_bob, by_ann], seconds=15))

        assert words_by_line(played.transcript) == [(1, "good morning everyone"), (1, ann), (2, bob)]
