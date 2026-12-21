"""The Model mirror: every pinned model's files, kept by their content where the project controls them, and read by
anyone with no key. A model is fetched from its source once, when it's added (scripts/mirror-model); every program
then reads it from here, and checks every file it reads against its content."""

import hashlib
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import httpx2

__all__ = ["BUCKET", "PinnedModel", "folder"]

# The mirror's bucket on Tigris, apart from the Home shelf's, which anyone may read and only the owner's key writes,
# and where it answers with no key; each file is kept under its SHA-256, in hex.
BUCKET = "voicewell-models"
_ADDRESS = f"https://{BUCKET}.fly.storage.tigris.dev/"
# Where this machine keeps what it read, shared by every checkout and program on it.
_KEPT = Path.home() / ".cache" / "voicewell" / "models"
# How long the mirror may be silent before a read fails, in seconds; unmeasured.
_SILENT_SECONDS = 60
_CHUNK = 1 << 20


@dataclass(frozen=True)
class PinnedModel:
    """A model at one build: its `files`, each name in its folder with its content's SHA-256; where it was first
    `fetched_from`, naming the build in words; and the `licence` it is redistributed under."""

    fetched_from: str
    licence: str
    files: Mapping[str, str]


def folder(model: PinnedModel) -> Path:
    """A folder on this machine holding `model`'s files under their names, read from the mirror the first time only.
    Raises when the mirror can't be reached, or a file read differs from its pin."""
    named = _KEPT / "by-name" / hashlib.sha256(repr(sorted(model.files.items())).encode()).hexdigest()
    named.mkdir(parents=True, exist_ok=True)
    for name, content_hash in model.files.items():
        link = named / name
        if not link.exists():
            link.unlink(missing_ok=True)
            link.symlink_to(_read(content_hash))
    return named


def _read(content_hash: str) -> Path:
    """The file whose content's SHA-256 is `content_hash`, read from the mirror unless this machine has it."""
    kept = _KEPT / "by-hash" / content_hash
    if kept.exists():
        return kept
    kept.parent.mkdir(parents=True, exist_ok=True)
    # Named for this process, so two programs reading the same file at once never write into one another's.
    arriving = kept.with_name(f"{content_hash}.{os.getpid()}.arriving")
    read = hashlib.sha256()
    with httpx2.stream("GET", _ADDRESS + content_hash, timeout=_SILENT_SECONDS) as answer, arriving.open("wb") as out:
        answer.raise_for_status()
        for chunk in answer.iter_bytes(_CHUNK):
            read.update(chunk)
            out.write(chunk)
    if read.hexdigest() != content_hash:
        arriving.unlink()
        raise ValueError(f"The Model mirror's file {content_hash} reads as {read.hexdigest()}")
    arriving.replace(kept)
    return kept
