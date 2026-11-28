"""A session, from the outside: the Front desk asks, made as the Front desk makes them, and Phone connections, made as
a Phone makes them, to a session put together with the Listener's fake and the stepped clock."""

import asyncio
import json
import math
from array import array
from collections.abc import Sequence
from types import TracebackType
from typing import Any
from urllib.parse import urlsplit

import httpx2
from starlette.applications import Starlette
from starlette.types import Message

from voicewell.clock import SteppedClock
from voicewell.hearing import WORD_SECONDS, FakeListener, Said
from voicewell.phone_link import (
    ArrivalWithHostPass,
    ArrivalWithInvite,
    AudioFrame,
    Close,
    GuestsPhone,
    HostsPhone,
    TappedToRecord,
    as_sent,
)
from voicewell.renting import HOST_PASS_ASK, HostPassAnswer
from voicewell.session_app import SessionApp
from voicewell.startups.session_gpu import session_gpu
from voicewell.transcript import SavedLine, Word

SHARED_SECRET = "shared-secret-1"
ENGLISH = frozenset({"eng_Latn"})


class Closed(Exception):
    """The session closed a Phone connection, with `code`."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


class PhoneConnection:
    """One Phone connection to a session's web interface, opened at `path` as a Phone's browser opens it, in the
    test's own event loop. Leaving it closes it as a Phone going away does, and waits until the session has dealt with
    everything sent on it."""

    def __init__(self, session: Starlette, path: str) -> None:
        address = urlsplit(path)
        self._scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "scheme": "ws",
            "server": ("session.voicewell.test", 443),
            "client": ("phone", 1),
            "root_path": "",
            "path": address.path,
            "raw_path": address.path.encode(),
            "query_string": address.query.encode(),
            "headers": [],
            "subprotocols": [],
        }
        self._session = session
        self._to_session: asyncio.Queue[Message] = asyncio.Queue()
        self._from_session: asyncio.Queue[Message] = asyncio.Queue()
        self._serving: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "PhoneConnection":
        await self._to_session.put({"type": "websocket.connect"})
        self._serving = asyncio.create_task(self._session(self._scope, self._to_session.get, self._from_session.put))
        assert (await self._from_session.get())["type"] == "websocket.accept"
        return self

    async def __aexit__(self, *_: type[BaseException] | BaseException | TracebackType | None) -> None:
        await self._to_session.put({"type": "websocket.disconnect", "code": 1000})
        assert self._serving is not None
        await self._serving

    async def receive_json(self) -> Any:
        """The next message the session sends. Raises Closed when the session closes the connection instead."""
        message = await self._from_session.get()
        if message["type"] == "websocket.close":
            raise Closed(message["code"])
        return json.loads(message["text"])

    async def send_json(self, message: dict[str, object]) -> None:
        await self._to_session.put({"type": "websocket.receive", "text": json.dumps(message)})

    async def send_bytes(self, data: bytes) -> None:
        await self._to_session.put({"type": "websocket.receive", "bytes": data})


async def ask_host_pass(session: Starlette, shared_secret: str) -> HostPassAnswer | None:
    """The Host pass ask, carrying `shared_secret`, made of `session` once, as the Front desk makes it."""
    return await HOST_PASS_ASK.make("https://session.voicewell.test", shared_secret, httpx2.ASGITransport(app=session))


async def a_host_pass(session: Starlette) -> str:
    """A Host pass from `session`, asked for with its Shared secret, as the Front desk asks."""
    answer = await ask_host_pass(session, SHARED_SECRET)
    assert answer is not None
    return answer.host_pass


async def hosts_phone_audio_path(session: Starlette, hosts_phone: PhoneConnection) -> str:
    """Where the Host's Phone, just let in on `hosts_phone`, opens its audio connection, as it is told."""
    told = await hosts_phone.receive_json()
    assert told["kind"] == "hosts_phone"
    return str(told["audio_path"])


def heard_by_hosts_phone(script: Sequence[Said], rate: int, start: float, end: float) -> list[array[int]]:
    """What the Host's Phone hears at `rate` from `start` to `end` seconds after the session starts, in the
    tenth-of-a-second stretches a Phone sends it in: a tone wherever `script` has its Phone hear someone talk, and
    silence elsewhere."""
    talking = [(said.at, said.at + len(said.words.split()) * WORD_SECONDS) for said in script if said.phone == 1]
    samples = array("h")
    for number in range(round((end - start) * rate)):
        at = start + number / rate
        talks = any(talk_start <= at < talk_end for talk_start, talk_end in talking)
        samples.append(round(10_000 * math.sin(2 * math.pi * 440 * at)) if talks else 0)
    stretch = rate // 10
    return [samples[first : first + stretch] for first in range(0, len(samples), stretch)]


async def send_audio(audio: PhoneConnection, stretches: Sequence[array[int]]) -> None:
    """Sends each of `stretches` on `audio`, numbered from the first, as a Phone sends what it hears."""
    first_sample = 0
    for stretch in stretches:
        await audio.send_bytes(AudioFrame(first_sample, stretch).written())
        first_sample += len(stretch)


async def transcript_of_hosts_phone(
    script: Sequence[Said],
    rate: int,
    seconds: float,
    taps_at: float = 0.0,
    spoken_languages: frozenset[str] = ENGLISH,
) -> tuple[SavedLine, ...]:
    """The Transcript of a session held to `spoken_languages`, whose Host's Phone, heard as `script` says, sends what it
    hears at `rate` from the session's start until `seconds` after it, tapping to record `taps_at` seconds after the
    start."""
    clock = SteppedClock()
    session = SessionApp(FakeListener(script), clock, spoken_languages)
    web = session_gpu(SHARED_SECRET, session)
    async with PhoneConnection(web, ArrivalWithHostPass(await a_host_pass(web)).path) as hosts_phone:
        async with PhoneConnection(web, await hosts_phone_audio_path(web, hosts_phone)) as audio:
            await send_audio(audio, heard_by_hosts_phone(script, rate, 0.0, taps_at))
            await clock.sleep(taps_at)
            await audio.send_json(as_sent(TappedToRecord(rate)))
            await send_audio(audio, heard_by_hosts_phone(script, rate, taps_at, seconds))
    return await session.transcript_so_far()


async def closed_with(phone: PhoneConnection) -> Close:
    """How the session closes `phone`'s connection, before telling it anything."""
    try:
        told = await phone.receive_json()
    except Closed as closed:
        return Close(closed.code)
    raise AssertionError(f"the Phone was told {told} rather than closed")


def words_by_line(transcript: Sequence[SavedLine]) -> list[tuple[int, str]]:
    """Each Saved line's Temporary voice and words, in order."""
    return [(line.voice, " ".join(word.text for word in line.words)) for line in transcript]


def a_session() -> Starlette:
    return session_gpu(SHARED_SECRET, SessionApp(FakeListener([]), SteppedClock(), ENGLISH))


class TestJoining:
    def test_the_hosts_phone_is_told_the_invite_and_a_guests_phone_that_arrives_with_it_is_let_in(self) -> None:
        async def joining() -> None:
            session = a_session()
            async with PhoneConnection(session, ArrivalWithHostPass(await a_host_pass(session)).path) as hosts_phone:
                told = await hosts_phone.receive_json()
                assert told == as_sent(HostsPhone(told["invite"], told["audio_path"]))

                async with PhoneConnection(session, ArrivalWithInvite(told["invite"]).path) as guests_phone:
                    guest_told = await guests_phone.receive_json()
                    assert guest_told == as_sent(GuestsPhone(guest_told["audio_path"]))

        asyncio.run(joining())

    def test_a_host_pass_lets_in_only_the_first_phone_that_arrives_with_it(self) -> None:
        async def joining() -> None:
            session = a_session()
            host_pass = await a_host_pass(session)
            async with PhoneConnection(session, ArrivalWithHostPass(host_pass).path) as hosts_phone:
                await hosts_phone.receive_json()

            async with PhoneConnection(session, ArrivalWithHostPass(host_pass).path) as second_phone:
                assert await closed_with(second_phone) is Close.NOT_LET_IN

        asyncio.run(joining())

    def test_a_phone_that_arrives_with_another_invite_is_refused(self) -> None:
        async def joining() -> None:
            session = a_session()
            async with PhoneConnection(session, ArrivalWithInvite("another-invite").path) as phone:
                assert await closed_with(phone) is Close.NOT_LET_IN

        asyncio.run(joining())


class TestFrontDeskAsks:
    def test_an_ask_with_another_shared_secret_gets_no_host_pass(self) -> None:
        assert asyncio.run(ask_host_pass(a_session(), "another-shared-secret")) is None


class TestTheTranscript:
    def test_a_phones_spoken_words_are_saved_lines_each_credited_to_a_temporary_voice(self) -> None:
        script = [
            Said(phone=1, speaker="Ann", at=1.0, words="good morning everyone"),
            Said(phone=1, speaker="Ann", at=6.0, words="shall we start"),
            Said(phone=1, speaker="Bob", at=12.0, words="sounds good"),
        ]

        transcript = asyncio.run(transcript_of_hosts_phone(script, rate=48_000, seconds=17))

        assert words_by_line(transcript) == [(1, "good morning everyone"), (1, "shall we start"), (2, "sounds good")]

    def test_a_phone_that_sends_at_44_1_khz_is_transcribed_like_one_that_sends_at_48_khz(self) -> None:
        script = [
            Said(phone=1, speaker="Ann", at=1.0, words="good morning everyone"),
            Said(phone=1, speaker="Ann", at=6.0, words="shall we start"),
        ]

        at_44_1_khz = asyncio.run(transcript_of_hosts_phone(script, rate=44_100, seconds=11))
        at_48_khz = asyncio.run(transcript_of_hosts_phone(script, rate=48_000, seconds=11))

        assert at_44_1_khz == at_48_khz
        assert words_by_line(at_44_1_khz) == [(1, "good morning everyone"), (1, "shall we start")]

    def test_a_word_becomes_final_at_the_beat_whose_grid_run_heard_it_in_the_middle_of_its_window(self) -> None:
        # A 4 s window every 2 s: the run at each beat hears mid-window from 3 s to 1 s before the beat. Each word's last
        # 1/64 s is heard as the break after it.
        script = [Said(phone=1, speaker="Ann", at=6.0, words="shall we start")]

        transcript = asyncio.run(transcript_of_hosts_phone(script, rate=48_000, seconds=11))

        assert transcript == (
            SavedLine(
                voice=1,
                words=(
                    Word("shall", start=6.0, end=6.484375, final=8.0),
                    Word("we", start=6.5, end=6.984375, final=8.0),
                    Word("start", start=7.0, end=7.484375, final=10.0),
                ),
            ),
        )

    def test_audio_sent_before_the_phone_taps_to_record_is_not_heard(self) -> None:
        script = [
            Said(phone=1, speaker="Ann", at=1.0, words="before the tap"),
            Said(phone=1, speaker="Ann", at=7.0, words="after it"),
        ]

        transcript = asyncio.run(transcript_of_hosts_phone(script, rate=48_000, seconds=11, taps_at=5.0))

        assert words_by_line(transcript) == [(1, "after it")]

    def test_transcription_is_held_to_the_scripts_of_the_spoken_languages(self) -> None:
        script = [
            # The speech model's likeliest guesses spell this English in Cyrillic letters, its next in Latin ones.
            Said(phone=1, speaker="Ann", at=1.0, words="good morning", first_guess="гоод морнинг"),
            Said(phone=1, speaker="Ann", at=6.0, words="안녕하세요"),
        ]

        in_english = asyncio.run(transcript_of_hosts_phone(script, rate=48_000, seconds=11))
        in_english_and_korean = asyncio.run(
            transcript_of_hosts_phone(
                script, rate=48_000, seconds=11, spoken_languages=frozenset({"eng_Latn", "kor_Hang"})
            )
        )

        assert words_by_line(in_english) == [(1, "good morning")]
        assert words_by_line(in_english_and_korean) == [(1, "good morning"), (1, "안녕하세요")]
