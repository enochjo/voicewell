from collections.abc import Sequence
from itertools import pairwise

import torch

from voicewell.session.listener import Streaming

_TALKING = 0.5
_SURELY_TALKING = 0.9
_WHO_TALKED_BEFORE_GAINS = 1.5


class Talk:
    def __init__(self, streaming: Streaming) -> None:
        self._streaming = streaming
        self._chances: torch.Tensor | None = None
        self._from = 0

    @property
    def end(self) -> int:
        return self._from + (0 if self._chances is None else len(self._chances))

    def hears(self, chances: torch.Tensor, *, first: int) -> None:
        before = torch.zeros(0, chances.shape[1]) if self._chances is None else self._chances
        nobody = torch.zeros(first - self.end, chances.shape[1])
        self._chances = torch.cat([before, nobody, chances])

    def gives_back(self, *, since: int) -> torch.Tensor:
        if self._chances is None:
            return torch.zeros(0, 1)
        kept = max(0, since - self._from)
        self._chances, given_back = self._chances[:kept], self._chances[kept:]
        return given_back

    def forget_before(self, frame: int) -> None:
        if self._chances is not None and (gone := min(frame, self.end) - self._from) > 0:
            self._chances, self._from = self._chances[gone:].clone(), self._from + gone

    def is_on(self, frames: range) -> torch.Tensor:
        on = torch.zeros(len(frames), dtype=torch.bool)
        since, chances = self._first_known(frames), self._during(frames)
        on[since - frames.start : since - frames.start + len(chances)] = _somebody(chances)
        return on

    def who(self, frames: range, *, before: int | None) -> int | None:
        chances = self._during(range(frames.start, max(frames.stop, frames.start + 1)))
        if not len(chances) or not _somebody(chances.mean(dim=0, keepdim=True)).item():
            return None
        likely = chances.mean(dim=0)
        if before is not None and likely.max() <= _TALKING:
            likely[before] *= _WHO_TALKED_BEFORE_GAINS
        return int(likely.argmax())

    def longest_rest(self, speaker: int, frames: range) -> float:
        since, chances = self._first_known(frames), self._during(frames)
        quiet = [since - 1, *(since + (chances[:, speaker] > _TALKING).nonzero()[:, 0]).tolist(), since + len(chances)]
        return self._streaming.seconds(max(after - before - 1 for before, after in pairwise(quiet)))

    def talks_on_until(self, speaker: int, frames: range, *, surely: bool) -> int:
        since, chances = self._first_known(frames), self._during(frames)
        quiet = (chances[:, speaker] <= (_SURELY_TALKING if surely else _TALKING)).nonzero()[:, 0]
        return since + (int(quiet[0]) if len(quiet) else len(chances))

    def talks_since(self, speaker: int, frames: range, *, surely: bool) -> int:
        since, chances = self._first_known(frames), self._during(frames)
        quiet = (chances[:, speaker] <= (_SURELY_TALKING if surely else _TALKING)).nonzero()[:, 0]
        return since + (int(quiet[-1]) + 1 if len(quiet) else 0)

    def gives_way(self, speaker: int, frames: range, *, to: int) -> int:
        since, chances = self._first_known(frames), self._during(frames)
        ahead = torch.cat([torch.zeros(1), (chances[:, speaker] - chances[:, to]).cumsum(dim=0)])
        return since + int(ahead.argmax())

    def talks(self, chances: torch.Tensor) -> bool:
        return bool((chances > _TALKING).any())

    def alone(self, speaker: int, frames: range) -> Sequence[range]:
        since, chances = self._first_known(frames), self._during(frames)
        talks = chances > _TALKING
        alone = talks[:, speaker] & (talks.sum(dim=1) == 1)
        turns = torch.diff(alone.int(), prepend=torch.zeros(1), append=torch.zeros(1)).nonzero()[:, 0].tolist()
        return [range(since + on, since + off) for on, off in zip(turns[::2], turns[1::2], strict=True)]

    def _first_known(self, frames: range) -> int:
        return frames.start if self._chances is None else min(max(frames.start, self._from), self.end)

    def _during(self, frames: range) -> torch.Tensor:
        if self._chances is None:
            return torch.zeros(0, 1)
        since = self._first_known(frames)
        return self._chances[since - self._from : max(since, frames.stop) - self._from]


def _somebody(chances: torch.Tensor) -> torch.Tensor:
    somebody: torch.Tensor = (1 - (1 - chances).prod(dim=1)) > _TALKING
    return somebody
