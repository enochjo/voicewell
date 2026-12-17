"""The Benchmark's material: the test material of each Source language, kept as data in material/ beside this file, so
the Benchmark's code names no language and adding one is adding a folder, `<code>/`. Material a language lacks is a
plain answer, never a crash."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voicewell import languages
from voicewell.benchmark.stopped import Stopped

# The Benchmark's material the code beside it reads.
MATERIAL = Path(__file__).parent / "material"
# A Source language's Test meetings: the collection they come from, such as "ami", and their names in it.
_MEETINGS = "meetings.json"
# Its Test set and Training set, by fingerprint.
_CLIPS = "clips.json"
# What a Source language lacks to be played, as refusals say it.
_NO_TEST_MEETINGS = "no Test meetings yet"
_NO_TEST_SET = "no Test set yet"


@dataclass(frozen=True)
class TestMeetings:
    """A Source language's Test meetings: the collection they come from, such as "ami", the language they are said in,
    and their names in it."""

    source: str
    language: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class BenchmarkMaterial:
    """The Benchmark's material kept in `folder`."""

    folder: Path

    def test_meetings(self, language: str) -> "TestMeetings":
        """The Test meetings said in `language`. Raises Stopped, in one sentence, when it has none."""
        kept = self._read(language, _MEETINGS)
        meetings = tuple(kept.get("test") or ())
        if not meetings:
            raise Stopped(f"{languages.english_name(language)} has {_NO_TEST_MEETINGS}.")
        return TestMeetings(str(kept["source"]), language, meetings)

    def test_set(self, language: str) -> str:
        """The fingerprint of the Test set of `language`, a Source language. Raises Stopped, in one sentence, when it
        has none."""
        fingerprint = self._read(language, _CLIPS).get("test")
        if not fingerprint:
            raise Stopped(f"{languages.english_name(language)} has {_NO_TEST_SET}.")
        return str(fingerprint)

    def has_clips(self, language: str) -> bool:
        """Whether `language` has a Test set of Clips, so it can be played and translated from."""
        return bool(self._read(language, _CLIPS).get("test"))

    def training_set(self, language: str) -> str | None:
        """The fingerprint of `language`'s Training set, which the learned scorers are fitted on; None for none."""
        fingerprint = self._read(language, _CLIPS).get("training")
        return str(fingerprint) if fingerprint else None

    def _read(self, folder: str, file: str) -> dict[str, Any]:
        """What `file` in `folder` keeps; nothing when it isn't there."""
        kept_in = self.folder / folder / file
        if not kept_in.exists():
            return {}
        kept: dict[str, Any] = json.loads(kept_in.read_text())
        return kept
