import argparse
import hashlib
import json
import math
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, get_args

import httpx2
import torch
from huggingface_hub import HfApi, snapshot_download
from safetensors import safe_open
from transformers import AutoModelForCTC, AutoModelForMultimodalLM

from voicewell.session.listener.speech_models.nvidia import NUMBERS
from voicewell.shared.speech_models import CTC, LLM, ModelSize, SpeechModel, half_size_name

_WEIGHTS = "model.safetensors"
_LICENCE = "https://www.apache.org/licenses/LICENSE-2.0.txt"
_WHAT_CHANGED = """\
# {ours}

This is [{original}](https://huggingface.co/{original}) at half the size, for a quicker download.
[Voicewell](https://voicewell.stream) made it from revision
[`{revision}`](https://huggingface.co/{original}/tree/{revision}).

**What was changed:** the weights were rounded from `float32` to `bfloat16`, and `dtype` in `config.json` says so.
Loaded with `dtype=torch.bfloat16`, every tensor is the same, bit for bit, as the original loaded that way.
To run in any other precision, start from the original.

The original is under the Apache License 2.0, and so is this copy. All credit for the model goes to its authors.
Their own description follows.

---

"""

type _Kind = Literal["ctc", "llm"]


class _Asked(argparse.Namespace):
    kind: _Kind
    size: ModelSize


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="scripts/half-size-model",
        description="Publish a bfloat16 copy of a speech model on Hugging Face. Running it again changes nothing.",
    )
    parser.add_argument("kind", choices=get_args(_Kind.__value__))
    parser.add_argument("size", choices=get_args(ModelSize.__value__))
    asked = parser.parse_args(namespace=_Asked())
    original = {"ctc": CTC, "llm": LLM}[asked.kind][asked.size]
    ours = half_size_name(original.name)
    source = Path(snapshot_download(original.name, revision=original.revision))
    with TemporaryDirectory() as made:
        copy = Path(made)
        _write_copy(source, to=copy)
        _describe(original, copy, ours=ours)
        if _loaded(asked.kind, source) != _loaded(asked.kind, copy):
            sys.exit(f"The copy of {original.name} doesn't load as the original does, so it wasn't published.")
        hub = HfApi()
        hub.create_repo(ours, exist_ok=True)
        hub.upload_folder(
            repo_id=ours, folder_path=copy, commit_message=f"Copy {original.name} at {original.revision} as bfloat16"
        )
        print(f"{ours} {hub.model_info(ours).sha} {(copy / _WEIGHTS).stat().st_size / 1e9:.1f} GB")


def _write_copy(source: Path, *, to: Path) -> None:
    for file in source.iterdir():
        if file.name != _WEIGHTS:
            shutil.copyfile(file, to / file.name)
    config = json.loads((source / "config.json").read_text())
    (to / "config.json").write_text(json.dumps(config | {"dtype": "bfloat16"}, indent=2) + "\n")
    _round(source / _WEIGHTS, to=to / _WEIGHTS)


def _round(original: Path, *, to: Path) -> None:
    with safe_open(original, framework="pt") as weights, to.open("wb") as copy:
        header: dict[str, object] = {"__metadata__": {"format": "pt"}}
        end = 0
        names = sorted(weights.keys())
        for name in names:
            shape = weights.get_slice(name).get_shape()
            start, end = end, end + math.prod(shape) * NUMBERS.itemsize
            header[name] = {"dtype": "BF16", "shape": shape, "data_offsets": [start, end]}
        written = json.dumps(header, separators=(",", ":")).encode()
        written += b" " * (-len(written) % 8)
        copy.write(len(written).to_bytes(8, "little") + written)
        for name in names:
            copy.write(_bytes_of(weights.get_tensor(name).to(NUMBERS)))


def _bytes_of(tensor: torch.Tensor) -> memoryview:
    return tensor.contiguous().view(-1).view(torch.uint8).numpy().data


def _describe(original: SpeechModel, copy: Path, *, ours: str) -> None:
    card = (copy / "README.md").read_text(encoding="utf-8")
    _, about, description = card.split("---\n", 2)
    about += f"base_model: {original.name}\nbase_model_relation: quantized\n"
    what_changed = _WHAT_CHANGED.format(ours=ours, original=original.name, revision=original.revision)
    (copy / "README.md").write_text(f"---\n{about}---\n\n{what_changed}{description}")
    (copy / "LICENSE").write_text(httpx2.get(_LICENCE).raise_for_status().text)


def _loaded(kind: _Kind, folder: Path) -> Mapping[str, str]:
    as_loaded = {"ctc": AutoModelForCTC, "llm": AutoModelForMultimodalLM}[kind]
    model = as_loaded.from_pretrained(folder, local_files_only=True, dtype=NUMBERS)
    return {
        name: f"{tensor.dtype} {tensor.shape} {hashlib.sha256(_bytes_of(tensor)).hexdigest()}"
        for name, tensor in model.state_dict().items()
    }


if __name__ == "__main__":
    main()
