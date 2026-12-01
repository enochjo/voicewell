"""The fake of a side played by another version of the code, for the Bench's tests (ADRs 70, 75)."""

import json
from collections.abc import Collection, Mapping
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.side_playing import PlayedHere, read_played, written
from voicewell.bench.replaying.measures import MEASURES
from voicewell.bench.replaying.sides import Played
from voicewell.bench.replaying.test_clip_set import TestClipSet
from voicewell.bench.stopped import Stopped


class FakeSide(PlayedHere):
    """A side played as `PlayedHere` plays one, whose answer reaches the run as another version of the code would hand
    it over, as main's may be: lacking the measures named in `lacking`, and the counts behind them, as code that
    doesn't have them yet would; and with the measures named in `measuring_too`, which this code doesn't know, as code
    that has them would (ADR 75)."""

    def __init__(
        self,
        name: str,
        commit: str,
        shelf: HomeShelf,
        builds: tuple[str, ...],
        checkout: Path,
        lacking: Collection[str] = (),
        measuring_too: Collection[str] = (),
    ) -> None:
        known = {field for measure in MEASURES for field in measure.fields}
        assert not known & set(measuring_too), sorted(known & set(measuring_too))
        super().__init__(name, commit, shelf, builds, checkout)
        assert set(lacking) <= {measure.name for measure in MEASURES}, lacking
        self._lacking = [measure for measure in MEASURES if measure.name in lacking]
        self._measuring_too = measuring_too

    def play(self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played:
        answer = super().play(test_clip_set, test_clips, card_kind)
        # A side played here is handed the run's opened set, so it never stops.
        assert not isinstance(answer, Stopped), answer
        handed_over = json.loads(written(answer))
        for outcome in handed_over["clips"].values():
            if "scored" in outcome:
                for field in (field for measure in self._lacking for field in measure.fields):
                    outcome["scored"].pop(field)
                # Any value will do: this code never reads it.
                outcome["scored"] |= dict.fromkeys(self._measuring_too, 0.5)
        return read_played(json.dumps(handed_over))
