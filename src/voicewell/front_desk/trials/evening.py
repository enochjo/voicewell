import asyncio
import logging
from collections.abc import Coroutine, Sequence
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import override

import httpx2

from voicewell.front_desk.faked import FakedVoicewell
from voicewell.front_desk.trials.asking import Asking
from voicewell.front_desk.trials.check import Check
from voicewell.front_desk.trials.hosts import Hosts
from voicewell.front_desk.trials.luck import Luck
from voicewell.front_desk.trials.on_a_gpu import MadeUpSessions
from voicewell.front_desk.trials.owner import Owner
from voicewell.front_desk.trials.story import Story
from voicewell.front_desk.website import asks
from voicewell.gpus import Card
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.tasks import Failed, each_answer, tried
from voicewell.shared.wire import read_any_version

log = logging.getLogger(__name__)

_CARDS = (
    Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA"),
    Card("NVIDIA RTX A5000", Decimal("0.5774404761904761904761904762"), 24, "NVIDIA"),
    Card("NVIDIA L4", Decimal("0.98"), 24, "NVIDIA"),
)


class Evening(FakedVoicewell):
    def __init__(self, number: int, disk: Path) -> None:
        self._clock = SteppedClock()
        self.story = Story(self._clock)
        self._luck = luck = Luck(number, self.story)
        self._sessions = MadeUpSessions(self, luck, self.story)
        super().__init__(self._clock, disk, self._sessions.runs)
        asking = Asking(self, self.story)
        self._hosts = Hosts(self._sessions, asking)
        self._owner = Owner(self._sessions, self._hosts)
        self._check = Check(self._sessions, asking)
        self.runpod.offers(*_CARDS)
        self.runpod.has_free(lambda _card: luck.calm or luck.happens(chance=0.8))
        self.runpod.meets(luck.runpods_trouble)
        self.runpod.takes(lambda _ask: luck.runpod_takes())
        self.runpod.shows(luck.shown)
        self.cloudflare.fails(lambda: not luck.calm and luck.happens(chance=0.04))
        self.cloudflare.takes(luck.cloudflare_takes)
        self.cloudflare.serves(self._sessions.is_reached)

    async def play(self) -> int:
        await self._clock.run_until(self._evening())
        return len(self.runpod.gpus)

    async def _evening(self) -> None:
        going_on = [self._front_desk()]
        if self._luck.restless:
            going_on += [self._suppliers(), self._owner.spends_the_evening()]
        if isinstance(await tried(self._goes_on(going_on), if_it_fails="The evening broke off"), Failed):
            self.story.tell("the evening breaks off")
        await self.closes()

    async def _goes_on(self, going_on: Sequence[Coroutine[object, object, None]]) -> None:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(each) for each in going_on]
            await self._until_all_is_over()
            for task in tasks:
                task.cancel()

    async def _until_all_is_over(self) -> None:
        await each_answer(*(self._hosts.spends_the_evening(host) for host in self._hosts.every))
        self.story.tell("everyone goes home, and nothing fails any more")
        self._luck.calm = True
        self.stripe.answers_again()
        await self._clock.sleep(timedelta(hours=4))
        await self._check.everything(self._hosts.every)
        if left := self.owner_runs("voices"):
            self.story.fault(f"every Account is deleted, and there is still {left}")

    async def _front_desk(self) -> None:
        random = self._luck.random
        while True:
            await self.opens()
            await self._clock.sleep(timedelta(seconds=random.expovariate(1 / self._luck.stays_up)))
            if self._luck.calm:
                return
            await self.closes()
            down = random.uniform(1, 40) if self._luck.happens(chance=0.7) else random.uniform(40, 400)
            self._luck.goes_out(down)
            self.story.tell(f"the Front desk stops for {down:.0f} s")
            await self._clock.sleep(timedelta(seconds=down))
            self.story.tell("the Front desk is up again")

    async def _suppliers(self) -> None:
        random = self._luck.random
        while True:
            await self._clock.sleep(timedelta(seconds=random.expovariate(1 / 2400)))
            if self._luck.calm:
                return
            random.choice((self.stripe.goes_out_of_reach, self.stripe.loses_its_answers))()
            away = random.uniform(5, 360)
            self._luck.runpod_goes_out(away)
            self.story.tell(f"RunPod and Stripe are out of reach for {away:.0f} s")
            await self._clock.sleep(timedelta(seconds=away))
            self.stripe.answers_again()

    @override
    async def carried(self, request: httpx2.Request) -> httpx2.Response:
        asked_lost, answer_lost = (self._luck.loses_an_ask() for _ in range(2))
        if not self.is_open or asked_lost:
            await self._clock.sleep(timedelta(seconds=self._luck.random.choice((0.1, 10))))
            raise httpx2.ConnectError("the ask was lost")
        asked_at = self._clock.now()
        answer = await tried(super().carried(request), if_it_fails=f"the Front desk failed {request.url.path}")
        if isinstance(answer, Failed):
            self.story.fault(f"the Front desk failed {request.url.path}, as its log says")
            return httpx2.Response(500)
        if request.url.path == asks.START_SESSION.path:
            self._sessions.by_key[read_any_version(request.content.decode(), asks.StartSession).host_key].starts(
                asked_at
            )
        if self._clock.now() != asked_at:
            self.story.fault(f"{request.url.path} kept its asker waiting on the network")
        if answer_lost:
            raise httpx2.ReadTimeout("the answer was lost")
        return answer
