import asyncio
import logging
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import override

import httpx2

from voicewell.front_desk.trials.evening import Evening
from voicewell.front_desk.trials.story import Story
from voicewell.gpus import RunPodFailed
from voicewell.shared.clock.fake import SettlingLoop

__all__ = ["Played", "played"]


class _Unexpected(logging.Handler):
    def __init__(self, story: Story) -> None:
        super().__init__(logging.ERROR)
        self._story = story

    @override
    def emit(self, record: logging.LogRecord) -> None:
        failed = record.exc_info[1] if record.exc_info else None
        if not isinstance(failed, RunPodFailed | httpx2.TransportError):
            self._story.faults.append(f"{record.name} logged: {self.format(record)}")


@dataclass(frozen=True)
class Played:
    number: int
    gpus_rented: int
    faults: tuple[str, ...]
    story: tuple[str, ...]


def played(number: int) -> Played:
    with tempfile.TemporaryDirectory() as disk:
        evening = Evening(number, Path(disk))
        log = logging.getLogger("voicewell")
        log.propagate = False
        log.addHandler(hears := _Unexpected(evening.story))
        try:
            rented = asyncio.run(evening.play(), loop_factory=SettlingLoop)
        finally:
            log.removeHandler(hears)
    return Played(number, gpus_rented=rented, faults=tuple(evening.story.faults), story=tuple(evening.story.lines))
