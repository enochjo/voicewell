"""The fake of a side played by another version of the code, for the Bench's tests (ADR 150)."""

import json
from collections.abc import Collection, Mapping
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.measures import MEASURES
from voicewell.bench.replaying.sides.in_checkout import SideHere, code_of, read_played, written
from voicewell.bench.replaying.sides.playing import Played
from voicewell.bench.replaying.test_clip_set import TestClipSet
from voicewell.bench.run_record import Stopped


class FakeSide:
    """The side of a Bench run named `name`, played in the test's process, as `Side` promises, by a `SideHere` of the
    commit named `commit`, from the Recorded hearings on `shelf` made by a Listener whose models are at `builds`, on the
    run's own opened Test clip set; its code is that of `checkout`, read whole as it is made, at the start of the run.
    Its answer reaches the run as another version of the code would hand it over, as main's may be: lacking the
    measures named in `lacking`, and the counts behind them, as code that doesn't have them yet would (ADR 142). Handed
    the run's opened set, it never stops."""

    def __init__(
        self,
        name: str,
        commit: str,
        shelf: HomeShelf,
        builds: tuple[str, ...],
        checkout: Path,
        lacking: Collection[str] = (),
    ) -> None:
        assert set(lacking) <= {measure.name for measure in MEASURES}, lacking
        self.name = name
        self._code = code_of(checkout)
        self._side = SideHere(name, commit, shelf, builds)
        self._lacking = lacking

    def code(self) -> Mapping[str, bytes]:
        return self._code

    def play(self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played:
        handed_over = _lacking(written(self._side.play(test_clip_set, test_clips, card_kind)), self._lacking)
        played = read_played(self.name, handed_over)
        assert not isinstance(played, Stopped), played
        return played


def _lacking(answer: str, lacking: Collection[str]) -> str:
    """A side's `answer`, as `written` writes it, but as code that doesn't have the measures named in `lacking` yet
    would write it: each scored Test clip without them, or the counts behind them, or their names among those not
    measured (ADR 142)."""
    gone = {field for measure in MEASURES if measure.name in lacking for field in measure.fields}
    block = json.loads(answer)
    for clip in block["clips"].values():
        if "scored" in clip:
            scored = {field: value for field, value in clip["scored"].items() if field not in gone}
            clip["scored"] = scored | {"not_measured": [name for name in scored["not_measured"] if name not in gone]}
    return json.dumps(block)
