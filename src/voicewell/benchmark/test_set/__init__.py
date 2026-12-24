"""Test sets: each Source language's Clips, kept on the Home shelf and copied to whatever machine plays them, the set named in
the material beside the code. A set's file is written and read here alone."""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

from voicewell.benchmark.mac import Stopped
from voicewell.benchmark.mac.remembered import written_whole
from voicewell.played_table import SimulatedPhone
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.languages import LANGUAGES

__all__ = ["MATERIAL", "Clip", "ClipPhone", "ComposedClip", "KeptTestSets", "Turn", "Word"]

# The material kept beside the code: in a folder for each language, which Test set is its own.
MATERIAL = Path(__file__).parent / "material"
_NAMED_IN = "clips.json"

# A set's folder on the Home shelf, named by the fingerprint of its description, and there its description's file.
_SETS = "test-sets/"
_DESCRIPTION = "set.json"


@dataclass(frozen=True)
class Word:
    """A word timed by a human transcriber, in seconds from the start of what it was said in."""

    text: str
    start_s: float
    end_s: float


@dataclass(frozen=True)
class Turn:
    """One turn of a Reference, in seconds from the start of what it was said in, by `speaker`, in their `language`, such as
    "eng_Latn"."""

    speaker: str
    start_s: float
    end_s: float
    words: tuple[Word, ...]
    language: str


@dataclass(frozen=True)
class ClipPhone:
    """A Phone of a Clip: its name, its Recording's file and that file's SHA-256, when it taps to record, on its own clock, and
    how it behaves."""

    name: str
    file: str
    sha256: str
    taps_at_own_clock: float
    simulated: SimulatedPhone


@dataclass(frozen=True)
class Clip:
    """A Clip of a Test set: its Reference, on its first Phone's Recording, its Phones, that first, and the Source languages its
    set was said in."""

    name: str
    reference: tuple[Turn, ...]
    # A fingerprint of everything its Phones send but when, by which its Stored model outputs are kept.
    audio: str
    source_languages: tuple[str, ...]
    phones: tuple[ClipPhone, ...]
    # Where this machine keeps its set's files.
    folder: Path

    def heard_by_first_phone_alone(self) -> "Clip":
        """It heard by its first Phone alone, the clock every other keeps to, as the Stored model outputs of all its
        Phones replay for that Phone."""
        return replace(self, phones=self.phones[:1])

    def seconds(self) -> float:
        """How long it plays."""
        return float(soundfile.info(self.recording_of(self.phones[0])).duration)

    def recording_of(self, phone: ClipPhone) -> Path:
        """The file of the Recording of `phone`, one of its Phones, on this machine."""
        return self.folder / phone.file

    def sound_of(self, phone: ClipPhone) -> np.ndarray:
        """The whole Recording of `phone`, one of its Phones, as 16-bit samples."""
        return np.asarray(soundfile.read(self.recording_of(phone), dtype="int16")[0])


@dataclass(frozen=True)
class ComposedClip:
    """A Clip just made, to be kept: its Reference; each Phone with its Recording's file, `content`; and what is noted of how it
    was made, for a person alone: of each Speaker by name, of its layout besides, and of the rest."""

    name: str
    reference: tuple[Turn, ...]
    phones: tuple[tuple[ClipPhone, bytes], ...]
    people: Mapping[str, Mapping[str, object]]
    layout: Mapping[str, object]
    notes: Mapping[str, object]


@dataclass(frozen=True)
class KeptTestSets:
    """The Test sets `material`, a folder, names, kept on `shelf`, each copied into the folder `copies` once."""

    material: Path
    shelf: HomeShelf
    copies: Path

    def has(self, language: str) -> bool:
        """Whether `language` has a Test set, so it can be played and translated from."""
        return self._fingerprint(language) is not None

    def clips(self, language: str) -> tuple[Clip, ...]:
        """Every Clip of the Test set of `language`, a Source language, in the set's order, each file of it copied here if it
        wasn't. Raises Stopped when it has none, or when a file comes back changed."""
        fingerprint = self._fingerprint(language)
        if fingerprint is None:
            raise Stopped(f"{LANGUAGES[language].english_name} has no Test set yet.")
        self._copy(fingerprint, _DESCRIPTION, fingerprint)
        clips = _read((self.copies / fingerprint / _DESCRIPTION).read_text(), self.copies / fingerprint)
        for phone in (phone for clip in clips for phone in clip.phones):
            self._copy(fingerprint, phone.file, phone.sha256)
        return clips

    def keep(self, language: str, clips: Sequence[ComposedClip], holds: str) -> str:
        """Keeps `clips` as the Test set of `language`, noting that it `holds` them, and gives its fingerprint."""
        description = _written(clips, language).encode()
        fingerprint = hashlib.sha256(description).hexdigest()
        files = {phone.file: content for clip in clips for phone, content in clip.phones}
        # Its description last, so a set whose description is kept is whole.
        files[_DESCRIPTION] = description
        for name, content in files.items():
            self.shelf.put(f"{_SETS}{fingerprint}/{name}", content)
            written_whole(self.copies / fingerprint / name, content)
        named_in = self.material / language / _NAMED_IN
        named_in.parent.mkdir(parents=True, exist_ok=True)
        named_in.write_text(json.dumps({"test": fingerprint, "test_holds": holds}, indent=1) + "\n")
        return fingerprint

    def _fingerprint(self, language: str) -> str | None:
        named_in = self.material / language / _NAMED_IN
        return json.loads(named_in.read_text())["test"] if named_in.exists() else None

    def _copy(self, fingerprint: str, name: str, sha256: str) -> None:
        """Copies here the file `name` of the set `fingerprint`, whose content's SHA-256 is `sha256`, unless it is here."""
        copy = self.copies / fingerprint / name
        if copy.exists():
            return
        content = self.shelf.get(f"{_SETS}{fingerprint}/{name}")
        if hashlib.sha256(content).hexdigest() != sha256:
            raise Stopped(
                f"{name} came back from the Home shelf changed, so nothing was done; run the Benchmark again."
            )
        written_whole(copy, content)


# The one format of a set's description. It is the kept set's, whose fingerprint names it, so it can't be changed for it.


def _written(clips: Sequence[ComposedClip], language: str) -> str:
    described = [
        {
            **clip.notes,
            "name": clip.name,
            "phones": [
                {
                    "name": phone.name,
                    "file": phone.file,
                    "sha256": phone.sha256,
                    "taps_at_own_clock": phone.taps_at_own_clock,
                    "clock_offset": phone.simulated.clock_offset,
                    "drift_ppm": phone.simulated.drift_ppm,
                    "round_trips": phone.simulated.round_trips,
                    "seed": phone.simulated.seed,
                }
                for phone, _ in clip.phones
            ],
            "reference": [
                {
                    "speaker": turn.speaker,
                    "start_s": turn.start_s,
                    "end_s": turn.end_s,
                    "words": [asdict(word) for word in turn.words],
                }
                for turn in clip.reference
            ],
            "layout": {
                **clip.layout,
                "people": [
                    {"speaker": speaker, "language": spoken, **clip.people[speaker]}
                    for speaker, spoken in sorted({(turn.speaker, turn.language) for turn in clip.reference})
                ],
            },
        }
        for clip in clips
    ]
    return json.dumps({"spoken_languages": [language], "clips": described}, indent=1, sort_keys=True)


def _read(description: str, folder: Path) -> tuple[Clip, ...]:
    described = json.loads(description)
    return tuple(_clip(clip, tuple(described["spoken_languages"]), folder) for clip in described["clips"])


def _clip(clip: dict[str, Any], source_languages: tuple[str, ...], folder: Path) -> Clip:
    phones = tuple(
        ClipPhone(
            phone["name"],
            phone["file"],
            phone["sha256"],
            phone["taps_at_own_clock"],
            SimulatedPhone(
                clock_offset=phone["clock_offset"],
                drift_ppm=phone["drift_ppm"],
                round_trips=(phone["round_trips"][0], phone["round_trips"][1]),
                seed=phone["seed"],
            ),
        )
        for phone in clip["phones"]
    )
    speaks = {person["speaker"]: person["language"] for person in clip["layout"]["people"]}
    turns = tuple(
        Turn(
            turn["speaker"],
            turn["start_s"],
            turn["end_s"],
            tuple(Word(**word) for word in turn["words"]),
            speaks[turn["speaker"]],
        )
        for turn in clip["reference"]
    )
    # Each Phone's gaps, which none has, are still named, or every Stored model output would be filed under another name.
    sent = [[phone.sha256, []] for phone in phones]
    audio = hashlib.sha256(json.dumps(sent).encode()).hexdigest()
    return Clip(clip["name"], turns, audio, source_languages, phones, folder)
