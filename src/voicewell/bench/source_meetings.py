"""The Source meetings kept on the Mac: AMI's headset audio and its human word-timed transcripts (ADR 64)."""

import re
import xml.etree.ElementTree as ElementTree
import zipfile
from functools import partial
from pathlib import Path

import numpy as np
import soundfile

from voicewell.bench.test_clip_set import SOURCE_RATE, SourcePerson, Turn, Word

NITE = "{http://nite.sourceforge.net/}"
# AMI's manual annotations, and the folder of its headset audio, `<meeting>.Headset-<channel>.wav`.
ANNOTATIONS = "ami_public_manual_1.6.2.zip"
AUDIO = "audio"


def read_source_meetings(folder: Path) -> list[SourcePerson]:
    """Every person of every meeting whose headset audio is in `folder`, each named by AMI's name for them across
    meetings. Each turn is one of AMI's segments, holding its timed words and cut tightly from its first word's start
    to its last word's end (ADR 64); segments with no word, or with an untimed one, are left out
    (docs/research/test-clips-and-ami-transcripts.md)."""
    people = []
    with zipfile.ZipFile(folder / ANNOTATIONS) as annotations:
        meetings = ElementTree.fromstring(annotations.read("corpusResources/meetings.xml"))
        for meeting in meetings.iter("meeting"):
            name = meeting.get("observation", "")
            for speaker in meeting.iter("speaker"):
                # AMI's meetings.xml maps each speaker's letter to their headset's channel.
                audio = folder / AUDIO / f"{name}.Headset-{speaker.get('channel')}.wav"
                if audio.exists():
                    turns = _turns(annotations, f"{name}.{speaker.get('nxt_agent')}")
                    people.append(SourcePerson(speaker.get("global_name", ""), name, turns, partial(_speech, audio)))
    return people


def _turns(annotations: zipfile.ZipFile, speaker: str) -> tuple[Turn, ...]:
    """One speaker's segments, each with its words, from their words and segments files."""
    words: dict[str, Word | None] = {}
    order: list[str] = []
    for element in ElementTree.fromstring(annotations.read(f"words/{speaker}.words.xml")):
        element_id = element.get(f"{NITE}id", "")
        order.append(element_id)
        if element.tag == "w" and element.get("punc") != "true":
            start, end = element.get("starttime"), element.get("endtime")
            words[element_id] = Word(element.text or "", float(start), float(end)) if start and end else None
    turns = []
    for segment in ElementTree.fromstring(annotations.read(f"segments/{speaker}.segments.xml")).iter("segment"):
        child = segment.find(f"{NITE}child")
        reached = re.findall(r"id\(([^)]+)\)", child.get("href", "") if child is not None else "")
        if not reached:
            continue
        said = [words[one] for one in order[order.index(reached[0]) : order.index(reached[-1]) + 1] if one in words]
        timed = [word for word in said if word is not None]
        if timed and len(timed) == len(said):
            turns.append(Turn(timed[0].start_s, timed[-1].end_s, tuple(timed)))
    return tuple(turns)


def _speech(audio: Path, from_s: float, to_s: float) -> np.ndarray:
    samples, _ = soundfile.read(
        audio, start=round(from_s * SOURCE_RATE), stop=round(to_s * SOURCE_RATE), dtype="float32"
    )
    return np.asarray(samples)
