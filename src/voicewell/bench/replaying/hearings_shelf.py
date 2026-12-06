"""The Hearings shelf (spec #300): the one part of the Bench that knows where Recorded hearings sit on the Home shelf.

Each Test clip's hearings are kept by their way of hearing, one way for each clip's audio and set of things that
change what the models heard (`HeardWith`), and within it one hearing for each set of beats and places asked, on
whichever kind of Card heard it first (spec #433). Beside each hearing it keeps what the Bench needs of it for cost and the models don't (`HeardOn`): the Card
that heard it and the Card's price. The GPU time each beat took is kept in the Recorded hearing, listening and
transcribing apart, so a replay's cost follows the Phones it transcribes (ADR 120).
Nothing outside this module builds, reads or cuts the name a hearing is kept under; a way of hearing is handed out as an
opaque `WayOfHearing`, which may be written down and handed back later.
"""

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

# A way of hearing a Test clip's audio: the clip's audio heard with one of everything a hearing is heard with
# (`HeardWith`), and kept in one format of Recorded hearing. The format is part of it so that a Bench whose hearings are
# kept another way, such as by code before a change to the format, never reads, lists or writes over the other's
# (ADR 141).
WayOfHearing = NewType("WayOfHearing", str)

# Where Recorded hearings sit in the Bench's folder on the Home shelf: a folder for each clip's audio, inside it one
# for each way it was heard, holding for each set of beats and places asked the hearing, under a name ending _HEARING,
# and beside it what it was heard on, under the same name ending _HEARD_ON. The second is kept last, so a hearing is
# kept once both are. Hearings kept before spec #433 are named by their kind of Card too, and are read as any other.
_HEARINGS = "recorded-hearings/"
_HEARING = ".json.gz"
_HEARD_ON = ".heard-on.json"


@dataclass(frozen=True)
class HeardOn:
    """What a Recorded hearing was heard on, as the Bench's cost needs it: the `card` that heard it, with its price."""

    card: Card

    def written(self) -> bytes:
        """What the hearing was heard on as it is kept, read back whole by `read`."""
        return json.dumps(self.card.written()).encode()

    @staticmethod
    def read(written: bytes) -> "HeardOn":
        """What `written` gave."""
        return HeardOn(Card.read(json.loads(written)))


@dataclass(frozen=True)
class KeptHearing:
    """One Recorded hearing on the Hearings shelf, last kept at `kept_at`. What it was
    `heard_on` and the hearing itself are each fetched from the Home shelf only when asked for, the first a few bytes,
    the second a hearing's millions of guesses."""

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
        same way, at the same beats and places, on whatever kind of Card, so a Test clip has one hearing to play for
        what it is asked (spec #433, story 34). One like it is left as it is, so no hearing ever replaces one kept
        before (ADR 141). A hearing with nothing kept beside it, left by a Bench stopped while keeping, was never kept,
        so it is written over."""
        places = [[beat.phone, beat.beat, beat.place] for beat in hearing.beats]
        way = _way(hearing.audio, hearing.heard_with)
        name = f"{way}{_fingerprint(places)}"
        if f"{name}{_HEARD_ON}" in self._home.names(way):
            return
        self._home.put(f"{name}{_HEARING}", hearing.written())
        self._home.put(f"{name}{_HEARD_ON}", heard_on.written())

    def way_needed(self, clip: TestClip, builds: tuple[str, ...], candidate: Candidate) -> WayOfHearing:
        """The way of hearing `clip` that a Listener with models at `builds` would replay, as `candidate` hears: each
        candidate build's hearings sit under a way of their own, beside today's (spec #531)."""
        return _way(clip.audio, heard_with(builds, candidate.times_heard, candidate.separating))

    def kept_of(self, way: WayOfHearing) -> list[KeptHearing]:
        """Every hearing kept of `way`, in the order they were first kept; none when none is. Nothing is fetched."""
        kept_at = {
            name.removesuffix(_HEARD_ON): at for name, at in self._home.kept_at(way).items() if name.endswith(_HEARD_ON)
        }
        in_turn = sorted(kept_at, key=lambda name: (kept_at[name], name))
        return [KeptHearing(kept_at[name], name, self._home) for name in in_turn]


def _way(audio: str, heard_with: HeardWith) -> WayOfHearing:
    return WayOfHearing(f"{_HEARINGS}{audio}/{_fingerprint([asdict(heard_with), RECORDED_HEARING_FORMAT])}/")


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
