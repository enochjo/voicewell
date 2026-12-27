import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import numpy.typing as npt
import soundfile
import torch
import uvicorn
import websockets
from starlette.applications import Starlette

from voicewell.benchmark import Caption, Played, Room, RoomPhone, Screen
from voicewell.session import Outside, Session, shipped_config
from voicewell.session.hearing import Listener
from voicewell.session.hearing.build import RATE
from voicewell.session.hearing.listener import DiarizerStep, Heard, Streaming, Stretch
from voicewell.session.phones.captions.writer import Writer
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    Bubble,
    BubbleGone,
    HostsCredits,
    LanguageChosen,
    LetIn,
    SessionEnded,
    SessionLanguages,
    TappedToRecord,
    ToPhone,
    VoiceJoined,
    VoiceNamed,
    VoicesNotRead,
)
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import (
    EnrolledVoice,
    GuestKey,
    HostKey,
    Orders,
    SessionNow,
    SessionOrder,
    VoiceForgotten,
    VoiceId,
)
from voicewell.shared.languages import SPEAKABLE
from voicewell.shared.tasks import started, stopped
from voicewell.shared.wire import read_any_version, read_exactly, written

_LONGEST_ROOM = timedelta(hours=1)
_SENT_EVERY_SECONDS = 0.1
_OFF_FOR_SECONDS = 2.0
_WAITS_AFTER_THE_LAST_WORD = 12.0
_JITTER = np.random.default_rng(0)


async def play(room: Path, listener: Listener, writer: Writer, *, clock: Clock) -> Played:
    recorded = read_any_version(room.with_suffix(".json").read_text(), Room)
    sound, rate = soundfile.read(room.with_suffix(".flac"), dtype="int16", always_2d=True)
    noting = _Noting(listener)
    order = SessionOrder("", "", HostKey("host"), GuestKey("guest"), clock.now() + _LONGEST_ROOM, "", "")
    session_began = clock.now()
    session = Session(Outside(noting, writer, _NoFrontDesk(), clock), order, shipped_config())
    async with _served(session, clock) as address:
        readers = [_Reader(address, language=language, clock=clock) for language in SPEAKABLE]
        phones = [
            _Reader(address, language=SPEAKABLE[number % len(SPEAKABLE)], clock=clock)
            for number in range(sound.shape[1])
        ]
        reading = [started(each.read()) for each in (*readers, *phones)]
        for each in (*readers, *phones):
            await each.is_in.wait()
        began = clock.now()
        await asyncio.gather(
            *(
                _Mic(phone, link, rate, began, clock).records(sound[:, number])
                for number, (phone, link) in enumerate(zip(phones, recorded.phones, strict=True))
            )
        )
        await clock.sleep(_WAITS_AFTER_THE_LAST_WORD)
        await stopped(reading)
    screens = tuple(Screen(each.language, noting.captions(each.shown, session_began, began=began)) for each in readers)
    return Played(room.stem, recorded.spoken, screens)


@asynccontextmanager
async def _served(session: Session, clock: Clock) -> AsyncGenerator[str, None]:
    web = Starlette(routes=session.routes)
    server = uvicorn.Server(uvicorn.Config(web, port=0, log_level="warning", timeout_graceful_shutdown=1))
    serving, running = started(server.serve()), started(session.run())
    for _tenth in range(100):
        if not server.started:
            await clock.sleep(0.1)
    try:
        yield f"ws://localhost:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        await serving
        await stopped([running])


@dataclass(frozen=True)
class _Shown:
    bubble: Bubble
    at: datetime


class _Reader:
    def __init__(self, address: str, *, language: str, clock: Clock) -> None:
        self.address = address
        self.language = language
        self.audio_key = ""
        self.is_in = asyncio.Event()
        self._clock = clock
        self._shown: dict[int, _Shown] = {}

    @property
    def shown(self) -> Sequence[_Shown]:
        return tuple(
            shown for shown in self._shown.values() if not (shown.bubble.speaking or shown.bubble.not_captioned)
        )

    async def read(self) -> None:
        async with websockets.connect(self.address + TEXT_PATH) as text:
            await text.send(written(Arrived("guest")))
            await text.send(written(LanguageChosen(self.language)))
            async for received in text:
                message = read_exactly(str(received), ToPhone)
                assert message is not None, f"a Phone page can't read {received!r}"
                self._told(message)

    def _told(self, message: ToPhone) -> None:
        match message:
            case LetIn(audio_key):
                self.audio_key = audio_key
                self.is_in.set()
            case Bubble():
                self._show(message)
            case VoiceJoined(voice, into):
                for bubble in [each.bubble for each in self._shown.values() if each.bubble.voice == voice]:
                    self._show(replace(bubble, voice=into))
            case BubbleGone(bubble_id):
                self._shown.pop(bubble_id, None)
            case VoiceNamed() | SessionLanguages() | VoicesNotRead() | HostsCredits() | SessionEnded():
                pass

    def _show(self, bubble: Bubble) -> None:
        was = self._shown.get(bubble.id)
        unchanged = was is not None and was.bubble.final == bubble.final
        self._shown[bubble.id] = _Shown(bubble, was.at if was is not None and unchanged else self._clock.now())


@dataclass(frozen=True)
class _Mic:
    phone: _Reader
    link: RoomPhone
    rate: int
    began: datetime
    clock: Clock

    async def records(self, sound: npt.NDArray[np.int16]) -> None:
        step = round(_SENT_EVERY_SECONDS * self.rate)
        for on in _while_on(sound, self.rate):
            await self._until(on.start)
            async with websockets.connect(self.phone.address + AUDIO_PATH) as audio:
                tapped_at = (self.clock.now() - self.began).total_seconds()
                await audio.send(written(TappedToRecord(self.phone.audio_key, self.rate, tapped_at, None)))
                for place in range(on.start, on.stop, step):
                    await self._until(min(on.stop, place + step))
                    await audio.send(sound[place : min(on.stop, place + step)].tobytes())

    async def _until(self, place: int) -> None:
        gone = (self.clock.now() - self.began).total_seconds()
        late = self.link.delay_seconds + _JITTER.uniform(0.0, self.link.jitter_seconds)
        await self.clock.sleep(max(0.0, place / self.rate + late - gone))


def _while_on(sound: npt.NDArray[np.int16], rate: int) -> list[range]:
    heard = np.flatnonzero(sound)
    breaks = np.flatnonzero(np.diff(heard) > _OFF_FOR_SECONDS * rate)
    firsts, lasts = [heard[0], *heard[breaks + 1]], [*heard[breaks], heard[-1]]
    return [range(int(first), int(last)) for first, last in zip(firsts, lasts, strict=True)]


class _Noting:
    def __init__(self, listener: Listener) -> None:
        self._listener = listener
        self.settled_turns: dict[int, tuple[Stretch, Heard]] = {}

    @property
    def streaming(self) -> Streaming:
        return self._listener.streaming

    def forget(self, phone: str) -> None:
        self._listener.forget(phone)

    async def who_talks(self, steps: Sequence[DiarizerStep]) -> list[torch.Tensor]:
        return await self._listener.who_talks(steps)

    async def live(self, stretches: Sequence[Stretch]) -> list[Heard]:
        return await self._listener.live(stretches)

    async def settled(self, turns: Sequence[Sequence[Stretch]]) -> list[Heard]:
        heard = await self._listener.settled(turns)
        self.settled_turns |= {turn[0].turn: (turn[0], each) for turn, each in zip(turns, heard, strict=True)}
        return heard

    def captions(self, screen: Sequence[_Shown], session_began: datetime, *, began: datetime) -> tuple[Caption, ...]:
        captions = []
        for shown in screen:
            stretch, heard = self.settled_turns[shown.bubble.id]
            start = stretch.starts_at - (began - session_began).total_seconds()
            captions.append(
                Caption(
                    shown.bubble.voice or 0,
                    " ".join(shown.bubble.final),
                    (*heard.other_hearings, heard.words),
                    start,
                    start + len(stretch.samples) / RATE,
                    (shown.at - began).total_seconds(),
                )
            )
        return tuple(sorted(captions, key=lambda caption: caption.start))


class _NoFrontDesk:
    async def call_in(self, _now: SessionNow) -> Orders:
        return Orders(credits_low=False, end=False)

    async def voices(self) -> tuple[EnrolledVoice, ...]:
        return ()

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice:
        return voice

    async def forget_voice(self, _voice_id: VoiceId) -> VoiceForgotten:
        return VoiceForgotten()
