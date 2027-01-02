import os
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import httpx2
from huggingface_hub import snapshot_download

from voicewell.shared.settings import read_settings
from voicewell.shared.speech_models import Download, SpeechModels
from voicewell.shared.voiceprint_file import voiceprint_file

__all__ = ["diarizer_folder", "download_all", "speech_model_folder"]

_DIARIZER = "nvidia/Nemotron-3-Diarization"
_DIARIZER_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
_NEEDED = ("*.json", "*.jinja", "model.safetensors")


def speech_model_folder(model: Download) -> str:
    return _folder(model.name, revision=model.revision)


def diarizer_folder() -> str:
    return _folder(_DIARIZER, revision=_DIARIZER_REVISION)


def download_all(speech_models: SpeechModels) -> None:
    of_speech = (partial(speech_model_folder, model) for model in speech_models.downloads_for("NVIDIA"))
    with ThreadPoolExecutor() as at_once:
        list(at_once.map(lambda download: download(), [diarizer_folder, voiceprint_file, *of_speech]))


def _folder(name: str, *, revision: str) -> str:
    try:
        return snapshot_download(name, revision=revision, allow_patterns=list(_NEEDED))
    except (httpx2.HTTPError, RuntimeError) as failed:
        raise OSError(f"{name} couldn't be downloaded: {failed}") from failed


if __name__ == "__main__":
    download_all(read_settings(os.environ, SpeechModels))
