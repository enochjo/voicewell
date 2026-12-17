"""Who-spoke-when's hand-offs to translation, cached in the Mac's Benchmark folder, each labelled by the
Stored model outputs played, every file of Voicewell's code but Bubbles' and the shipped Config, with its locked
libraries, and the Config's entries that can change a Transcript: wider than who-spoke-when's own on purpose, so one is remade more often than
needed but never wrongly reused. Entries are safe to delete; a missing one is remade."""

import hashlib
import os
import pickle
import uuid
from collections.abc import Callable, Iterable
from pathlib import Path, PurePath

from voicewell.played_table import HandOff
from voicewell.settings import SHIPPED_CONFIG, Config

# Voicewell's code in a checkout, and the one part of it a hand-off can't depend on: translation.
_CODE = Path("src", "voicewell")
_TRANSLATION = "bubbles"
# The shipped Config, kept among the code, which labels nothing by its text: the entries played label what they change.
_SHIPPED_CONFIG = PurePath(SHIPPED_CONFIG.name)
# The libraries the code runs on, as locked.
_LOCKED = "uv.lock"
_KEPT = ".pickle"
# How many Clip plays a run played who-spoke-when for, and took its hand-off from the Mac's cache for instead, as its
# results.json keeps them: counts, not figures.
HAND_OFFS = "Who-spoke-when's hand-offs"


class HandOffs:
    """The hand-offs cached in `folder`, as the code in the checkout `code` plays them playing `config`: reused, and
    kept, only if `reuses`, as a part that never reuses plays by numbers of its own (ADR 181)."""

    def __init__(self, folder: Path, code: Path, config: Config, reuses: bool) -> None:
        self._folder = folder
        self.reuses = reuses
        self._code = code_fingerprint(code, lambda file: file.parts[0] != _TRANSLATION) + config.transcript_fingerprint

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
        """Caches `hand_off` by `label`, if hand-offs are reused."""
        if not self.reuses:
            return
        self._folder.mkdir(parents=True, exist_ok=True)
        written_whole(self._folder / f"{label}{_KEPT}", pickle.dumps(hand_off))


def written_whole(file: Path, content: bytes) -> None:
    """Writes `content` into `file`, whole: a crash, or others writing it at once, never leaves half a file."""
    writing = file.with_name(f"{file.name}.writing-{os.getpid()}-{uuid.uuid4().hex}")
    writing.write_bytes(content)
    writing.rename(file)


def code_fingerprint(checkout: Path, counts: Callable[[PurePath], bool]) -> str:
    """A fingerprint of each file of Voicewell's code in `checkout` that `counts`, by its path within the code, but the
    shipped Config, and of its locked libraries."""
    code = checkout / _CODE
    files = [
        file
        for file in code.rglob("*")
        if file.is_file()
        and file.relative_to(code) != _SHIPPED_CONFIG
        and counts(file.relative_to(code))
        and not any(part.startswith(".") or part == "__pycache__" for part in file.relative_to(code).parts)
    ]
    if (checkout / _LOCKED).is_file():
        files.append(checkout / _LOCKED)
    hashed = hashlib.sha256()
    for file in sorted(files):
        content = file.read_bytes()
        hashed.update(f"{file.relative_to(checkout)}\n{len(content)}\n".encode())
        hashed.update(content)
    return hashed.hexdigest()
