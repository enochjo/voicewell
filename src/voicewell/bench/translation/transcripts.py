"""The Test meetings' transcripts, read from their collection's own zip kept on the Mac: AMI's, or AI Hub's sample of
meeting speech (dataset 464). Neither's words are ever kept in git."""

import json
import re
import unicodedata
import xml.etree.ElementTree as ElementTree
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any

from voicewell.bench.stopped import Stopped
from voicewell.bench.timed_turns import Turn, Word

# Source audio and its transcripts are filed by the collection they come from, which may hold several languages.
_AMI = Path("sources") / "ami"
_ANNOTATIONS = _AMI / "ami_public_manual_1.6.2.zip"
# Where the Mac kept AMI before sources were filed by collection.
_AMI_BEFORE = Path("ami")
_NITE = "{http://nite.sourceforge.net/}"
# AI Hub's sample, as its own zip, under whatever name AI Hub gave it.
_AIHUB = Path("sources") / "aihub-464"
# AI Hub's notation, undone in order: noise, (said)/(written) or (said)/(idiom), tags such as /(bgm), bracketed names,
# a name's @, and a filler's drawn-out tilde, though not a range's, as in 2~3년.
_UNHEARD = re.compile(r"\(\(\)\)")
_DUAL = re.compile(r"\(([^()]*)\)/\(([^()]*)\)")
_IDIOM = "idiom"
_TAG = re.compile(r"/\([^()]*\)")
_BRACKETED = re.compile(r"\(([^()]*)\)")
_DRAWN_OUT = re.compile(r"~(?!\d)")


@dataclass(frozen=True)
class Meeting:
    """One Test meeting by its name in its collection, such as AMI's "IS1001b": every turn, in the order begun, each
    speaker by the collection's own name for them, timed in seconds of the meeting."""

    name: str
    turns: tuple[Turn, ...]


@dataclass(frozen=True)
class WrittenWord(Word):
    """A word of a Test meeting, with the punctuation the transcriber wrote straight after it, such as "." or "?",
    which is no word said."""

    punctuation: str = ""


def as_written(word: Word) -> str:
    """`word` as the transcriber wrote it, with any punctuation written straight after it."""
    return word.text + (word.punctuation if isinstance(word, WrittenWord) else "")


def written(turn: Turn) -> str:
    """`turn`'s words, as one line, as the transcriber wrote them, punctuation kept."""
    return " ".join(as_written(word) for word in turn.words)


def read_meetings(bench_folder: Path, source: str, spoken: str, names: tuple[str, ...]) -> tuple[Meeting, ...]:
    """The meetings `names`, said in `spoken`, of the collection `source`, read from its zip in `bench_folder`. Raises
    Stopped when the Bench reads no such collection, or its zip or a meeting is missing."""
    if (reader := _READERS.get(source)) is None:
        raise Stopped(f'The Bench can\'t read Test meetings from "{source}", only from {", ".join(_READERS)}.')
    return reader(bench_folder, spoken, names)


def _ami_meetings(bench_folder: Path, spoken: str, names: tuple[str, ...]) -> tuple[Meeting, ...]:
    """The meetings `names`, read from AMI's zip, each turn an AMI segment. A turn with an untimed word is left out."""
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
            turns = [turn for speaker in speakers for turn in _turns(annotations, name, speaker, spoken)]
            meetings.append(Meeting(name, tuple(sorted(turns, key=lambda turn: (turn.start_s, turn.speaker)))))
    return tuple(meetings)


def _aihub_meetings(bench_folder: Path, spoken: str, names: tuple[str, ...]) -> tuple[Meeting, ...]:
    """The meetings `names`, each one of AI Hub's labelling JSON files, found by name in any zip AI Hub's sample came
    in. A turn with nothing said but noise is left out."""
    folder = bench_folder / _AIHUB
    zips = sorted(folder.glob("*.zip"))
    if not zips:
        raise Stopped(f"AI Hub's sample isn't on the Mac: {folder} holds no zip.")
    found: dict[str, dict[str, Any]] = {}
    for kept in zips:
        # Python reads each name from the zip's Unicode field, so Korean folder names come out whole.
        with zipfile.ZipFile(kept) as sample:
            for entry in sample.namelist():
                if (file := PurePosixPath(entry)).suffix == ".json" and file.stem in names:
                    found[file.stem] = json.loads(sample.read(entry))
    if missing := [name for name in names if name not in found]:
        raise Stopped(f"AI Hub's sample on the Mac holds no meeting {missing[0]}.")
    meetings = []
    for name in names:
        turns = [turn for said in found[name]["utterance"] if (turn := aihub_turn(said, spoken)) is not None]
        meetings.append(Meeting(name, tuple(sorted(turns, key=lambda turn: (turn.start_s, turn.speaker)))))
    return tuple(meetings)


def aihub_turn(said: dict[str, Any], spoken: str) -> Turn | None:
    """One of AI Hub's utterances, said in `spoken`, as a turn: its written side, punctuation kept, each word timed an
    equal share of the utterance. None when nothing was said but noise."""
    form = _UNHEARD.sub(" ", said["form"])
    form = _DUAL.sub(lambda dual: dual[1] if dual[2] == _IDIOM else dual[2], form)
    form = _DRAWN_OUT.sub("", _BRACKETED.sub(r"\1", _TAG.sub(" ", form))).replace("@", "")
    words: list[tuple[str, str]] = []
    for text, punctuation in map(_split_punctuation, form.split()):
        if text:
            words.append((text, punctuation))
        elif words:
            # Punctuation left alone, its word made out by no one, follows the word before.
            words[-1] = (words[-1][0], words[-1][1] + punctuation)
    if not words:
        return None
    start, end = float(said["start"]), float(said["end"])
    each = (end - start) / len(words)
    return Turn(
        said["speaker_id"],
        start,
        end,
        tuple(
            WrittenWord(text, start + place * each, start + (place + 1) * each, punctuation)
            for place, (text, punctuation) in enumerate(words)
        ),
        spoken,
    )


def _split_punctuation(piece: str) -> tuple[str, str]:
    """`piece`, written between spaces, as its word and the punctuation written straight after it."""
    word = piece
    while word and unicodedata.category(word[-1]).startswith("P"):
        word = word[:-1]
    return word, piece[len(word) :]


def ami_filed_by_collection(bench_folder: Path) -> bool:
    """Moves AMI's files in `bench_folder` from where the Mac kept them before sources were filed by collection, if
    still there; whether any moved."""
    before, filed = bench_folder / _AMI_BEFORE, bench_folder / _AMI
    if not before.exists() or filed.exists():
        return False
    filed.parent.mkdir(parents=True, exist_ok=True)
    before.rename(filed)
    return True


def _turns(annotations: zipfile.ZipFile, meeting: str, speaker: str, spoken: str) -> list[Turn]:
    """Every turn `speaker` took in `meeting`, said in `spoken`, AMI's punctuation kept with the word it follows, as no
    word said."""
    words: dict[str, WrittenWord | None] = {}
    order: list[str] = []
    last = ""
    for element in ElementTree.fromstring(annotations.read(f"words/{meeting}.{speaker}.words.xml")):
        element_id = element.get(f"{_NITE}id", "")
        order.append(element_id)
        start, end = element.get("starttime"), element.get("endtime")
        if element.tag != "w":
            continue
        if element.get("punc") != "true":
            words[element_id] = WrittenWord(element.text or "", float(start), float(end)) if start and end else None
            last = element_id
        elif (before := words.get(last)) is not None:
            words[last] = replace(before, punctuation=before.punctuation + (element.text or ""))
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
            turns.append(Turn(speaker, timed[0].start_s, timed[-1].end_s, tuple(timed), spoken))
    return turns


# How each collection's meetings are read, by the collection's name as Bench material names it.
_READERS: dict[str, Callable[[Path, str, tuple[str, ...]], tuple[Meeting, ...]]] = {
    "ami": _ami_meetings,
    "aihub-464": _aihub_meetings,
}
