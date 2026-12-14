"""The Test meetings' AMI transcripts, read from AMI's own zip kept on the Mac. AMI's words are never kept in git."""

import re
import xml.etree.ElementTree as ElementTree
import zipfile
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.stopped import Stopped
from voicewell.bench.timed_turns import Turn, Word

# The 35 AMI meetings the Test clips were made from; the Fitting clips' meetings are never read.
TEST_MEETINGS = (
    "EN2001a", "EN2002a", "EN2002b", "EN2003a", "EN2004a", "EN2005a", "EN2006a", "EN2009d",
    "ES2002b", "ES2003b", "ES2004b", "ES2005b", "ES2006b", "ES2007c", "ES2008a", "ES2009c",
    "ES2010c", "ES2011b", "ES2012b", "ES2013b", "ES2014b", "ES2015b", "ES2016b",
    "IS1000b", "IS1001b", "IS1002b", "IS1003b", "IS1004b", "IS1005b", "IS1006b", "IS1007c", "IS1008b", "IS1009b",
    "TS3003b", "TS3003c",
)  # fmt: skip
_ANNOTATIONS = Path("ami") / "ami_public_manual_1.6.2.zip"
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
