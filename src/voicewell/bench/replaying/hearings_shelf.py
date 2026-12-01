"""The Hearings shelf (spec #300): the one part of the Bench that knows where Recorded hearings sit on the Home shelf.

Each Test clip's hearings are kept by their way of hearing, one way for each clip's audio and set of things that
change what the models heard (`HeardWith`), and within it one hearing for each set of beats and places asked and kind
of Card. Beside each hearing it keeps what the Bench needs of it for cost and the models don't (`HeardOn`): the Card
that heard it, the Card's price and the GPU time it took, so Hearing's Recorded hearing holds only what was heard.
Nothing outside this module builds, reads or cuts the name a hearing is kept under; a way of hearing is handed out as an
opaque `WayOfHearing`, which may be written down and handed back later, as clearing notes them.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from typing import NewType

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.test_clip_set import TestClip
from voicewell.hearing import RECORDED_HEARING_FORMAT, HeardWith, RecordedHearing, heard_with

# A way of hearing a Test clip's audio: the clip's audio heard with one set of model builds, window, Times heard and
# converter, and kept in one format of Recorded hearing. The format is part of it so that a Bench whose hearings are
# kept another way, such as main's while a branch changes the format, never reads, lists or writes over the other's
# (ADR 46). Its text is kept in notes on the Home shelf, so a format's change leaves the old ways to clearing.
WayOfHearing = NewType("WayOfHearing", str)

# Where Recorded hearings sit in the Bench's folder on the Home shelf: a folder for each clip's audio, inside it one
# for each way it was heard, holding for each set of beats and places asked and kind of Card the hearing, under a name
# ending _HEARING, and beside it what it was heard on, under the same name ending _HEARD_ON. The second is kept last,
# so a hearing is kept once both are.
_HEARINGS = "recorded-hearings/"
_HEARING = ".json.gz"
_HEARD_ON = ".heard-on.json"


@dataclass(frozen=True)
class HeardOn:
    """What a Recorded hearing was heard on, as the Bench's cost needs it: RunPod's name for the kind of `card`, its
    price in `dollars_per_hour`, and how many seconds its GPU worked for each second of Phone audio heard."""

    card: str
    dollars_per_hour: Decimal
    gpu_seconds_per_phone_second: float

    def written(self) -> bytes:
        """What the hearing was heard on as it is kept, read back whole by `read`."""
        return json.dumps(
            {
                "card": self.card,
                "dollars_per_hour": str(self.dollars_per_hour),
                "gpu_seconds_per_phone_second": self.gpu_seconds_per_phone_second,
            }
        ).encode()

    @staticmethod
    def read(written: bytes) -> "HeardOn":
        """What `written` gave."""
        kept = json.loads(written)
        return HeardOn(kept["card"], Decimal(kept["dollars_per_hour"]), kept["gpu_seconds_per_phone_second"])


@dataclass(frozen=True)
class KeptHearing:
    """One Recorded hearing on the Hearings shelf, of its `way` of hearing, last kept at `kept_at`. What it was
    `heard_on` and the hearing itself are each fetched from the Home shelf only when asked for, the first a few bytes,
    the second a hearing's millions of guesses."""

    way: WayOfHearing
    kept_at: datetime
    _name: str
    _home: HomeShelf

    def heard_on(self) -> HeardOn:
        """What the hearing was heard on, fetched from the Home shelf."""
        return HeardOn.read(self._home.get(f"{self._name}{_HEARD_ON}"))

    def read(self) -> RecordedHearing:
        """The hearing, fetched from the Home shelf."""
        return RecordedHearing.read(self._home.get(f"{self._name}{_HEARING}"))


class HearingsShelf:
    """The Recorded hearings kept in the Bench's folder on the Home shelf `home`."""

    def __init__(self, home: HomeShelf) -> None:
        self._home = home

    def keep(self, hearing: RecordedHearing, heard_on: HeardOn) -> None:
        """Keeps `hearing`, `heard_on` beside it, unless one like it is already kept: of the same audio, heard the
        same way, at the same beats and places, on the same kind of Card. One like it is left as it is, so no branch's
        hearing ever replaces main's (ADR 46); one made on another kind of Card is kept beside it (spec #58, story
        64). A hearing with nothing kept beside it, left by a Bench stopped while keeping, was never kept, so it is
        written over."""
        places = [[beat.phone, beat.beat, beat.place] for beat in hearing.beats]
        way = _way(hearing.audio, hearing.heard_with)
        name = f"{way}{_fingerprint([places, heard_on.card])}"
        if f"{name}{_HEARD_ON}" in self._home.names(way):
            return
        self._home.put(f"{name}{_HEARING}", hearing.written())
        self._home.put(f"{name}{_HEARD_ON}", heard_on.written())

    def way_needed(self, clip: TestClip, builds: tuple[str, ...]) -> WayOfHearing:
        """The way of hearing `clip` that a Listener with models at `builds` would replay."""
        return _way(clip.audio, heard_with(builds))

    def kept_of(self, way: WayOfHearing) -> list[KeptHearing]:
        """Every hearing kept of `way`, in the order they were first kept; none when none is. Nothing is fetched."""
        kept_at = {
            name.removesuffix(_HEARD_ON): at for name, at in self._home.kept_at(way).items() if name.endswith(_HEARD_ON)
        }
        in_turn = sorted(kept_at, key=lambda name: (kept_at[name], name))
        return [KeptHearing(way, kept_at[name], name, self._home) for name in in_turn]

    def ways_kept(self) -> dict[WayOfHearing, datetime]:
        """Each way of hearing any hearing is kept of, with when a hearing of it was last kept. Nothing is fetched."""
        last_kept: dict[WayOfHearing, datetime] = {}
        for name, kept_at in self._home.kept_at(_HEARINGS).items():
            way = _way_holding(name)
            last_kept[way] = max(kept_at, last_kept.get(way, kept_at))
        return last_kept

    def let_go(self, way: WayOfHearing) -> None:
        """Lets go of every hearing kept of `way`."""
        for name in self._home.names(way):
            self._home.delete(name)


def _way(audio: str, heard_with: HeardWith) -> WayOfHearing:
    return WayOfHearing(f"{_HEARINGS}{audio}/{_fingerprint([asdict(heard_with), RECORDED_HEARING_FORMAT])}/")


def _way_holding(name: str) -> WayOfHearing:
    """The way of hearing, as `_way` names it, of the hearing kept under `name`."""
    return WayOfHearing("/".join(name.split("/")[:3]) + "/")


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
