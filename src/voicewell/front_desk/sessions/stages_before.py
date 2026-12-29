from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from voicewell.front_desk.credits import SessionCost


@dataclass(frozen=True)
class SettingUp:
    cost: SessionCost
    seen_at: datetime
    not_listed_since: datetime | None = None
    got_to: Literal["rented", "running", "calling_in"] = "rented"


@dataclass(frozen=True)
class Leaving:
    cost: SessionCost
    seen_at: datetime
    asked_at: datetime
    told_at: datetime | None = None
