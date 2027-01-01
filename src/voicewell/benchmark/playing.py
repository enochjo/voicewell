import asyncio
import itertools
from array import array
from collections.abc import Mapping, Sequence
from contextlib import AsyncExitStack
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

import numpy as np
import numpy.typing as npt

from voicewell.benchmark import RATE, Caption, MicOff, Played, RoomPhone, ShownIn, Stopped, StoredRoom
from voicewell.played_phone import Phone, arrives, over_the_web
from voicewell.session import Outside, Session
from voicewell.session.ids import TurnId
from voicewell.session.listener import Listener
from voicewell.session.messages import EndSession
from voicewell.session.writer import Writer
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey, SessionKeys
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.languages import SPEAKABLE
from voicewell.shared.serving import listens, port_of, serving
from voicewell.shared.tasks import started

_LONGEST_ROOM = timedelta(hours=1)
_SENT_EVERY_SECONDS = 0.1
_JITTER = np.random.default_rng(0)


async def play(room: StoredRoom, listener: Listener, writer: Writer, *, clock: Clock) -> Played:
    recorded = room.recorded()
    keys = SessionKeys(HostKey("host"), GuestKey("guest"))
    outside = Outside(listener, writer, FakeFrontDesk().reached_by_a_session(), clock)
    session = Session(outside, keys, end_by=clock.now() + _LONGEST_ROOM)
    listening = listens(0)
    connect = over_the_web(f"http://127.0.0.1:{port_of(listening)}", {})
    async with serving(session.web, listening, tls=None), AsyncExitStack() as here:
        running = started(session.run())
        languages = (*SPEAKABLE, *itertools.islice(itertools.cycle(SPEAKABLE), len(recorded.room.phones)))
        phones = [
            await here.enter_async_context(arrives(connect, key=keys.host_key, language=language))
            for language in languages
        ]
        reading = [started(_read_to_the_end(phone, clock)) for phone in phones]
        began = clock.now()
        await asyncio.gather(
            *(
                _Mic(phone, link, began, clock).records(heard)
                for phone, link, heard in zip(
                    phones[len(SPEAKABLE) :], recorded.room.phones, recorded.sound.T, strict=True
                )
            )
        )
        if not await session.caught_up():
            raise Stopped(f"The session ended before {room.name} did, so nothing is kept; its log above says why.")
        await phones[0].says(EndSession())
        await asyncio.gather(*reading, running)
    shown = [_captions(each.result(), session, began=began) for each in reading[: len(SPEAKABLE)]]
    return Played(
        room.name,
        recorded.room.spoken,
        tuple(map(ShownIn, SPEAKABLE, shown)),
        _captions([_as_heard(each, session) for each in reading[0].result()], session, began=began),
    )


@dataclass(frozen=True)
class _Shown:
    turn: TurnId
    voice: int
    caption: str
    at: datetime


async def _read_to_the_end(phone: Phone, clock: Clock) -> Sequence[_Shown]:
    written_at: dict[TurnId, datetime] = {}
    captions: Mapping[TurnId, str] = {}
    screen = phone.screen
    while not screen.ended:
        await phone.is_told()
        before, captions = captions, {bubble.id: bubble.caption for bubble in screen.bubbles}
        written_at |= {bubble: clock.now() for bubble, _ in captions.items() - before.items()}
    return tuple(
        _Shown(bubble.id, voice, bubble.caption, written_at[bubble.id])
        for bubble in screen.bubbles
        if bubble.progress == "written" and (voice := screen.said_by[bubble.id]) is not None
    )


def _as_heard(shown: _Shown, session: Session) -> _Shown:
    return replace(shown, caption=session.was_said(shown.turn).said.words)


def _captions(shown: Sequence[_Shown], session: Session, *, began: datetime) -> tuple[Caption, ...]:
    captions = []
    for each in shown:
        said = session.was_said(each.turn)
        start, end, shown_at = ((at - began).total_seconds() for at in (said.start, said.end, each.at))
        captions.append(Caption(each.voice, each.caption, start, end, shown_at))
    return tuple(sorted(captions, key=lambda caption: caption.start))


@dataclass(frozen=True)
class _Mic:
    phone: Phone
    link: RoomPhone
    began: datetime
    clock: Clock

    async def records(self, sound: npt.NDArray[np.int16]) -> None:
        step = round(_SENT_EVERY_SECONDS * RATE)
        for on in _while_on(self.link.mic_off, samples=len(sound)):
            await self._until(on.start)
            tapped_at = (self.clock.now() - self.began).total_seconds()
            async with self.phone.records(rate=RATE, at=tapped_at) as hears:
                for place in range(on.start, on.stop, step):
                    end = min(on.stop, place + step)
                    await self._until(end)
                    await hears(array("h", sound[place:end].tobytes()))

    async def _until(self, place: int) -> None:
        gone = (self.clock.now() - self.began).total_seconds()
        late = self.link.delay_seconds + _JITTER.uniform(0.0, self.link.jitter_seconds)
        await self.clock.sleep(max(0.0, place / RATE + late - gone))


def _while_on(mic_off: Sequence[MicOff], *, samples: int) -> list[range]:
    off = np.zeros(samples, dtype=bool)
    for each in mic_off:
        off[round(each.start * RATE) : round(each.end * RATE)] = True
    turned = np.flatnonzero(np.diff(off, prepend=True, append=True)).tolist()
    return [range(on_at, off_at) for on_at, off_at in itertools.batched(turned, 2)]
