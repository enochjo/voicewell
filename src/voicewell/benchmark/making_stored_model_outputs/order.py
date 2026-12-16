"""What one rented GPU is to hear, and the Home shelf's keys it keeps their Stored model outputs with, as each travels in the GPU's
environment."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from voicewell.renting import Card

_ORDER = "VOICEWELL_HEARING_ORDER"


@dataclass(frozen=True)
class StoredModelOutputsOrder:
    """The Clips one GPU hears, each by its set's fingerprint and its name, in order, on the Card it was rented
    on, and when it must have ended by, so it deletes itself before RunPod's 2-hour stop leaves it stopped."""

    clips: tuple[tuple[str, str], ...]
    card: Card
    ends_by: datetime

    def environment(self) -> dict[str, str]:
        asked = {
            "clips": [list(clip) for clip in self.clips],
            "ends_by": self.ends_by.isoformat(),
            **self.card.written(),
        }
        return {_ORDER: json.dumps(asked)}

    @staticmethod
    def read(environment: Mapping[str, str]) -> "StoredModelOutputsOrder":
        """The order `environment` carries, whatever else it holds."""
        asked = json.loads(environment[_ORDER])
        return StoredModelOutputsOrder(
            tuple((test_set, name) for test_set, name in asked["clips"]),
            Card.read(asked),
            datetime.fromisoformat(asked["ends_by"]),
        )


@dataclass(frozen=True)
class HomeShelfSettings:
    """The Home shelf's keys, read on the Mac and on a GPU the make-stored-model-outputs command rents, which the Mac sends them."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
