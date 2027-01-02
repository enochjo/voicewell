import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

__all__ = ["Step", "StepReached", "say_loaded", "steps_in"]

type Step = Literal["running", "installed", "loaded"]

_SAID = re.compile(r"Reached (running|installed|loaded) at (\S+Z)\.")


@dataclass(frozen=True)
class StepReached:
    step: Step
    at: datetime


def say_loaded(at: datetime) -> None:
    if descriptor := os.environ.get("STEPS_DESCRIPTOR"):
        os.write(int(descriptor), f"Reached loaded at {at:%Y-%m-%dT%H:%M:%SZ}.\n".encode())


def steps_in(log: str) -> list[StepReached]:
    return [StepReached(step, datetime.fromisoformat(at)) for step, at in _SAID.findall(log)]
