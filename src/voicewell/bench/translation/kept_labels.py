"""The meaning labels decided for the Test meetings' turns, kept in a small file in the repo: each meeting's turns
carrying each label, numbered from 0 in the order begun, and the labelling version they were made at. It never holds
AMI's words, which may not be kept in the repo."""

import json
from dataclasses import dataclass
from pathlib import Path

# Raised by hand whenever the meaning labels or Opus's instructions for them change: every meeting is labelled again.
LABELLING_VERSION = 1
# The file scripts/bench label keeps, read by every Translation reading of the code beside it.
MEANING_LABELS = Path(__file__).parent / "meaning_labels.json"


@dataclass(frozen=True)
class KeptLabels:
    """The meaning labels as kept at labelling `version`: the `labels` decided, and, for each meeting labelled, the
    turns carrying each of them."""

    version: int
    labels: frozenset[str]
    meetings: dict[str, dict[str, frozenset[int]]]


def read_kept(file: Path) -> KeptLabels | None:
    """The labels kept in `file`; None when none are kept."""
    if not file.exists():
        return None
    kept = json.loads(file.read_text())
    return KeptLabels(
        kept["version"],
        frozenset(kept["labels"]),
        {
            meeting: {label: frozenset(turns) for label, turns in labelled.items()}
            for meeting, labelled in kept["meetings"].items()
        },
    )


def keep(file: Path, kept: KeptLabels) -> None:
    """Keeps `kept` in `file`, one line for each meeting's label, so a relabelling's changes read plainly."""
    meetings = sorted(kept.meetings.items())
    lines = [
        f'  "{meeting}": {{\n'
        + ",\n".join(
            f"    {json.dumps(label)}: {json.dumps(sorted(turns))}" for label, turns in sorted(labelled.items())
        )
        + "\n  }"
        for meeting, labelled in meetings
    ]
    file.write_text(
        f'{{\n "version": {kept.version},\n "labels": {json.dumps(sorted(kept.labels))},\n "meetings": {{\n'
        + ",\n".join(lines)
        + ("\n" if lines else "")
        + " }\n}\n"
    )
