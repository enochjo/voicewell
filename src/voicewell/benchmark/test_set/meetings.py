import re
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import numpy.typing as npt
import soundfile

from voicewell.benchmark.test_set import Turn, Word

_ANNOTATIONS = "ami_public_manual_1.6.2.zip"
_NITE = "{http://nite.sourceforge.net/}"
SOURCE_RATE = 16_000

_OWN_PAUSE_SECONDS = (0.2, 1.2)
_BETWEEN_SPEAKERS_SECONDS = (0.0, 1.0)
_FIRST_AT_SECONDS = 0.5
_TALKED_OVER_COUNTS = 2.0

type Sound = npt.NDArray[np.float64]


@dataclass(frozen=True)
class Stretch:
    speaker: str
    meeting: str
    turn: Turn
    headset: str = field(compare=False)

    @property
    def start_s(self) -> float:
        return self.turn.start_s

    @property
    def end_s(self) -> float:
        return self.turn.end_s


@dataclass(frozen=True)
class Placed:
    stretch: Stretch
    at_s: float

    @property
    def end_s(self) -> float:
        return self.at_s + self.stretch.end_s - self.stretch.start_s


@dataclass(frozen=True)
class Ami:
    folder: Path
    stretches: Mapping[str, Sequence[Stretch]]

    def speech(self, stretch: Stretch) -> Sound:
        samples, _ = soundfile.read(
            self.folder / "audio" / f"{stretch.headset}.wav",
            start=round(stretch.start_s * SOURCE_RATE),
            stop=round(stretch.end_s * SOURCE_RATE),
            dtype="float64",
        )
        return np.asarray(samples)


def read_ami(folder: Path, meetings: tuple[str, ...], language: str) -> Ami:
    theirs: dict[str, list[Stretch]] = {}
    with zipfile.ZipFile(folder / _ANNOTATIONS) as annotations:
        listed = ET.fromstring(annotations.read("corpusResources/meetings.xml"))
        for meeting in listed.iter("meeting"):
            name = meeting.get("observation", "")
            if name not in meetings:
                continue
            for listed_speaker in meeting.iter("speaker"):
                speaker = listed_speaker.get("global_name", "")
                headset = f"{name}.Headset-{listed_speaker.get('channel')}"
                turns = _ami_turns(
                    annotations, f"{name}.{listed_speaker.get('nxt_agent')}", speaker=speaker, language=language
                )
                theirs.setdefault(speaker, []).extend(Stretch(speaker, name, turn, headset) for turn in turns)
    return Ami(folder, theirs)


def _ami_turns(annotations: zipfile.ZipFile, agent: str, *, speaker: str, language: str) -> list[Turn]:
    words: dict[str, Word | None] = {}
    order: list[str] = []
    for element in ET.fromstring(annotations.read(f"words/{agent}.words.xml")):
        element_id = element.get(f"{_NITE}id", "")
        order.append(element_id)
        start, end = element.get("starttime"), element.get("endtime")
        if element.tag == "w" and element.get("punc") != "true":
            words[element_id] = Word(element.text or "", float(start), float(end)) if start and end else None
    turns = []
    for segment in ET.fromstring(annotations.read(f"segments/{agent}.segments.xml")).iter("segment"):
        child = segment.find(f"{_NITE}child")
        reached = re.findall(r"id\(([^)]+)\)", child.get("href", "") if child is not None else "")
        if not reached:
            continue
        said = [words[one] for one in order[order.index(reached[0]) : order.index(reached[-1]) + 1] if one in words]
        timed = [word for word in said if word is not None]
        if timed and len(timed) == len(said):
            turns.append(Turn(speaker, timed[0].start_s, timed[-1].end_s, tuple(timed), language))
    return sorted(turns, key=lambda turn: turn.start_s)


def in_real_order(
    rng: np.random.Generator,
    theirs: Mapping[str, Sequence[Stretch]],
    *,
    meeting: str,
    people: Sequence[str],
    clip_seconds: float,
) -> list[Placed]:
    said = sorted(
        (stretch for speaker in people for stretch in theirs[speaker] if stretch.meeting == meeting),
        key=lambda stretch: stretch.start_s,
    )
    removed = [
        stretch
        for speaker, stretches in theirs.items()
        if speaker not in people
        for stretch in stretches
        if stretch.meeting == meeting
    ]
    draws = rng.uniform(size=len(said))

    def worth(plan: Sequence[Placed]) -> float:
        turns = [sum(p.stretch.speaker == speaker for p in plan) for speaker in people]
        over = sum(
            max(0.0, min(p.stretch.end_s, other.end_s) - max(p.stretch.start_s, other.start_s))
            for p in plan
            for other in removed
        )
        return min(turns) - _TALKED_OVER_COUNTS * over

    plans = [_laid(said[first:], draws[first:], clip_seconds) for first in range(len(said))]
    return max(plans, key=worth)


def _laid(said: Sequence[Stretch], draws: npt.NDArray[np.float64], clip_seconds: float) -> list[Placed]:
    plan: list[Placed] = []
    cut = 0.0
    for stretch, draw in zip(said, draws, strict=True):
        if plan:
            last = max(plan, key=lambda placed: placed.stretch.end_s).stretch
            if any(p.stretch.speaker == stretch.speaker and p.stretch.end_s > stretch.start_s for p in plan):
                continue
            least, most = _OWN_PAUSE_SECONDS if last.speaker == stretch.speaker else _BETWEEN_SPEAKERS_SECONDS
            cut += max(0.0, stretch.start_s - last.end_s - (least + draw * (most - least)))
        at = _FIRST_AT_SECONDS + stretch.start_s - said[0].start_s - cut
        if at + stretch.end_s - stretch.start_s > clip_seconds:
            break
        plan.append(Placed(stretch, at))
    return plan
