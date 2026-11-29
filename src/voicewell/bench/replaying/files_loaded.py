"""Which of Voicewell's files a process has loaded (ADR 72): every module of its code imported, and every other file
of its code opened, as the Scoring's word lists, from the moment Replaying was first imported in it; so a side's
label covers a constant in a file whose functions never ran, as well as one they read."""

import os
import sys
from pathlib import Path

import voicewell

# Voicewell's code, and the checkout it is in, whose paths files are named by.
_CODE = Path(voicewell.__file__).parent
_CHECKOUT = _CODE.parents[1]
_opened: set[str] = set()


def _note_opened(event: str, arguments: tuple[object, ...]) -> None:
    """Notes each file of Voicewell's code opened, by its whole path."""
    if event == "open" and isinstance(path := arguments[0], str | os.PathLike):
        opened = os.path.abspath(os.fspath(path))
        if opened.startswith(f"{_CODE}{os.sep}") and "__pycache__" not in opened:
            _opened.add(opened)


# Before Replaying loads anything else, so the files its own modules open as they load are noted too.
sys.addaudithook(_note_opened)


def files_loaded() -> frozenset[str]:
    """Every file of Voicewell's code this process has loaded, each by its path in the checkout, as
    "src/voicewell/hearing/__init__.py"."""
    return modules_loaded() | frozenset(str(Path(path).relative_to(_CHECKOUT)) for path in _opened)


def modules_loaded() -> frozenset[str]:
    """The file of every module of Voicewell's code this process has imported, as `files_loaded` names it."""
    modules = {getattr(module, "__file__", None) for module in list(sys.modules.values())}
    return frozenset(
        str(Path(path).relative_to(_CHECKOUT))
        for path in modules
        if isinstance(path, str) and path.startswith(f"{_CODE}{os.sep}")
    )
