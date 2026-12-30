import asyncio
from collections.abc import Mapping
from datetime import datetime, timedelta

import httpx2

from voicewell.front_desk.faked import FakedVoicewell, Line
from voicewell.front_desk.sessions import StartSettings
from voicewell.front_desk.trials.asking import Host, unless_lost
from voicewell.front_desk.trials.luck import Luck
from voicewell.front_desk.trials.story import Story
from voicewell.gpus import CodeSettings
from voicewell.shared.desk_link import (
    HAIKU,
    EnrolledVoice,
    HaikuUse,
    HostKey,
    Orders,
    SessionOrder,
    VoiceId,
    keep_calling_in,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.names import MadeName
from voicewell.shared.settings import read_settings
from voicewell.shared.tasks import Failed, first_done


class MadeUpSession:
    def __init__(self, host: Host, group: MadeName) -> None:
        self.host = host
        self.group = group
        self.started_at: datetime | None = None
        self.hosted = False
        self.end_asked_at: datetime | None = None
        self.end_answered_at: datetime | None = None
        self.live_at: datetime | None = None
        self.ended_at: datetime | None = None
        self.end_heard = False
        self.told_at: datetime | None = None
        self.failed_at: datetime | None = None
        self.cut_off_at: datetime | None = None
        self.was_alone = False
        self.haiku = HaikuUse(HAIKU, 0, output_tokens=0)

    def starts(self, at: datetime) -> None:
        self.started_at = self.started_at or at

    def is_hosted(self) -> None:
        self.hosted = True

    def is_asked_to_end(self, at: datetime) -> None:
        self.end_asked_at = self.end_asked_at or at

    def is_said_to_end(self, at: datetime) -> None:
        self.end_answered_at = self.end_answered_at or at

    def goes_live(self, at: datetime) -> None:
        self.live_at = at

    def is_told_to_end(self, at: datetime) -> None:
        self.told_at = at

    def ends(self, at: datetime) -> None:
        self.ended_at = at

    def is_known_to_have_ended(self) -> None:
        self.end_heard = True

    def fails(self, at: datetime) -> None:
        self.failed_at = at

    def loses_its_gpu(self, at: datetime) -> None:
        if self.ended_at is None and self.failed_at is None:
            self.cut_off_at = at

    def is_left_alone(self) -> None:
        self.was_alone = True

    def spends(self, input_tokens: int, *, output_tokens: int) -> None:
        self.haiku = self.haiku.and_more(input_tokens, output_tokens=output_tokens)


class MadeUpSessions:
    def __init__(self, voicewell: FakedVoicewell, luck: Luck, story: Story) -> None:
        self.voicewell = voicewell
        self.luck = luck
        self.story = story
        self.by_key: dict[HostKey, MadeUpSession] = {}
        self._serving: dict[HostKey, _OnItsGpu] = {}

    def is_reached(self, name: str) -> bool:
        reached = next((each for each in self._serving.values() if each.name == name), None)
        if reached is None:
            return False
        reached.is_reached()
        return True

    def is_ended_in_itself(self, key: HostKey) -> None:
        if key in self._serving:
            self._serving[key].is_ended_in_itself()

    async def runs(self, settings: Mapping[str, str]) -> None:
        order = read_settings(settings, SessionOrder)
        its_gpu = _OnItsGpu(self, order, settings)
        try:
            if await its_gpu.starts():
                self._serving[order.host_key] = its_gpu
                await its_gpu.serves()
        except asyncio.CancelledError:
            its_gpu.is_lost()
            raise
        finally:
            self._serving.pop(order.host_key, None)


class _OnItsGpu:
    def __init__(self, sessions: MadeUpSessions, order: SessionOrder, settings: Mapping[str, str]) -> None:
        self.name = next(
            gpu.name for gpu in sessions.voicewell.runpod.gpus if read_settings(gpu.settings, SessionOrder) == order
        )
        self._session = sessions.by_key[order.host_key]
        self._end_by = order.end_by
        self._settings = settings
        self._luck = sessions.luck
        self._random = sessions.luck.random
        self._story = sessions.story
        self._clock = sessions.story.clock
        self._line = Line(sessions.voicewell)
        self._front_desk = FrontDeskOverTheWeb(order, lambda: self._line)
        self._ended: asyncio.Future[datetime] = asyncio.get_running_loop().create_future()

    def is_reached(self) -> None:
        if self._session.live_at is None:
            self._session.goes_live(self._clock.now())
            self._story.tell(f"{self.name} is live")

    def is_ended_in_itself(self) -> None:
        if not self._ended.done():
            self._session.is_asked_to_end(self._clock.now())
            self._ended.set_result(self._clock.now())

    def is_lost(self) -> None:
        self._session.loses_its_gpu(self._clock.now())
        self._story.tell(f"the GPU of {self.name} is ended")

    async def starts(self) -> bool:
        wrong = await self._what_goes_wrong_at_its_start()
        if wrong is None:
            return True
        self._session.fails(self._clock.now())
        self._story.tell(f"{self.name} {wrong}")
        await self._clock.sleep(
            timedelta(seconds=read_settings(self._settings, StartSettings).stays_seconds_after_failing)
        )
        return False

    async def _what_goes_wrong_at_its_start(self) -> str | None:
        await self._clock.sleep(timedelta(seconds=self._random.uniform(10, 60)))
        if not await self._code_fetched():
            return "gets no code"
        await self._clock.sleep(
            timedelta(seconds=self._random.uniform(60, 200) if self._luck.happens(chance=0.95) else 700)
        )
        return "fails to start" if self._luck.happens(chance=self._luck.fails) else None

    async def _code_fetched(self) -> bool:
        code = read_settings(self._settings, CodeSettings)
        name, value = code.code_headers.split(": ")
        for wait_seconds in (1, 2, 4, 8, 16, 32):
            asked = httpx2.Request("GET", code.code_address, headers={name: value})
            answer = await unless_lost(self._line.handle_async_request(asked))
            if not isinstance(answer, Failed) and answer.status_code == httpx2.codes.OK:
                return True
            await self._clock.sleep(timedelta(seconds=wait_seconds))
        return False

    async def serves(self) -> None:
        async with asyncio.TaskGroup() as group:
            calling = group.create_task(
                keep_calling_in(
                    self._front_desk, self._clock, lambda: self._session.haiku, ended=self._ended, told=self._told
                )
            )
            try:
                if await self._goes_on_to_its_end():
                    await self._says_it_ended(calling)
            finally:
                calling.cancel()

    def _told(self, orders: Orders) -> None:
        if orders.end and not self._ended.done():
            self._session.is_told_to_end(self._clock.now())
            self._story.tell(f"{self.name} is told to end")
            self._ended.set_result(self._clock.now())

    async def _goes_on_to_its_end(self) -> bool:
        ends_itself_at = self._clock.now() + timedelta(minutes=self._random.expovariate(1 / 60))
        fails_at = self._clock.now() + timedelta(minutes=self._random.uniform(0, 30))
        has_trouble, spends = self._luck.happens(chance=self._luck.fails), self._random.choice((100, 2_000, 100_000))
        while not self._ended.done():
            await self._clock.sleep(timedelta(seconds=5))
            if self._ended.done():
                break
            if self._session.live_at is not None:
                read, wrote = self._random.randint(0, spends), self._random.randint(0, spends) // 5
                self._session.spends(read, output_tokens=wrote)
            if self._clock.now() >= min(ends_itself_at, self._end_by):
                self._story.tell(f"{self.name} ends by itself")
                self._ended.set_result(self._clock.now())
            if has_trouble and self._clock.now() >= fails_at:
                if self._luck.happens(chance=0.5):
                    self._session.fails(self._clock.now())
                    self._story.tell(f"{self.name} fails")
                    return False
                fails_at += timedelta(minutes=self._random.uniform(1, 30))
                self._is_cut_off_or_mended()
        return True

    def _is_cut_off_or_mended(self) -> None:
        self._session.is_left_alone()
        self._line.cut = not self._line.cut
        self._story.tell(f"{self.name} is {'cut off from' if self._line.cut else 'back with'} the Front desk")

    async def _says_it_ended(self, calling: asyncio.Task[None]) -> None:
        self._session.ends(self._ended.result())
        await first_done(calling, self._clock.sleep(timedelta(seconds=240)))
        if calling.done():
            self._session.is_known_to_have_ended()
        self._story.tell(
            f"{self.name} has ended, and the Front desk {'knows' if self._session.end_heard else 'never heard'}"
        )
        await self._clock.sleep(timedelta(seconds=self._random.uniform(0, 10)))
        kept = await self._front_desk.keep_voice(EnrolledVoice(VoiceId(self.name), "Ann", (0.5, 0.25)))
        if isinstance(kept, Failed):
            self._story.tell(f"{self.name} couldn't have a voice kept")
