import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from voicewell.own_machine.private_files import write_privately
from voicewell.shared.machines import GpuMaker
from voicewell.shared.settings import as_environment, mistakes_in, read_settings
from voicewell.shared.speech_models import CTC, PRECISIONS, ModelSize, Precision, SpeechModels

__all__ = [
    "FILE_NAME",
    "OWN_FOLDER",
    "Answers",
    "LastAnswers",
    "ServerChosen",
    "Settings",
    "TranslatorChosen",
    "TranslatorName",
    "is_web_address",
    "last_answers",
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

# For local: a model you run yourself, at any address that speaks OpenAI's API.
SERVER_ADDRESS={SERVER_ADDRESS}
SERVER_MODEL={SERVER_MODEL}
"""


@dataclass(frozen=True)
class Answers:
    ctc: ModelSize
    llm: ModelSize
    precision: Precision
    translator: TranslatorName
    server_address: str
    server_model: str | None


@dataclass(frozen=True)
class LastAnswers:
    answers: Answers
    mistakes: Sequence[str]


@dataclass(frozen=True)
class ServerChosen:
    address: str
    model: str


type TranslatorChosen = Literal["haiku", "none"] | ServerChosen


@dataclass(frozen=True)
class Settings:
    speech_models: SpeechModels
    precision: Precision
    translator: TranslatorChosen


@dataclass(frozen=True)
class _Said:
    settings: Mapping[str, str]
    strays: Sequence[str]


_ON_NVIDIA = Answers(
    ctc=SpeechModels.ctc,
    llm=SpeechModels.llm,
    precision="half",
    translator="none",
    server_address="http://localhost:11434/v1",
    server_model=None,
)
_AT_FIRST: Mapping[GpuMaker, Answers] = {
    "NVIDIA": _ON_NVIDIA,
    "Apple": replace(_ON_NVIDIA, ctc="300M", llm="300M", precision="8-bit"),
}


def is_web_address(said: str) -> bool:
    try:
        parts = urlsplit(said)
        reaches = parts.scheme in {"http", "https"} and bool(parts.hostname) and parts.port != 0
    except ValueError:
        return False
    return reaches and not any(map(str.isspace, said))


def read(file: Path) -> Settings:
    answers = read_settings(_said_in(file).settings, Answers)
    return Settings(SpeechModels(answers.ctc, answers.llm), answers.precision, _translator_chosen(answers))


def _translator_chosen(answers: Answers) -> TranslatorChosen:
    if answers.translator != "local":
        return answers.translator
    if answers.server_model is None:
        sys.exit(
            "The setup isn't finished: no model is named to translate. Run scripts/run-at-home to go on from here."
        )
    return ServerChosen(answers.server_address, answers.server_model)


def last_answers(file: Path, made_by: GpuMaker) -> LastAnswers:
    at_first = _AT_FIRST[made_by]
    if not file.exists():
        return LastAnswers(at_first, mistakes=())
    found, usual = _said_in(file), as_environment(at_first)
    unread = mistakes_in({**usual, **found.settings}, Answers)
    right = {name: value for name, value in found.settings.items() if name not in unread}
    answers = read_settings({**usual, **right}, Answers)
    mistakes = [
        *(f"it has a line that is no setting of Voicewell's: {stray}" for stray in found.strays),
        *unread.values(),
    ]
    if answers.precision not in PRECISIONS[made_by]:
        mistakes.append(f"PRECISION isn't one of {', '.join(PRECISIONS[made_by])}")
        answers = replace(answers, precision=at_first.precision)
    if not is_web_address(answers.server_address):
        mistakes.append(f"SERVER_ADDRESS isn't an address such as {at_first.server_address}")
        answers = replace(answers, server_address=at_first.server_address)
    return LastAnswers(answers, mistakes)


def _said_in(file: Path) -> _Said:
    names = {field.name.upper() for field in fields(Answers)}
    lines = [line.strip() for line in file.read_text(encoding="utf-8").splitlines()]
    said, strays = {}, []
    for line in lines:
        if not line or line.startswith("#"):
            continue
        name, equals, value = line.partition("=")
        if equals and name.strip() in names:
            said[name.strip()] = value.strip().strip("\"'")
        else:
            strays.append(name.strip())
    return _Said({name: value for name, value in said.items() if value}, strays)


def write(answers: Answers, file: Path) -> None:
    offered = {maker.upper(): _either(precisions) for maker, precisions in PRECISIONS.items()}
    write_privately(file, _FILE.format(**as_environment(answers), **offered, SIZES=_either(CTC)).encode())


def _either(words: Iterable[str]) -> str:
    *others, last = words
    return f"{', '.join(others)} or {last}"
