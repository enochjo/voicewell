from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from voicewell.own_machine.private_files import write_privately
from voicewell.shared.settings import as_environment, mistakes_in, read_settings
from voicewell.shared.speech_models import CTC, PRECISIONS, ModelSize, Precision, SpeechModels

__all__ = [
    "FILE_NAME",
    "OWN_FOLDER",
    "USUAL",
    "Settings",
    "TranslatorName",
    "is_web_address",
    "read",
    "write",
]

type TranslatorName = Literal["haiku", "local", "none"]

OWN_FOLDER = Path(__file__).resolve().parents[3] / "own-machine"
FILE_NAME = "settings.txt"

_FILE = """\
# How Voicewell runs on this machine. Each start offers these answers again.

# The size of each speech model: {SIZES}.
CTC={CTC}
LLM={LLM}
# On NVIDIA {NVIDIA}. On Apple {APPLE}.
PRECISION={PRECISION}

# Who translates and cleans up: haiku, local or none.
TRANSLATOR={TRANSLATOR}

# For local: an LLM you run yourself, at any address that speaks OpenAI's API.
SERVER_ADDRESS={SERVER_ADDRESS}
SERVER_MODEL={SERVER_MODEL}
"""


@dataclass(frozen=True)
class Settings:
    ctc: ModelSize
    llm: ModelSize
    precision: Precision
    translator: TranslatorName
    server_address: str
    server_model: str | None

    @property
    def speech_models(self) -> SpeechModels:
        return SpeechModels(self.ctc, self.llm)


@dataclass(frozen=True)
class _AsKept:
    settings: Settings
    mistakes: Sequence[str]


@dataclass(frozen=True)
class _Said:
    settings: Mapping[str, str]
    strays: Sequence[str]


USUAL = Settings(
    ctc=SpeechModels.ctc,
    llm=SpeechModels.llm,
    precision="half",
    translator="none",
    server_address="http://localhost:11434/v1",
    server_model=None,
)
_USUAL_LINES = as_environment(USUAL)


def is_web_address(said: str) -> bool:
    try:
        parts = urlsplit(said)
        reaches = parts.scheme in {"http", "https"} and bool(parts.hostname) and parts.port != 0
    except ValueError:
        return False
    return reaches and not any(map(str.isspace, said))


def read(file: Path) -> _AsKept:
    found = _said_in(file)
    unread = mistakes_in({**_USUAL_LINES, **found.settings}, Settings)
    right = {name: value for name, value in found.settings.items() if name not in unread}
    settings = read_settings({**_USUAL_LINES, **right}, Settings)
    mistakes = [
        *(f"it has a line that is no setting of Voicewell's: {stray}" for stray in found.strays),
        *unread.values(),
    ]
    if not is_web_address(settings.server_address):
        mistakes.append(f"SERVER_ADDRESS isn't an address such as {USUAL.server_address}")
        settings = replace(settings, server_address=USUAL.server_address)
    if settings.translator == "local" and settings.server_model is None:
        mistakes.append("TRANSLATOR is local, but SERVER_MODEL is missing")
        settings = replace(settings, translator=USUAL.translator)
    return _AsKept(settings, mistakes)


def _said_in(file: Path) -> _Said:
    lines = [line.strip() for line in file.read_text(encoding="utf-8").splitlines()]
    said, strays = {}, []
    for line in lines:
        if not line or line.startswith("#"):
            continue
        name, equals, value = line.partition("=")
        if equals and name.strip() in _USUAL_LINES:
            said[name.strip()] = value.strip().strip("\"'")
        else:
            strays.append(name.strip())
    return _Said({name: value for name, value in said.items() if value}, strays)


def write(settings: Settings, file: Path) -> None:
    offered = {maker.upper(): _either(precisions) for maker, precisions in PRECISIONS.items()}
    write_privately(file, _FILE.format(**as_environment(settings), **offered, SIZES=_either(CTC)).encode())


def _either(words: Iterable[str]) -> str:
    *others, last = words
    return f"{', '.join(others)} or {last}"
