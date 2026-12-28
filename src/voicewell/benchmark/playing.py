import asyncio
import itertools
from array import array
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import numpy.typing as npt
import soundfile
import torch
import websockets
from starlette.applications import Starlette

from voicewell.benchmark import Caption, Played, Room, RoomPhone, ShownIn
from voicewell.faked_voicewell.bubbles import follow_bubbles
from voicewell.faked_voicewell.web import listens, port_of, serving
from voicewell.session import Outside, Session
from voicewell.session.config import Config
from voicewell.session.hearing import Listener
from voicewell.session.hearing.build import RATE
from voicewell.session.hearing.listener import DiarizerStep, Heard, Streaming, Stretch
from voicewell.session.phones.captions.writer import Writer
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    Bubble,
    EndSession,
    LanguageChosen,
    LetIn,
    SessionEnded,
    TappedToRecord,
    ToPhone,
    sound_sent,
)
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey, SessionOrder
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.languages import SPEAKABLE
from voicewell.shared.tasks import started
from voicewell.shared.wire import read_any_version, read_exactly, written

_LONGEST_ROOM = timedelta(hours=1)
_SENT_EVERY_SECONDS = 0.1
_OFF_FOR_SECONDS = 2.0
_JITTER = np.random.default_rng(0)


async def play(room: Path, listener: Listener, writer: Writer, *, config: Config, clock: Clock) -> Played:
    recorded = read_any_version(room.with_suffix(".json").read_text(), Room)
    sound, rate = soundfile.read(room.with_suffix(".flac"), dtype="int16", always_2d=True)
    noting = _Noting(listener)
    session_began = clock.now()
    order = SessionOrder("", "", HostKey("host"), GuestKey("guest"), session_began + _LONGEST_ROOM, "", "")
    session = Session(Outside(noting, writer, FakeFrontDesk(), clock), order, config)
    listening = listens(0)
    address = f"ws://127.0.0.1:{port_of(listening)}"
    async with serving(Starlette(routes=session.routes), listening):
        running = started(session.run())
        reading = [_Phone(address, order.host_key, language=language, clock=clock) for language in SPEAKABLE]
        recording = [
            _Phone(address, order.host_key, language=language, clock=clock)
            for language, _ in zip(itertools.cycle(SPEAKABLE), recorded.phones, strict=False)
        ]
        following = [started(each.follows_the_session()) for each in (*reading, *recording)]
        await asyncio.gather(*(each.is_in.wait() for each in (*reading, *recording)))
        began = clock.now()
        await asyncio.gather(
            *(
                _Mic(phone, link, rate, began, clock).records(heard)
                for phone, link, heard in zip(recording, recorded.phones, sound.T, strict=True)
            )
        )
        await session.caught_up()
        await reading[0].ends_the_session()
        await asyncio.gather(*following, running)
    shown = tuple(ShownIn(each.language, noting.captions(each.shown, session_began, began=began)) for each in reading)
    return Played(room.stem, recorded.spoken, shown)


@dataclass(frozen=True)
class _Shown:
    bubble: Bubble
    at: datetime


class _Phone:
    def __init__(self, address: str, key: HostKey, *, language: str, clock: Clock) -> None:
        self.address = address
        self.language = language
        self.audio_key = ""
        self.is_in = asyncio.Event()
        self._key = key
        self._clock = clock
        self._text: websockets.ClientConnection
        self._bubbles: dict[int, Bubble] = {}
        self._written_at: dict[int, datetime] = {}

    @property
    def shown(self) -> Sequence[_Shown]:
        return tuple(
            _Shown(bubble, self._written_at[bubble.id])
            for bubble in self._bubbles.values()
            if not (bubble.speaking or bubble.not_captioned)
        )

    async def follows_the_session(self) -> None:
        async with websockets.connect(self.address + TEXT_PATH) as self._text:
            await self._text.send(written(Arrived(self._key)))
            await self._text.send(written(LanguageChosen(self.language)))
            async for received in self._text:
                message = read_exactly(str(received), ToPhone)
                assert message is not None, f"a Phone page can't read {received!r}"
                if isinstance(message, SessionEnded):
                    return
                if isinstance(message, LetIn):
                    self.audio_key = message.audio_key
                    self.is_in.set()
                self._show(message)

    async def ends_the_session(self) -> None:
        await self._text.send(written(EndSession()))

    def _show(self, message: ToPhone) -> None:
        before = dict(self._bubbles)
        follow_bubbles(self._bubbles, message)
        for bubble in self._bubbles.values():
            if bubble.id not in before or before[bubble.id].final != bubble.final:
                self._written_at[bubble.id] = self._clock.now()


@dataclass(frozen=True)
class _Mic:
    phone: _Phone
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
                    piece = sound[place : min(on.stop, place + step)]
                    await audio.send(sound_sent(array("h", piece.tobytes())))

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
        self.settled_turns |= {turn[0].turn: (turn[-1], each) for turn, each in zip(turns, heard, strict=True)}
        return heard

    def captions(
        self, shown_on_a_phone: Sequence[_Shown], session_began: datetime, *, began: datetime
    ) -> tuple[Caption, ...]:
        captions = []
        for shown in shown_on_a_phone:
            stretch, heard = self.settled_turns[shown.bubble.id]
            assert shown.bubble.voice is not None, "a settled Turn has a Voice"
            start = stretch.starts_at - (began - session_began).total_seconds()
            captions.append(
                Caption(
                    shown.bubble.voice,
                    " ".join(shown.bubble.final),
                    (*heard.other_hearings, heard.words),
                    start,
                    start + len(stretch.samples) / RATE,
                    (shown.at - began).total_seconds(),
                )
            )
        return tuple(sorted(captions, key=lambda caption: caption.start))
