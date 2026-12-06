"""The Hearings shelf (spec #300): the one part of the Bench that knows where Recorded hearings sit on the Home shelf.
A `WayOfHearing` is opaque outside this module, and may be written down and handed back later."""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import NewType

from voicewell.home_shelf import HomeShelf
from voicewell.bench.replaying.test_clip_set import TestClip
from voicewell.hearing import RECORDED_HEARING_FORMAT, HeardWith, RecordedHearing, heard_with
from voicewell.hearing.candidates import Candidate
from voicewell.renting import Card

# Holds the hearing format, so code keeping another format never reads or writes over these hearings (ADR 141).
WayOfHearing = NewType("WayOfHearing", str)

# A hearing counts as kept once its _HEARD_ON, written last, is. Hearings kept before spec #433 are read the same.
_HEARINGS = "recorded-hearings/"
_HEARING = ".json.gz"
_HEARD_ON = ".heard-on.json"


@dataclass(frozen=True)
class HeardOn:
    card: Card

    def written(self) -> bytes:
        return json.dumps(self.card.written()).encode()

    @staticmethod
    def read(written: bytes) -> "HeardOn":
        return HeardOn(Card.read(json.loads(written)))


@dataclass(frozen=True)
class KeptHearing:
    """`heard_on` and `read` each fetch from the Home shelf only when called."""

    kept_at: datetime
    _name: str
    _home: HomeShelf

    def heard_on(self) -> HeardOn:
        return HeardOn.read(self._home.get(f"{self._name}{_HEARD_ON}"))

    def read(self) -> RecordedHearing:
        return RecordedHearing.read(self._home.get(f"{self._name}{_HEARING}"))


class HearingsShelf:
    def __init__(self, home: HomeShelf) -> None:
        self._home = home

    def keep(self, hearing: RecordedHearing, heard_on: HeardOn) -> None:
        """Never replaces a hearing already kept of the same audio, way and beats and places, on any Card (ADR 141,
        spec #433)."""
        places = [[beat.phone, beat.beat, beat.place] for beat in hearing.beats]
        way = _way(hearing.audio, hearing.heard_with)
        name = f"{way}{_fingerprint(places)}"
        if f"{name}{_HEARD_ON}" in self._home.names(way):
            return
        self._home.put(f"{name}{_HEARING}", hearing.written())
        self._home.put(f"{name}{_HEARD_ON}", heard_on.written())

    def way_needed(self, clip: TestClip, builds: tuple[str, ...], candidate: Candidate) -> WayOfHearing:
        return _way(clip.audio, heard_with(builds, candidate.times_heard))

    def kept_of(self, way: WayOfHearing) -> list[KeptHearing]:
        """In the order they were first kept; nothing is fetched."""
        kept_at = {
            name.removesuffix(_HEARD_ON): at for name, at in self._home.kept_at(way).items() if name.endswith(_HEARD_ON)
        }
        in_turn = sorted(kept_at, key=lambda name: (kept_at[name], name))
        return [KeptHearing(kept_at[name], name, self._home) for name in in_turn]


def _way(audio: str, heard_with: HeardWith) -> WayOfHearing:
    return WayOfHearing(f"{_HEARINGS}{audio}/{_fingerprint([asdict(heard_with), RECORDED_HEARING_FORMAT])}/")


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
