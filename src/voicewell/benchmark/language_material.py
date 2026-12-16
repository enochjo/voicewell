"""The Benchmark's material: the test material of each spoken language and each Language pair, kept as data in material/
beside this file, so the Benchmark's code names no language and adding one is adding a folder: `<code>/` for a spoken
language, `<spoken>-<reading>/` for a pair. Material a language lacks is a plain answer, never a crash."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voicewell.benchmark.plan import Languages, spoken_said
from voicewell.benchmark.stopped import Stopped

# The Benchmark's material the code beside it reads.
MATERIAL = Path(__file__).parent / "material"
# A spoken language's Test meetings: the collection they come from, such as "ami", and their names in it.
_MEETINGS = "meetings.json"
# Its kept meaning labels, made by scripts/bench label <code>.
_LABELS = "labels.json"
# Its Test set and Training set, by fingerprint.
_CLIPS = "clips.json"
# A Language pair's Quality estimate limit, null until the owner accepts one from its results.
_PAIR = "pair.json"
# What a spoken language lacks to be played, as notes and refusals say it.
_NO_TEST_MEETINGS = "no Test meetings yet"
_NO_TEST_SET = "no Test set yet"


@dataclass(frozen=True)
class TestMeetings:
    """A spoken language's Test meetings: the collection they come from, such as "ami", the language they are said in,
    and their names in it."""

    source: str
    spoken: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class BenchmarkMaterial:
    """The Benchmark's material kept in `folder`."""

    folder: Path

    def test_meetings(self, spoken: str) -> "TestMeetings":
        """The Test meetings said in `spoken`. Raises Stopped, in one sentence, when it has none."""
        kept = self._read(spoken, _MEETINGS)
        meetings = tuple(kept.get("test") or ())
        if not meetings:
            raise Stopped(f"{spoken_said(spoken)} has {_NO_TEST_MEETINGS}.")
        return TestMeetings(str(kept["source"]), spoken, meetings)

    def said_in(self, source: str) -> str:
        """The spoken language whose Test meetings come from the collection `source`, such as "aihub-464"."""
        (spoken,) = [
            folder.name
            for folder in sorted(self.folder.iterdir())
            if (folder / _MEETINGS).exists() and self._read(folder.name, _MEETINGS).get("source") == source
        ]
        return spoken

    def labels_file(self, spoken: str) -> Path:
        """The file `spoken`'s kept meaning labels are kept in, whether made yet or not."""
        return self.folder / spoken / _LABELS

    def test_set(self, spoken: str) -> str:
        """The fingerprint of the Test set of `spoken`, a spoken language. Raises Stopped, in one sentence, when it
        has none."""
        fingerprint = self._read(spoken, _CLIPS).get("test")
        if not fingerprint:
            raise Stopped(f"{spoken_said(spoken)} has {_NO_TEST_SET}.")
        return str(fingerprint)

    def lacking(self, played: Languages) -> str | None:
        """What it lacks to play a reading of `played`, said short, such as "no Test meetings yet"; None for nothing:
        a Language pair reads its spoken language's Test meetings, a spoken language heard its Clips."""
        if played.reading is None:
            return None if self._read(played.spoken, _CLIPS).get("test") else _NO_TEST_SET
        return None if self._read(played.spoken, _MEETINGS).get("test") else _NO_TEST_MEETINGS

    def training_set(self, spoken: str) -> str | None:
        """The fingerprint of `spoken`'s Training set, which the learned scorers are fitted on; None for none."""
        fingerprint = self._read(spoken, _CLIPS).get("training")
        return str(fingerprint) if fingerprint else None

    def quality_estimate_limit(self, pair: Languages) -> float | None:
        """The Quality estimate past which a Clause of `pair` says something else; None while it has no limit yet."""
        limit = self._read(f"{pair.spoken}-{pair.reading}", _PAIR).get("quality_estimate_limit")
        return None if limit is None else float(limit)

    def _read(self, folder: str, file: str) -> dict[str, Any]:
        """What `file` in `folder` keeps; nothing when it isn't there."""
        kept_in = self.folder / folder / file
        if not kept_in.exists():
            return {}
        kept: dict[str, Any] = json.loads(kept_in.read_text())
        return kept
