import io
import tarfile
import unicodedata
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Protocol

import numpy as np
import numpy.typing as npt
import soundfile
import torch
from huggingface_hub import hf_hub_download, snapshot_download
from omnivoice import OmniVoice

from voicewell.benchmark import RATE, Stopped
from voicewell.shared.languages import LANGUAGES, SpokenLanguage
from voicewell.shared.voiceprint_file import voiceprint_file
from voicewell.shared.voiceprints import RATE as HEARD_RATE
from voicewell.shared.voiceprints import VoiceprintModel

_MODEL = "k2-fsa/OmniVoice"
_MODEL_REVISION = "3fc979d1cd72492cd679c5ac2611e0d7ac047ba1"
_FLEURS = "google/fleurs"
_SILENCE_AROUND_SECONDS = 0.4
_TRIES = 8
_FLEURS_REVISION = "70bb2e84b976b7e960aa89f1c648e09c59f894dd"


@dataclass(frozen=True)
class _Recording:
    sound: torch.Tensor
    words: str


class _Model(Protocol):
    sampling_rate: int

    def generate(self, **_asked: str | float | tuple[torch.Tensor, int]) -> list[npt.NDArray[np.float32]]: ...


class _Loads(Protocol):
    def __call__(self, folder: str, **_options: str | torch.dtype) -> _Model: ...


class OmniVoiceCloner:
    def __init__(self, recordings: Collection[str]) -> None:
        if not torch.cuda.is_available():
            raise Stopped("Voices are cloned on a GPU, and this machine has none: scripts/bench make-on-gpu rents one.")
        self._recordings = {
            f"{folder}/{name}": recording
            for folder in sorted({str(PurePath(each).parent) for each in recordings})
            for name, recording in _fetched(
                folder, {PurePath(each).name for each in recordings if str(PurePath(each).parent) == folder}
            )
        }
        self._voiceprint = VoiceprintModel(voiceprint_file(), device=torch.device("cpu"))
        torch.manual_seed(0)
        loaded: _Loads = OmniVoice.from_pretrained
        self._model = loaded(
            snapshot_download(_MODEL, revision=_MODEL_REVISION), device_map="cuda:0", dtype=torch.float16
        )
        assert self._model.sampling_rate == RATE, "OmniVoice speaks at another rate"

    @torch.inference_mode()
    def voiceprint(self, recording: str) -> Sequence[float]:
        voiceprint: list[float] = self._voiceprint(self._recordings[recording].sound).tolist()
        return voiceprint

    def says(self, text: str, *, language: SpokenLanguage, like: str) -> npt.NDArray[np.float32]:
        person = self._recordings[like]
        seconds_a_letter = len(person.sound) / HEARD_RATE / _letters(person.words)
        for _ in range(_TRIES):
            (clip,) = self._model.generate(
                text=text,
                language=LANGUAGES[language].device_tag,
                ref_audio=(person.sound, HEARD_RATE),
                ref_text=person.words,
                duration=_SILENCE_AROUND_SECONDS + _letters(text) * seconds_a_letter,
            )
            if len(clip):
                return clip
        raise Stopped(f"OmniVoice makes no sound of “{text}”. Say it in more words.")


def _letters(text: str) -> int:
    return sum(unicodedata.category(letter)[0] in "LMN" for letter in text)


def _fetched(folder: str, names: Collection[str]) -> Iterator[tuple[str, _Recording]]:
    language, split = PurePath(folder).parts
    listed = [
        line.split("\t")
        for line in Path(_from_fleurs(f"data/{language}/{split}.tsv")).read_text(encoding="utf-8").splitlines()
    ]
    words = {row[1]: row[2] for row in listed}
    if unknown := set(names) - set(words):
        raise Stopped(f"FLEURS has no recording {', '.join(sorted(unknown))} in {folder}.")
    with tarfile.open(_from_fleurs(f"data/{language}/audio/{split}.tar.gz"), "r|gz") as recordings:
        for member in recordings:
            name = PurePath(member.name).name
            if name in names and (kept := recordings.extractfile(member)) is not None:
                sound, rate = soundfile.read(io.BytesIO(kept.read()), dtype="float32")
                assert rate == HEARD_RATE, f"{name} was recorded at another rate"
                yield name, _Recording(torch.from_numpy(sound), words[name])


def _from_fleurs(name: str) -> str:
    return hf_hub_download(_FLEURS, name, repo_type="dataset", revision=_FLEURS_REVISION)
