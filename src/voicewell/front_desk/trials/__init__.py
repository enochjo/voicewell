import asyncio
import logging
import tempfile
from pathlib import Path
from typing import override

import httpx2

from voicewell.front_desk.trials.evening import Evening
from voicewell.front_desk.trials.story import Story
from voicewell.gpus import RunPodFailed
from voicewell.shared.clock.stepped import SettlingLoop

__all__ = ["played"]


class _Unexpected(logging.Handler):
    def __init__(self, story: Story) -> None:
        super().__init__(logging.ERROR)
        self._story = story

    @override
    def emit(self, record: logging.LogRecord) -> None:
        failed = record.exc_info[1] if record.exc_info else None
        if not isinstance(failed, RunPodFailed | ConnectionError | httpx2.TransportError):
            self._story.faults.append(f"{record.name} logged: {self.format(record)}")


def played(number: int) -> tuple[int, int, list[str], list[str]]:
    with tempfile.TemporaryDirectory() as disk:
        evening = Evening(number, Path(disk))
        log = logging.getLogger("voicewell")
        log.propagate = False
        log.addHandler(hears := _Unexpected(evening.story))
        try:
            rented = asyncio.run(evening.play(), loop_factory=SettlingLoop)
        finally:
            log.removeHandler(hears)
    return number, rented, evening.story.faults, evening.story.lines
