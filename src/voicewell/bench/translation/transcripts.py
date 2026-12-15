"""The Test meetings' AMI transcripts, read from AMI's own zip kept on the Mac. AMI's words are never kept in git."""

import re
import xml.etree.ElementTree as ElementTree
import zipfile
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.stopped import Stopped
from voicewell.bench.timed_turns import Turn, Word

# Source audio and its transcripts are filed by the collection they come from, which may hold several languages.
_AMI = Path("sources") / "ami"
_ANNOTATIONS = _AMI / "ami_public_manual_1.6.2.zip"
# Where the Mac kept AMI before sources were filed by collection.
_AMI_BEFORE = Path("ami")
_NITE = "{http://nite.sourceforge.net/}"


@dataclass(frozen=True)
class Meeting:
    """One AMI meeting by its name, such as "IS1001b": every turn, each AMI segment, in the order begun, each speaker
    by AMI's letter for them, timed in seconds of the meeting."""

    name: str
    turns: tuple[Turn, ...]


def read_meetings(bench_folder: Path, names: tuple[str, ...]) -> tuple[Meeting, ...]:
    """The meetings `names`, read from AMI's zip in `bench_folder`. A turn with an untimed word is left out. Raises
    Stopped when the zip or a meeting is missing."""
    kept = bench_folder / _ANNOTATIONS
    if not kept.exists():
        raise Stopped(f"AMI's transcripts aren't on the Mac: {kept} is missing.")
    meetings = []
    with zipfile.ZipFile(kept) as annotations:
        listed = annotations.namelist()
        for name in names:
            speakers = sorted(
                found.group(1)
                for file in listed
                if (found := re.fullmatch(rf"segments/{name}\.(\w+)\.segments\.xml", file))
            )
            if not speakers:
                raise Stopped(f"AMI's transcripts on the Mac hold no meeting {name}.")
            turns = [turn for speaker in speakers for turn in _turns(annotations, name, speaker)]
            meetings.append(Meeting(name, tuple(sorted(turns, key=lambda turn: (turn.start_s, turn.speaker)))))
    return tuple(meetings)


def ami_filed_by_collection(bench_folder: Path) -> bool:
    """Moves AMI's files in `bench_folder` from where the Mac kept them before sources were filed by collection, if
    still there; whether any moved."""
    before, filed = bench_folder / _AMI_BEFORE, bench_folder / _AMI
    if not before.exists() or filed.exists():
        return False
    filed.parent.mkdir(parents=True, exist_ok=True)
    before.rename(filed)
    return True


def _turns(annotations: zipfile.ZipFile, meeting: str, speaker: str) -> list[Turn]:
    """Every turn `speaker` took in `meeting`, leaving out AMI's punctuation, which is no word said."""
    words: dict[str, Word | None] = {}
    order: list[str] = []
    for element in ElementTree.fromstring(annotations.read(f"words/{meeting}.{speaker}.words.xml")):
        element_id = element.get(f"{_NITE}id", "")
        order.append(element_id)
        start, end = element.get("starttime"), element.get("endtime")
        if element.tag == "w" and element.get("punc") != "true":
            words[element_id] = Word(element.text or "", float(start), float(end)) if start and end else None
    turns = []
    for segment in ElementTree.fromstring(annotations.read(f"segments/{meeting}.{speaker}.segments.xml")).iter(
        "segment"
    ):
        child = segment.find(f"{_NITE}child")
        reached = re.findall(r"id\(([^)]+)\)", child.get("href", "") if child is not None else "")
        if not reached:
            continue
        said = [words[one] for one in order[order.index(reached[0]) : order.index(reached[-1]) + 1] if one in words]
        timed = [word for word in said if word is not None]
        if timed and len(timed) == len(said):
            turns.append(Turn(speaker, timed[0].start_s, timed[-1].end_s, tuple(timed)))
    return turns
