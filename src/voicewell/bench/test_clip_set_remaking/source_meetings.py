"""The Source meetings kept on the Mac: AMI's headset audio and its human word-timed transcripts (ADR 140)."""

import re
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Collection
from functools import partial
from pathlib import Path

import numpy as np
import soundfile

from voicewell.bench.test_clip_set_remaking.ami_mirror import AmiMirror
from voicewell.bench.replaying.test_clip_set import Span, Word
from voicewell.bench.test_clip_set_remaking.definitions import SOURCE_RATE, SourcePerson, Turn

NITE = "{http://nite.sourceforge.net/}"
# AMI's manual annotations, and the folder of its headset audio, `<meeting>.Headset-<channel>.wav`.
ANNOTATIONS = "ami_public_manual_1.6.2.zip"
AUDIO = "audio"
# AMI marks about half its laughs at a moment, with no length; the shortest laugh kept, in seconds, an unmeasured value.
SHORTEST_LAUGH_SECONDS = 0.3


def read_source_meetings(folder: Path, meetings: Collection[str], mirror: AmiMirror) -> list[SourcePerson]:
    """Every person of each of `meetings`, by AMI's name such as "IS1001b", each named by AMI's name for them across
    meetings. Headset audio missing from `folder` is first fetched from `mirror`.

    Each turn is one of AMI's segments, holding its timed words and cut tightly from its first word's start to its
    last word's end (ADR 140); segments with no word, or with an untimed one, are left out
    (docs/research/test-clips-and-ami-transcripts.md). Each laugh is one AMI marks as the person's own, by its times, and lasts long enough to be heard."""
    people = []
    with zipfile.ZipFile(folder / ANNOTATIONS) as annotations:
        listed = ElementTree.fromstring(annotations.read("corpusResources/meetings.xml"))
        for meeting in listed.iter("meeting"):
            name = meeting.get("observation", "")
            if name not in meetings:
                continue
            for speaker in meeting.iter("speaker"):
                # AMI's meetings.xml maps each speaker's letter to their headset's channel.
                audio = folder / AUDIO / f"{name}.Headset-{speaker.get('channel')}.wav"
                if not audio.exists():
                    mirror.fetch(name, audio.name, audio)
                turns, laughs = _turns_and_laughs(annotations, f"{name}.{speaker.get('nxt_agent')}")
                people.append(
                    SourcePerson(speaker.get("global_name", ""), name, turns, laughs, partial(_speech, audio))
                )
    return people


def _turns_and_laughs(annotations: zipfile.ZipFile, speaker: str) -> tuple[tuple[Turn, ...], tuple[Span, ...]]:
    """One speaker's segments, each with its words, and their laughs, from their words and segments files."""
    words: dict[str, Word | None] = {}
    order: list[str] = []
    laughs: list[Span] = []
    for element in ElementTree.fromstring(annotations.read(f"words/{speaker}.words.xml")):
        element_id = element.get(f"{NITE}id", "")
        order.append(element_id)
        start, end = element.get("starttime"), element.get("endtime")
        if element.tag == "w" and element.get("punc") != "true":
            words[element_id] = Word(element.text or "", float(start), float(end)) if start and end else None
        elif element.tag == "vocalsound" and element.get("type") == "laugh" and start and end:
            if float(end) - float(start) >= SHORTEST_LAUGH_SECONDS:
                laughs.append((float(start), float(end)))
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
    return tuple(turns), tuple(laughs)


def _speech(audio: Path, from_s: float, to_s: float) -> np.ndarray:
    samples, _ = soundfile.read(
        audio, start=round(from_s * SOURCE_RATE), stop=round(to_s * SOURCE_RATE), dtype="float32"
    )
    return np.asarray(samples)


def count_people(sources: list[SourcePerson]) -> tuple[int, int]:
    """How many different people `sources` hold, and how many of them are women."""
    people = {person.person for person in sources}
    # AMI's name for a person starts with F for a woman and M for a man.
    return len(people), sum(name.startswith("F") for name in people)
