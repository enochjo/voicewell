"""The Hearings shelf (spec #300): the one part of the Bench that knows where Recorded hearings sit on the Home shelf."""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime

from voicewell.home_shelf import HomeShelf
from voicewell.hearing import RECORDED_HEARING_FORMAT, HeardWith, RecordedHearing
from voicewell.renting import Card

# A hearing counts as kept once its _HEARD_ON, written last, is. Hearings kept before spec #433 are read the same.
_HEARINGS = "recorded-hearings/"
_HEARING = ".json.gz"
_HEARD_ON = ".heard-on.json"


@dataclass(frozen=True)
class KeptHearing:
    """`heard_on` and `read` each fetch from the Home shelf only when called."""

    kept_at: datetime
    _name: str
    _home: HomeShelf

    def heard_on(self) -> Card:
        return Card.read(json.loads(self._home.get(f"{self._name}{_HEARD_ON}")))

    def read(self) -> RecordedHearing:
        return RecordedHearing.read(self._home.get(f"{self._name}{_HEARING}"))


class HearingsShelf:
    """The Recorded hearings kept on the Home shelf `home`, by the audio they heard and how they heard it."""

    def __init__(self, home: HomeShelf) -> None:
        self._home = home

    def keep(self, hearing: RecordedHearing, heard_on: Card) -> None:
        """Never replaces a hearing already kept of the same audio, way and beats and places, on any Card (ADR 141,
        spec #433)."""
        places = [[beat.phone, beat.beat, beat.place] for beat in hearing.beats]
        way = _way(hearing.audio, hearing.heard_with)
        name = f"{way}{_fingerprint(places)}"
        if f"{name}{_HEARD_ON}" in self._home.names(way):
            return
        self._home.put(f"{name}{_HEARING}", hearing.written())
        self._home.put(f"{name}{_HEARD_ON}", json.dumps(heard_on.written()).encode())

    def kept_of(self, audio: str, heard_with: HeardWith) -> list[KeptHearing]:
        """Every hearing kept of `audio` heard with `heard_with`, in the order they were first kept; nothing is
        fetched."""
        way = _way(audio, heard_with)
        kept_at = {
            name.removesuffix(_HEARD_ON): at for name, at in self._home.kept_at(way).items() if name.endswith(_HEARD_ON)
        }
        in_turn = sorted(kept_at, key=lambda name: (kept_at[name], name))
        return [KeptHearing(kept_at[name], name, self._home) for name in in_turn]


def _way(audio: str, heard_with: HeardWith) -> str:
    # Holds the hearing format, so code keeping another format never reads or writes over these hearings (ADR 141).
    return f"{_HEARINGS}{audio}/{_fingerprint([asdict(heard_with), RECORDED_HEARING_FORMAT])}/"


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
