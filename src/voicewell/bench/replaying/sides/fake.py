"""The fake of a side played by another version of the code, for the Bench's tests (ADR 150)."""

from collections.abc import Collection, Mapping
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.replay import Unheard
from voicewell.bench.replaying.sides.in_checkout import (
    SideHere,
    code_of,
    read_played,
    read_stale,
    written,
    written_lacking,
)
from voicewell.bench.replaying.sides.playing import Played
from voicewell.bench.replaying.test_clip_set import TestClipSet
from voicewell.bench.bench_rental import Stopped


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
        self.name = name
        self._code = code_of(checkout)
        self._side = SideHere(name, commit, shelf, builds)
        self._lacking = lacking

    def code(self) -> Mapping[str, bytes]:
        return self._code

    def stale(
        self, test_clip_set: TestClipSet, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard]:
        return read_stale(written(self._side.stale(test_clip_set, test_clips, card_kind)))

    def play(self, test_clip_set: TestClipSet, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played:
        handed_over = written_lacking(self._side.play(test_clip_set, test_clips, card_kind), self._lacking)
        played = read_played(self.name, handed_over)
        assert not isinstance(played, Stopped), played
        return played
