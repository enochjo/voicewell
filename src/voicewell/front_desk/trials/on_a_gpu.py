import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx2

from voicewell.front_desk.faked import FakedVoicewell, Line
from voicewell.front_desk.trials.asking import Host, unless_lost
from voicewell.front_desk.trials.luck import Luck
from voicewell.front_desk.trials.story import Story
from voicewell.shared.desk_link import EnrolledVoice, HaikuUse, HostKey, Orders, SessionOrder, VoiceId, keep_calling_in
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import read_settings
from voicewell.shared.tasks import first_done

_NO_HAIKU = HaikuUse("claude-haiku-5-5", 0, 0)


@dataclass
class MadeUpSession:
    host: Host
    group: str
    started_at: datetime | None = None
    hosted: bool = False
    end_asked_at: datetime | None = None
    end_answered_at: datetime | None = None
    live_at: datetime | None = None
    ended_at: datetime | None = None
    end_heard: bool = False
    told_at: datetime | None = None
    failed_at: datetime | None = None
    cut_off_at: datetime | None = None
    was_alone: bool = False
    haiku: HaikuUse = _NO_HAIKU


class MadeUpSessions:
    def __init__(self, voicewell: FakedVoicewell, luck: Luck, story: Story) -> None:
        self.voicewell = voicewell
        self.luck = luck
        self._random = luck.random
        self.story = story
        self._clock = story.clock
        self.by_key: dict[HostKey, MadeUpSession] = {}
        self._running: dict[HostKey, asyncio.Future[datetime]] = {}
        self._serving: dict[str, HostKey] = {}

    def is_reached(self, name: str) -> bool:
        if (key := self._serving.get(name)) is None:
            return False
        if self.by_key[key].live_at is None:
            self.by_key[key].live_at = self._clock.now()
            self.story.tell(f"{name} is live")
        return True

    def is_ended_in_itself(self, key: HostKey) -> None:
        ended = self._running.get(key)
        if ended is not None and not ended.done():
            session = self.by_key[key]
            session.end_asked_at = session.end_asked_at or self._clock.now()
            ended.set_result(self._clock.now())

    async def runs(self, settings: Mapping[str, str]) -> None:
        order = read_settings(settings, SessionOrder)
        stays_seconds = int(settings["STAYS_SECONDS_AFTER_FAILING"])
        session = self.by_key[order.host_key]
        name = next(
            gpu.name for gpu in self.voicewell.runpod.gpus if gpu.settings["SESSION_SECRET"] == order.session_secret
        )
        try:
            await self._clock.sleep(self._random.uniform(10, 60))
            if not await self._code_fetched(settings):
                session.failed_at = self._clock.now()
                self.story.tell(f"{name} gets no code")
                await self._clock.sleep(stays_seconds)
                return
            await self._clock.sleep(self._random.uniform(60, 200) if self._random.random() < 0.95 else 700)
            if self._random.random() < self.luck.fails:
                session.failed_at = self._clock.now()
                self.story.tell(f"{name} fails to start")
                await self._clock.sleep(stays_seconds)
                return
            self._serving[name] = order.host_key
            await self._serves(name, order, session)
        except asyncio.CancelledError:
            if session.ended_at is None and session.failed_at is None:
                session.cut_off_at = self._clock.now()
            self.story.tell(f"the GPU of {name} is ended")
            raise
        finally:
            self._serving.pop(name, None)
            self._running.pop(order.host_key, None)

    async def _code_fetched(self, settings: Mapping[str, str]) -> bool:
        name, value = settings["CODE_HEADER"].split(": ")
        for wait in (1, 2, 4, 8, 16, 32):
            asked = httpx2.Request("GET", settings["CODE_ADDRESS"], headers={name: value})
            answer = await unless_lost(Line(self.voicewell).handle_async_request(asked))
            if answer is not None and answer.status_code == 200:
                return True
            await self._clock.sleep(wait)
        return False

    async def _serves(self, name: str, order: SessionOrder, session: MadeUpSession) -> None:
        ended = self._running[order.host_key] = asyncio.get_running_loop().create_future()
        line = Line(self.voicewell)

        def told(orders: Orders) -> None:
            if orders.end and not ended.done():
                session.told_at = self._clock.now()
                self.story.tell(f"{name} is told to end")
                ended.set_result(self._clock.now())

        front_desk = FrontDeskOverTheWeb(order, lambda: line)
        async with asyncio.TaskGroup() as group:
            calling = group.create_task(keep_calling_in(front_desk, self._clock, lambda: session.haiku, ended, told))
            try:
                ends_itself_at = self._clock.now() + timedelta(minutes=self._random.expovariate(1 / 60))
                fails_at = self._clock.now() + timedelta(minutes=self._random.uniform(0, 30))
                fails, spends = self._random.random() < self.luck.fails, self._random.choice((100, 2_000, 100_000))
                while not ended.done():
                    await self._clock.sleep(5)
                    if ended.done():
                        break
                    if session.live_at is not None:
                        read, wrote = self._random.randint(0, spends), self._random.randint(0, spends) // 5
                        session.haiku = session.haiku.and_more(read, output_tokens=wrote)
                    if self._clock.now() >= min(ends_itself_at, order.end_by):
                        self.story.tell(f"{name} ends by itself")
                        ended.set_result(self._clock.now())
                    if fails and self._clock.now() >= fails_at:
                        if self._random.random() < 0.5:
                            session.failed_at = self._clock.now()
                            self.story.tell(f"{name} fails")
                            return
                        session.was_alone, line.cut = True, not line.cut
                        fails_at += timedelta(minutes=self._random.uniform(1, 30))
                        self.story.tell(f"{name} is {'cut off from' if line.cut else 'back with'} the Front desk")
                session.ended_at = ended.result()
                await first_done(calling, self._clock.sleep(240))
                session.end_heard = calling.done()
                self.story.tell(
                    f"{name} has ended, and the Front desk {'knows' if session.end_heard else 'never heard'}"
                )
                await front_desk.keep_voice(EnrolledVoice(VoiceId(name), "Ann", (0.5, 0.25)))
                await self._clock.sleep(self._random.uniform(0, 10))
            finally:
                calling.cancel()
