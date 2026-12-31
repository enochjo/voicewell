import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from voicewell.own_machine.private_files import write_privately
from voicewell.shared.settings import as_environment, mistakes_in, read_settings
from voicewell.shared.speech_models import CTC, Precision, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = [
    "FILE_NAME",
    "OWN_FOLDER",
    "USUAL_SERVER",
    "Settings",
    "TranslatorName",
    "as_far_as_it_reads",
    "is_web_address",
    "name_of",
    "read",
    "write",
]

type TranslatorName = Literal["haiku", "local", "none"]

USUAL_SERVER = "http://localhost:11434/v1"
OWN_FOLDER = Path(__file__).resolve().parents[3] / "own-machine"
FILE_NAME = "settings.txt"

_FILE = """\
# How Voicewell runs on this machine. Only you can read this file.
# Change what you like and run scripts/run-at-home again, or have it ask with scripts/run-at-home --ask.

# The size of each speech model: {SIZES}.
CTC={CTC}
LLM={LLM}
# half or 8-bit, and on a Mac also 4-bit, which leaves the encoders at 8-bit.
PRECISION={PRECISION}

# Who translates and cleans up: haiku, local or none. What the others need can stay here too.
TRANSLATOR={TRANSLATOR}

# For haiku: your own Anthropic key.
ANTHROPIC_API_KEY={ANTHROPIC_API_KEY}

# For local: an LLM you run yourself, at any address that speaks OpenAI's API. The key is none if it needs none.
SERVER_ADDRESS={SERVER_ADDRESS}
SERVER_MODEL={SERVER_MODEL}
SERVER_KEY={SERVER_KEY}
"""


@dataclass(frozen=True)
class Settings:
    speech_models: SpeechModels
    precision: Precision
    translator: TranslatorChoice
    unused: Sequence[Haiku | OpenAiCompatible]


@dataclass(frozen=True)
class _LoadedAt:
    precision: Precision


@dataclass(frozen=True)
class _WhoTranslates:
    translator: TranslatorName


@dataclass(frozen=True)
class _ServersAddress:
    server_address: str


@dataclass(frozen=True)
class _ServersModel:
    server_model: str


@dataclass(frozen=True)
class _ServersKey:
    server_key: str


@dataclass(frozen=True)
class _AsKept:
    settings: Settings
    mistakes: Sequence[str]


@dataclass(frozen=True)
class _Said:
    settings: Mapping[str, str]
    strays: Sequence[str]


def is_web_address(said: str) -> bool:
    try:
        parts = urlsplit(said)
        reaches = parts.scheme in {"http", "https"} and bool(parts.hostname) and parts.port != 0
    except ValueError:
        return False
    return reaches and not any(map(str.isspace, said))


_NO_KEY = "none"
_LEFT_OUT: Mapping[str, str] = {
    **as_environment(_LoadedAt("half")),
    **as_environment(_ServersKey(_NO_KEY)),
}
_NO_TRANSLATOR: Mapping[str, str] = as_environment(_WhoTranslates("none"))
_USUAL: Mapping[str, str] = {
    **_LEFT_OUT,
    **as_environment(SpeechModels()),
    **_NO_TRANSLATOR,
    **as_environment(_ServersAddress(USUAL_SERVER)),
}
_ALWAYS = (SpeechModels, _LoadedAt, _WhoTranslates)
_FOR_TRANSLATOR: Mapping[str, Sequence[type[Haiku | _ServersAddress | _ServersModel | _ServersKey]]] = {
    "haiku": (Haiku,),
    "local": (_ServersAddress, _ServersModel, _ServersKey),
}
_NAMES = frozenset(
    field.name.upper()
    for record in (*_ALWAYS, *(record for records in _FOR_TRANSLATOR.values() for record in records))
    for field in fields(record)
)


def read(file: Path) -> Settings:
    kept = as_far_as_it_reads(file)
    if kept.mistakes:
        sys.exit(
            f"{file} can't be used: {'; '.join(kept.mistakes)}. Correct it there, or be asked again with "
            "scripts/run-at-home --ask."
        )
    return kept.settings


def as_far_as_it_reads(file: Path) -> _AsKept:
    found = _said_in(file)
    said, mistakes = found.settings, _mistakes(found.settings)
    for name in mistakes:
        said = {**said, **({name: _USUAL[name]} if _USUAL.get(name) else _NO_TRANSLATOR)}
    settings = Settings(
        read_settings(said, SpeechModels),
        read_settings(said, _LoadedAt).precision,
        _translator(said),
        unused=_unused(said),
    )
    strays = [f"it has a line that is no setting of Voicewell's: {stray}" for stray in found.strays]
    return _AsKept(settings, [*strays, *mistakes.values()])


def _said_in(file: Path) -> _Said:
    lines = [line.strip() for line in file.read_text(encoding="utf-8").splitlines()]
    said, strays = {}, []
    for line in lines:
        if not line or line.startswith("#"):
            continue
        name, equals, value = line.partition("=")
        if equals and name.strip() in _NAMES:
            said[name.strip()] = value.strip().strip("\"'")
        else:
            strays.append(name.strip())
    return _Said({**_LEFT_OUT, **{name: value for name, value in said.items() if value}}, strays)


def _mistakes(said: Mapping[str, str]) -> Mapping[str, str]:
    records = (*_ALWAYS, *_FOR_TRANSLATOR.get(said.get("TRANSLATOR", ""), ()))
    unread = {name: told for record in records for name, told in mistakes_in(said, record).items()}
    return {**unread, **(_unworkable_address(said) if _ServersAddress in records else {})}


def _unworkable_address(said: Mapping[str, str]) -> Mapping[str, str]:
    if mistakes_in(said, _ServersAddress):
        return {}
    server = read_settings(said, _ServersAddress)
    if is_web_address(server.server_address):
        return {}
    return {name: f"{name} isn't an address such as {USUAL_SERVER}" for name in as_environment(server)}


def _translator(said: Mapping[str, str]) -> TranslatorChoice:
    match read_settings(said, _WhoTranslates).translator:
        case "haiku":
            return read_settings(said, Haiku)
        case "local":
            address = read_settings(said, _ServersAddress).server_address
            model = read_settings(said, _ServersModel).server_model
            key = read_settings(said, _ServersKey).server_key
            return OpenAiCompatible(address, model, None if key == _NO_KEY else key)
        case "none":
            return NoTranslator()


def _unused(said: Mapping[str, str]) -> Sequence[Haiku | OpenAiCompatible]:
    others = [{**said, "TRANSLATOR": name} for name in _FOR_TRANSLATOR if name != said["TRANSLATOR"]]
    kept = [_translator(other) for other in others if not _mistakes(other)]
    return tuple(each for each in kept if not isinstance(each, NoTranslator))


def write(settings: Settings, file: Path) -> None:
    said = {
        **as_environment(settings.speech_models),
        **as_environment(_LoadedAt(settings.precision)),
        **{name: value for each in settings.unused for name, value in _as_said(each).items()},
        **_as_said(settings.translator),
    }
    *smaller, biggest = CTC
    filled_in = _FILE.format(
        **{**dict.fromkeys(_NAMES, ""), **_LEFT_OUT, **said},
        SIZES=f"{', '.join(smaller)} or {biggest}",
    )
    write_privately(file, filled_in.encode())


def name_of(translator: TranslatorChoice) -> TranslatorName:
    match translator:
        case Haiku():
            return "haiku"
        case OpenAiCompatible():
            return "local"
        case NoTranslator():
            return "none"


def _as_said(translator: TranslatorChoice) -> Mapping[str, str]:
    named = as_environment(_WhoTranslates(name_of(translator)))
    match translator:
        case Haiku():
            return {**named, **as_environment(translator)}
        case OpenAiCompatible(address, model, api_key):
            return {
                **named,
                **as_environment(_ServersAddress(address)),
                **as_environment(_ServersModel(model)),
                **as_environment(_ServersKey(api_key or _NO_KEY)),
            }
        case NoTranslator():
            return named
