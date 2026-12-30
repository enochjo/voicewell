from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from random import Random

from voicewell.front_desk.trials.story import Story
from voicewell.gpus import LEFT_OUT_FOR, GpuState, RentedGpu
from voicewell.gpus.runpod import GpuId
from voicewell.gpus.runpod.fake import Trouble

_LEFT_OUT_AT_MOST = LEFT_OUT_FOR - timedelta(seconds=20)
_AN_ASK_OUT = timedelta(seconds=30)


@dataclass(frozen=True)
class Out:
    since: datetime
    till: datetime


@dataclass(frozen=True)
class _Spell:
    since: datetime
    till: datetime
    is_left_out: bool


class Luck:
    def __init__(self, number: int, story: Story) -> None:
        self._story = story
        self._clock = story.clock
        self.random = Random(number)
        self.lost = self.random.choice((0, 0.02, 0.1, 0.25))
        self.fails = self.random.choice((0, 0.1, 0.4))
        self._slow = self.random.choice((0.05, 0.6))
        self.stays_up = self.random.choice((300, 3600))
        self.waits = self.random.choice((20, 600))
        self.rents_unsaid = self.happens(chance=0.05)
        self.restless = self.happens(chance=0.85)
        self.calm = not self.restless
        self._out: list[Out] = []
        self._runpod_back_at = self._clock.now()
        self._spells: dict[GpuId, list[_Spell]] = {}

    def happens(self, *, chance: float) -> bool:
        return self.random.random() < chance

    def goes_out(self, seconds: float) -> None:
        self._out.append(Out(self._clock.now(), till=self._clock.now() + timedelta(seconds=seconds)))

    def runpod_goes_out(self, seconds: float) -> None:
        self.goes_out(seconds)
        self._runpod_back_at = self._clock.now() + timedelta(seconds=seconds)

    def out_between(self, since: datetime, *, until: datetime) -> list[Out]:
        return [out for out in self._out if out.since <= until and out.till > since]

    def loses_an_ask(self) -> bool:
        return not self.calm and self.happens(chance=self.lost)

    def runpods_trouble(self, ask: str) -> Trouble | None:
        if self.calm:
            return None
        away = self._clock.now() < self._runpod_back_at
        if ask == "rent" and self.rents_unsaid:
            self.goes_out(_AN_ASK_OUT.total_seconds())
            return Trouble.ANSWER_LOST
        if not (away or self.happens(chance=0.12 if ask == "rent" else 0.03)):
            return None
        trouble = self.random.choice((Trouble.NOT_REACHED, Trouble.ANSWER_LOST, *([] if away else [Trouble.REFUSED])))
        self.goes_out(_AN_ASK_OUT.total_seconds())
        self._story.tell(f"RunPod: {ask} meets {trouble.name}")
        return trouble

    def runpod_takes(self) -> float:
        return self._takes(self._slow)

    def cloudflare_takes(self) -> float:
        return self._takes(0.05)

    def _takes(self, slow: float) -> float:
        if self.calm or self.happens(chance=0.5):
            return 0
        return self.random.uniform(3, 30) if self.happens(chance=slow) else self.random.uniform(0.1, 3)

    def shown(self, gpu: RentedGpu) -> RentedGpu | None:
        if gpu.gpu not in self._spells:
            starts = [gpu.rented_at + timedelta(seconds=later) for later in range(0, 7200, 900)]
            self._spells[gpu.gpu] = [
                _Spell(
                    start,
                    till=start + timedelta(seconds=self.random.uniform(5, _LEFT_OUT_AT_MOST.total_seconds())),
                    is_left_out=self.happens(chance=0.6),
                )
                for start in starts
                if self.happens(chance=0.3) and self.restless
            ]
            if self.rents_unsaid and not self.calm:
                listed_at = gpu.rented_at + timedelta(seconds=self.random.uniform(0, 900))
                self._spells[gpu.gpu].append(_Spell(gpu.rented_at, till=listed_at, is_left_out=True))
        for spell in self._spells[gpu.gpu]:
            if spell.since <= self._clock.now() < spell.till:
                return None if spell.is_left_out else replace(gpu, state=GpuState.STOPPED)
        return gpu
