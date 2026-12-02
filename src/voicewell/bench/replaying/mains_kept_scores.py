"""Main's kept scores (ADR 72): every side a past full run kept, newest first, finding the kept side whose label holds
for a side now. The Report reads them back from past runs' results files, each side's block as `read_kept` reads it,
and a results file written before the blocks (#347) as `voicewell.bench.results_before_the_blocks` reads it, so Main's
kept scores kept then still hold (ADR 75). A side's process never loads this module, so editing it never makes main
play again (ADR 72)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from voicewell.bench.replaying.sides import Label, Played


@dataclass(frozen=True)
class KeptSide:
    """A side an earlier run kept: how it played, and its `label`."""

    played: Played
    label: Label


@dataclass(frozen=True)
class MainsKeptScores:
    """Every side kept by a past full run, main's or a branch's, `sides`, newest first."""

    sides: Sequence[KeptSide]

    def holding_for(self, code: Mapping[str, bytes], fingerprint: str) -> KeptSide | None:
        """The newest kept side whose label holds for `code` now, played on the set kept under `fingerprint`, or None
        when none does (ADR 72)."""
        return next((side for side in self.sides if side.label.holds_for(code, fingerprint)), None)
