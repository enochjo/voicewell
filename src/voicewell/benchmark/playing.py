import asyncio
import itertools
from array import array
from collections.abc import Mapping, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import numpy.typing as npt
import soundfile
import torch
from starlette.applications import Starlette

from voicewell.benchmark import Caption, Played, Room, RoomPhone, ShownIn
from voicewell.played_phone import Phone, arrives
from voicewell.session import Outside, Session
from voicewell.session.config import Config
from voicewell.session.hearing import Listener
from voicewell.session.hearing.build import RATE
from voicewell.session.hearing.listener import DiarizerStep, Heard, Streaming, Stretch
from voicewell.session.phones.captions.writer import Writer
from voicewell.session.phones.messages import Bubble, EndSession
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey, SessionOrder
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.languages import SPEAKABLE
from voicewell.shared.serving import listens, port_of, serving
from voicewell.shared.tasks import started
from voicewell.shared.wire import read_any_version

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
    address = f"http://127.0.0.1:{port_of(listening)}"
    async with serving(Starlette(routes=session.routes), listening), AsyncExitStack() as here:
        running = started(session.run())
        languages = (*SPEAKABLE, *itertools.islice(itertools.cycle(SPEAKABLE), len(recorded.phones)))
        phones = [
            await here.enter_async_context(arrives(address, key=order.host_key, language=language, headers={}))
            for language in languages
        ]
        reading = [started(_read_to_the_end(phone, clock)) for phone in phones]
        began = clock.now()
        await asyncio.gather(
            *(
                _Mic(phone, link, rate, began, clock).records(heard)
                for phone, link, heard in zip(phones[len(SPEAKABLE) :], recorded.phones, sound.T, strict=True)
            )
        )
        await session.caught_up()
        await phones[0].says(EndSession())
        await asyncio.gather(*reading, running)
    shown = (noting.captions(each.result(), session_began, began=began) for each in reading[: len(SPEAKABLE)])
    return Played(room.stem, recorded.spoken, tuple(map(ShownIn, SPEAKABLE, shown)))


@dataclass(frozen=True)
class _Shown:
    bubble: Bubble
    at: datetime


async def _read_to_the_end(phone: Phone, clock: Clock) -> Sequence[_Shown]:
    written_at: dict[int, datetime] = {}
    captions: Mapping[int, str] = {}
    while not phone.screen.ended:
        await phone.is_told()
        before, captions = captions, {bubble.id: bubble.caption for bubble in phone.screen.bubbles}
        written_at |= {bubble: clock.now() for bubble, _ in captions.items() - before.items()}
    return tuple(
        _Shown(bubble, written_at[bubble.id])
        for bubble in phone.screen.bubbles
        if not (bubble.speaking or bubble.not_captioned)
    )


@dataclass(frozen=True)
class _Mic:
    phone: Phone
    link: RoomPhone
    rate: int
    began: datetime
    clock: Clock

    async def records(self, sound: npt.NDArray[np.int16]) -> None:
        step = round(_SENT_EVERY_SECONDS * self.rate)
        for on in _while_on(sound, self.rate):
            await self._until(on.start)
            tapped_at = (self.clock.now() - self.began).total_seconds()
            async with self.phone.records(rate=self.rate, at=tapped_at) as hears:
                for place in range(on.start, on.stop, step):
                    end = min(on.stop, place + step)
                    await self._until(end)
                    await hears(array("h", sound[place:end].tobytes()))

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
            start = stretch.starts_at - (began - session_began).total_seconds()
            captions.append(
                Caption(
                    shown.bubble.voice or 0,
                    shown.bubble.caption,
                    (*heard.other_hearings, heard.words),
                    start,
                    start + len(stretch.samples) / RATE,
                    (shown.at - began).total_seconds(),
                )
            )
        return tuple(sorted(captions, key=lambda caption: caption.start))
