"""Source meetings a Test set is made from: the AMI meetings' own recordings, each Speaker in a headset of their own, their Turns
timed word by word by hand; and which of them a Clip takes, laid from its start."""

import re
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundfile

from voicewell.benchmark.test_set import Turn, Word

# Where AMI keeps its meetings' words, in its folder, and how its files name things.
_ANNOTATIONS = "ami_public_manual_1.6.2.zip"
_NITE = "{http://nite.sourceforge.net/}"
# How many samples a second its headsets' audio holds.
SOURCE_RATE = 16_000

# The longest a silence between Turns is kept, drawn for each: after the same Speaker, and after the other. Guessed as
# natural pauses, the same Speaker's as for the earlier Clips where 2 to 4 Speakers talk (git tag big-tables-archive).
OWN_PAUSE_SECONDS = (0.2, 1.2)
BETWEEN_SPEAKERS_SECONDS = (0.0, 1.0)
_FIRST_AT_SECONDS = 0.5
# Picking where a Clip's Turns start, the most Turns win, short replies being where one person splits; each second a
# removed person talks over counts as this many Turns fewer, as their voice is faint in the Speaker's headset. Guessed.
_TALKED_OVER_COUNTS = 2.0


@dataclass(frozen=True)
class Stretch:
    """One Turn of a Speaker in a Source meeting, in seconds of it, heard in the audio of their `headset`."""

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
    """A Stretch in a Clip, from `at_s` seconds after its start."""

    stretch: Stretch
    at_s: float

    @property
    def end_s(self) -> float:
        return self.at_s + self.stretch.end_s - self.stretch.start_s


def read_ami(
    folder: Path, meetings: tuple[str, ...], language: str
) -> tuple[dict[str, list[Stretch]], Callable[[Stretch], np.ndarray]]:
    """Each Speaker of the Source meetings `meetings`, by their name there, with their turns in order, each a stretch
    heard in their headset, and how to read a stretch's speech; a turn with an untimed word is left out."""
    theirs: dict[str, list[Stretch]] = {}
    with zipfile.ZipFile(folder / _ANNOTATIONS) as annotations:
        listed = ElementTree.fromstring(annotations.read("corpusResources/meetings.xml"))
        for meeting in listed.iter("meeting"):
            name = meeting.get("observation", "")
            if name not in meetings:
                continue
            for listed_speaker in meeting.iter("speaker"):
                speaker = listed_speaker.get("global_name", "")
                headset = f"{name}.Headset-{listed_speaker.get('channel')}"
                turns = _ami_turns(annotations, f"{name}.{listed_speaker.get('nxt_agent')}", speaker, language)
                theirs.setdefault(speaker, []).extend(Stretch(speaker, name, turn, headset) for turn in turns)

    def speech(stretch: Stretch) -> np.ndarray:
        samples, _ = soundfile.read(
            folder / "audio" / f"{stretch.headset}.wav",
            start=round(stretch.start_s * SOURCE_RATE),
            stop=round(stretch.end_s * SOURCE_RATE),
            dtype="float64",
        )
        return np.asarray(samples)

    return theirs, speech


def _ami_turns(annotations: zipfile.ZipFile, agent: str, speaker: str, language: str) -> list[Turn]:
    words: dict[str, Word | None] = {}
    order: list[str] = []
    for element in ElementTree.fromstring(annotations.read(f"words/{agent}.words.xml")):
        element_id = element.get(f"{_NITE}id", "")
        order.append(element_id)
        start, end = element.get("starttime"), element.get("endtime")
        if element.tag == "w" and element.get("punc") != "true":
            words[element_id] = Word(element.text or "", float(start), float(end)) if start and end else None
    turns = []
    for segment in ElementTree.fromstring(annotations.read(f"segments/{agent}.segments.xml")).iter("segment"):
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
    meeting: str,
    people: Sequence[str],
    clip_seconds: float,
) -> list[Placed]:
    """`people`'s Turns in `meeting` in their real order, every other Speaker's left out and each silence shortened to a
    natural pause, as many as fit in `clip_seconds`: from where they take the most Turns that nobody removed talks over."""
    said = sorted(
        (stretch for speaker in people for stretch in theirs[speaker] if stretch.meeting == meeting),
        key=lambda stretch: stretch.start_s,
    )
    removed = [
        stretch for speaker, stretches in theirs.items() if speaker not in people for stretch in stretches
        if stretch.meeting == meeting
    ]  # fmt: skip
    # One draw for each silence before a Turn, so every start shortens a silence alike.
    draws = rng.uniform(size=len(said))

    def worth(plan: list[Placed]) -> float:
        turns = [sum(p.stretch.speaker == speaker for p in plan) for speaker in people]
        over = sum(
            max(0.0, min(p.stretch.end_s, other.end_s) - max(p.stretch.start_s, other.start_s))
            for p in plan
            for other in removed
        )
        return min(turns) - _TALKED_OVER_COUNTS * over

    plans = [_laid(said[first:], draws[first:], clip_seconds) for first in range(len(said))]
    return max(plans, key=worth)


def _laid(said: list[Stretch], draws: np.ndarray, clip_seconds: float) -> list[Placed]:
    """`said` laid from the clip's start in order, each silence cut to its drawn pause, while they fit."""
    plan: list[Placed] = []
    cut = 0.0
    for stretch, draw in zip(said, draws, strict=True):
        if plan:
            last = max(plan, key=lambda placed: placed.stretch.end_s).stretch
            # A Speaker's next Turn never starts before their last ends, so nobody talks over themselves.
            if any(p.stretch.speaker == stretch.speaker and p.stretch.end_s > stretch.start_s for p in plan):
                continue
            least, most = OWN_PAUSE_SECONDS if last.speaker == stretch.speaker else BETWEEN_SPEAKERS_SECONDS
            cut += max(0.0, stretch.start_s - last.end_s - (least + draw * (most - least)))
        at = _FIRST_AT_SECONDS + stretch.start_s - said[0].start_s - cut
        if at + stretch.end_s - stretch.start_s > clip_seconds:
            break
        plan.append(Placed(stretch, at))
    return plan
