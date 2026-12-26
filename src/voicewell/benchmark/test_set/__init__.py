import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import numpy.typing as npt
import soundfile

from voicewell.benchmark.machine import Stopped
from voicewell.benchmark.machine.remembered import written_whole
from voicewell.played_table import MIC_RATE, SimulatedPhone
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.languages import LANGUAGES

__all__ = ["MATERIAL", "Clip", "ClipPhone", "ComposedClip", "KeptTestSets", "Turn", "Word"]

MATERIAL = Path(__file__).parent / "material"
_NAMED_IN = "clips.json"

_SETS = "test-sets/"
_DESCRIPTION = "set.json"


@dataclass(frozen=True)
class Word:
    text: str
    start_s: float
    end_s: float


@dataclass(frozen=True)
class Turn:
    speaker: str
    start_s: float
    end_s: float
    words: tuple[Word, ...]
    language: str


@dataclass(frozen=True)
class ClipPhone:
    name: str
    file: str
    sha256: str
    taps_at_own_clock: float
    simulated: SimulatedPhone


@dataclass(frozen=True)
class Clip:
    name: str
    reference: tuple[Turn, ...]
    audio: str
    language: str
    phones: tuple[ClipPhone, ...]
    folder: Path

    def heard_by_first_phone_alone(self) -> "Clip":
        return replace(self, phones=self.phones[:1])

    def seconds(self) -> float:
        return float(soundfile.info(self.recording_of(self.phones[0])).duration)

    def recording_of(self, phone: ClipPhone) -> Path:
        return self.folder / phone.file

    def sound_of(self, phone: ClipPhone) -> npt.NDArray[np.int16]:
        return np.asarray(soundfile.read(self.recording_of(phone), dtype="int16")[0])


@dataclass(frozen=True)
class ComposedClip:
    name: str
    reference: tuple[Turn, ...]
    phones: tuple[tuple[ClipPhone, bytes], ...]
    people: Mapping[str, Mapping[str, object]]
    layout: Mapping[str, object]
    notes: Mapping[str, object]


@dataclass(frozen=True)
class KeptTestSets:
    material: Path
    shelf: HomeShelf
    copies: Path

    def has(self, language: str) -> bool:
        return self._fingerprint(language) is not None

    def clips(self, language: str) -> tuple[Clip, ...]:
        fingerprint = self._fingerprint(language)
        if fingerprint is None:
            raise Stopped(f"{LANGUAGES[language].english_name} has no Test set yet.")
        self._copy(fingerprint, name=_DESCRIPTION, sha256=fingerprint)
        clips = _read((self.copies / fingerprint / _DESCRIPTION).read_text(), self.copies / fingerprint)
        for phone in (phone for clip in clips for phone in clip.phones):
            self._copy(fingerprint, name=phone.file, sha256=phone.sha256)
        return clips

    def keep(self, language: str, clips: Sequence[ComposedClip], *, holds: str) -> str:
        description = _written(clips, language).encode()
        fingerprint = hashlib.sha256(description).hexdigest()
        files = {phone.file: content for clip in clips for phone, content in clip.phones}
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

    def _copy(self, fingerprint: str, *, name: str, sha256: str) -> None:
        copy = self.copies / fingerprint / name
        if copy.exists():
            return
        content = self.shelf.get(f"{_SETS}{fingerprint}/{name}")
        if hashlib.sha256(content).hexdigest() != sha256:
            raise Stopped(
                f"{name} came back from the Home shelf changed, so nothing was done; run the Benchmark again."
            )
        written_whole(copy, content)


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
    (language,) = described["spoken_languages"]
    clips = []
    for clip in described["clips"]:
        phones = tuple(
            ClipPhone(
                phone["name"],
                phone["file"],
                phone["sha256"],
                phone["taps_at_own_clock"],
                SimulatedPhone(
                    MIC_RATE,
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
        sent = [[phone.sha256, []] for phone in phones]
        audio = hashlib.sha256(json.dumps(sent).encode()).hexdigest()
        clips.append(Clip(clip["name"], turns, audio, language, phones, folder))
    return tuple(clips)
