"""Who-spoke-when's hand-offs to translation, cached in the Mac's Benchmark folder (ADR 179), each labelled by the
Stored model outputs played and every file of Voicewell's code but Bubbles', with its locked libraries: wider than
who-spoke-when's own code on purpose, so one is remade more often than needed but never wrongly reused. Entries are
safe to delete; a missing one is remade."""

import hashlib
import os
import pickle
from collections.abc import Iterable
from pathlib import Path

from voicewell.played_table import HandOff

# Voicewell's code in a checkout, and the one part of it a hand-off can't depend on: translation.
_CODE = Path("src", "voicewell")
_TRANSLATION = "bubbles"
# The libraries the code runs on, as locked.
_LOCKED = "uv.lock"
_KEPT = ".pickle"
# How many Clip plays a side played who-spoke-when for, and took its hand-off from the Mac's cache for instead, as its
# results.json keeps them: counts, not figures.
HAND_OFFS = "Who-spoke-when's hand-offs"


class HandOffs:
    """The hand-offs cached in `folder`, as the code in the checkout `code` plays them: reused only if `reuses`."""

    def __init__(self, folder: Path, code: Path, reuses: bool) -> None:
        self._folder = folder
        self.reuses = reuses
        self._code = _fingerprint(_code_files(code))

    def label(self, played_as: Iterable[str], stored_outputs: Iterable[Path]) -> str:
        """The label of the hand-off of a Clip in a Condition, `played_as` saying which and how, from the Stored model
        outputs in `stored_outputs`."""
        hashed = hashlib.sha256(self._code.encode())
        for each in played_as:
            hashed.update(f"{each}\n".encode())
        for file in sorted(stored_outputs):
            hashed.update(hashlib.sha256(file.read_bytes()).digest())
        return hashed.hexdigest()

    def reused(self, label: str) -> HandOff | None:
        """The hand-off labelled `label` to replay, if one is cached and may be reused; else None."""
        kept = self._folder / f"{label}{_KEPT}"
        if not self.reuses or not kept.exists():
            return None
        # Pickled, as it reads back only what this Mac's Benchmark wrote, labelled by the very code reading it.
        cached: HandOff = pickle.loads(kept.read_bytes())
        return cached

    def keep(self, label: str, hand_off: HandOff) -> None:
        """Caches `hand_off` by `label`; written whole under another name first, so players keeping at once,
        or a crash, leave no half file."""
        self._folder.mkdir(parents=True, exist_ok=True)
        kept = self._folder / f"{label}{_KEPT}"
        keeping = kept.with_name(f"{kept.name}.keeping-{os.getpid()}-{id(hand_off)}")
        keeping.write_bytes(pickle.dumps(hand_off))
        keeping.rename(kept)


def _code_files(checkout: Path) -> list[tuple[str, bytes]]:
    """Every file of the code in `checkout` but translation's, by its path there, and its locked libraries."""
    code = checkout / _CODE
    files = [
        file
        for file in code.rglob("*")
        if file.is_file()
        and file.relative_to(code).parts[0] != _TRANSLATION
        and not any(part.startswith(".") or part == "__pycache__" for part in file.relative_to(code).parts)
    ]
    if (checkout / _LOCKED).is_file():
        files.append(checkout / _LOCKED)
    return [(str(file.relative_to(checkout)), file.read_bytes()) for file in sorted(files)]


def _fingerprint(files: list[tuple[str, bytes]]) -> str:
    hashed = hashlib.sha256()
    for name, content in files:
        hashed.update(f"{name}\n{len(content)}\n".encode())
        hashed.update(content)
    return hashed.hexdigest()
