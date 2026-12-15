"""The Bench material: the test material of each spoken language and each Language pair, kept as data in material/
beside this file, so the Bench's code names no language and adding one is adding a folder: `<code>/` for a spoken
language, `<spoken>-<reading>/` for a pair. Material a language lacks is a plain answer, never a crash."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from voicewell.bench.plan import Languages, languages_of, spoken_said
from voicewell.bench.stopped import Stopped

# The Bench material the code beside it reads.
MATERIAL = Path(__file__).parent / "material"
# A spoken language's Test meetings: the collection they come from, such as "ami", and their names in it.
_MEETINGS = "meetings.json"
# Its kept meaning labels, made by scripts/bench label <code>.
_LABELS = "labels.json"
# Its Test and Fitting clip sets, by fingerprint.
_CLIPS = "clips.json"
# What a mixed table plays on each route that hears one: on Hearing, each of its languages' own Test clips, heard with
# every one of them on. Code whose material lacks it plays no mixed table.
_TABLES = "tables.json"
# A Language pair's Meaning-strayed limit, null until the owner accepts one from its results.
_PAIR = "pair.json"
# By route, what every run played before plans named their languages; on Hearing, also what every clip set, Recorded
# hearing and remembered decoding kept before then was said in.
_RUNS_NAMING_NONE = "runs-naming-no-languages.json"
# That file in this checkout: code whose checkout lacks it is older than plans naming their languages.
NAMING_NO_LANGUAGES = MATERIAL / _RUNS_NAMING_NONE
# What a spoken language lacks to be played, as notes and refusals say it.
_NO_TEST_MEETINGS = "no Test meetings yet"
_NO_TEST_CLIPS = "no Test clips yet"
_NO_TABLES = "no way to play a mixed table yet"


@dataclass(frozen=True)
class TestMeetings:
    """A spoken language's Test meetings: the collection they come from, such as "ami", the language they are said in,
    and their names in it."""

    source: str
    spoken: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class BenchMaterial:
    """The Bench material kept in `folder`."""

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

    def test_clip_set(self, spoken: str) -> str:
        """The fingerprint of the Test clip set of `spoken`, a spoken language. Raises Stopped, in one sentence, when it
        has none."""
        fingerprint = self._read(spoken, _CLIPS).get("test")
        if not fingerprint:
            raise Stopped(f"{spoken_said(spoken)} has {_NO_TEST_CLIPS}.")
        return str(fingerprint)

    def test_clip_sets(self, played: Languages) -> dict[str, str]:
        """The fingerprint of each Test clip set a table of `played` plays, by code: each of a mixed table's languages
        with any. Raises Stopped, in one sentence, when none has any, or this material plays no mixed table."""
        if not played.mixed:
            return {played.spoken: self.test_clip_set(played.spoken)}
        if not self._read_file(self.folder / _TABLES).get("hearing"):
            raise Stopped(f"{spoken_said(played.spoken)} can't be played: there is {_NO_TABLES}.")
        sets = {
            code: str(fingerprint) for code in played.codes if (fingerprint := self._read(code, _CLIPS).get("test"))
        }
        if not sets:
            raise Stopped(f"{spoken_said(played.spoken)} has {_NO_TEST_CLIPS}.")
        return sets

    def lacking(self, played: Languages) -> str | None:
        """What it lacks to play a reading of `played`, said short, such as "no Test meetings yet"; None for nothing:
        a Language pair reads its spoken language's Test meetings, a table hears any of its languages' Test clips."""
        if played.reading is None:
            if played.mixed and not self._read_file(self.folder / _TABLES).get("hearing"):
                return _NO_TABLES
            return None if any(self._read(code, _CLIPS).get("test") for code in played.codes) else _NO_TEST_CLIPS
        return None if self._read(played.spoken, _MEETINGS).get("test") else _NO_TEST_MEETINGS

    def fitting_clip_set(self, spoken: str) -> str | None:
        """The fingerprint of `spoken`'s Fitting clip set, which the learned scorers are fitted on; None for none."""
        fingerprint = self._read(spoken, _CLIPS).get("fitting")
        return str(fingerprint) if fingerprint else None

    def meaning_strayed_past(self, pair: Languages) -> float | None:
        """The Meaning score past which a Clause of `pair` says something else; None while it has no limit yet."""
        limit = self._read(f"{pair.spoken}-{pair.reading}", _PAIR).get("meaning_strayed")
        return None if limit is None else float(limit)

    def played_before_named(self, route: str) -> Languages:
        """What every run of `route` played before plans named their languages."""
        return languages_of(self._read_file(self.folder / _RUNS_NAMING_NONE)[route], route)

    def languages_of_run(self, route: str, written: str | None) -> Languages:
        """The languages a run of `route` played, as its side's results wrote them, `written`, None in a run kept before
        plans named their languages."""
        return self.played_before_named(route) if written is None else languages_of(written, route)

    def _read(self, folder: str, file: str) -> dict[str, Any]:
        return self._read_file(self.folder / folder / file)

    @staticmethod
    def _read_file(file: Path) -> dict[str, Any]:
        """What `file` keeps; nothing when it isn't there."""
        if not file.exists():
            return {}
        kept: dict[str, Any] = json.loads(file.read_text())
        return kept


# The spoken languages every Test clip set, Recorded hearing and remembered decoding kept before languages were named
# was said in.
HEARD_BEFORE_NAMED = (BenchMaterial(MATERIAL).played_before_named("hearing").spoken,)
