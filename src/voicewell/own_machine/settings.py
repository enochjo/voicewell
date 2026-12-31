import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Literal
from urllib.parse import SplitResult, urlsplit

from voicewell.own_machine.private_files import write_privately
from voicewell.shared.settings import as_environment, mistakes_in, read_settings
from voicewell.shared.speech_models import CTC, Precision, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = [
    "EXAMPLE_ADDRESS",
    "FILE_NAME",
    "OWN_FOLDER",
    "PORT",
    "USUAL_SERVER",
    "WHERE_4_BIT",
    "WIFI",
    "Settings",
    "TranslatorName",
    "as_far_as_it_reads",
    "name_of",
    "own_address",
    "read",
    "server_address",
    "write",
]

type TranslatorName = Literal["haiku", "server", "none"]

WIFI = "wifi"
PORT = 8443
WHERE_4_BIT = "only for the part of the LLM that writes"
EXAMPLE_ADDRESS = "https://voicewell.example.com"
USUAL_SERVER = "http://localhost:11434/v1"
OWN_FOLDER = Path(__file__).resolve().parents[3] / "own-machine"
FILE_NAME = "settings.txt"

_FILE = """\
# How Voicewell runs on this machine. Only you can read this file.
# Change what you like and run scripts/run-at-home again, or have it ask with scripts/run-at-home --ask.

# The size of each speech model: {SIZES}.
CTC={CTC}
LLM={LLM}
# half, 8-bit or 4-bit ({WHERE_4_BIT}). Fewer bits take less memory. Not every machine offers all three.
PRECISION={PRECISION}

# Who translates: haiku, server or none.
TRANSLATOR={TRANSLATOR}

# For haiku: your own Anthropic key.
ANTHROPIC_API_KEY={ANTHROPIC_API_KEY}

# For server: any that speaks OpenAI's API. The key is none if it needs none.
SERVER_ADDRESS={SERVER_ADDRESS}
SERVER_MODEL={SERVER_MODEL}
SERVER_KEY={SERVER_KEY}

# How phones connect: wifi, or this machine's own HTTPS address, such as Tailscale's.
OWN_ADDRESS={OWN_ADDRESS}

# The port Voicewell listens on, from {LOWEST_PORT} to {HIGHEST_PORT}.
PORT={PORT}
"""


@dataclass(frozen=True)
class Settings:
    speech_models: SpeechModels
    precision: Precision
    translator: TranslatorChoice
    own_address: str | None
    port: int


@dataclass(frozen=True)
class _LoadedAt:
    precision: Precision


@dataclass(frozen=True)
class _WhoTranslates:
    translator: TranslatorName


@dataclass(frozen=True)
class _Server:
    server_address: str
    server_model: str


@dataclass(frozen=True)
class _ServersKey:
    server_key: str


@dataclass(frozen=True)
class _HowReached:
    own_address: str
    port: int


@dataclass(frozen=True)
class _AsKept:
    settings: Settings
    mistakes: Sequence[str]


@dataclass(frozen=True)
class _Said:
    settings: Mapping[str, str]
    strays: Sequence[str]


@dataclass(frozen=True)
class _MustWork:
    reads: Callable[[str], object]
    told: str


def own_address(said: str) -> str | None:
    address = said.rstrip("/")
    if address.lower() == WIFI:
        return None
    parts = _web_address(address)
    if parts.scheme != "https" or any((parts.path, parts.query, parts.fragment)):
        raise ValueError(address)
    return address


def server_address(said: str) -> str:
    if _web_address(said).scheme not in {"http", "https"}:
        raise ValueError(said)
    return said


def _web_address(said: str) -> SplitResult:
    parts = urlsplit(said)
    if not parts.hostname or parts.port == 0 or any(map(str.isspace, said)):
        raise ValueError(said)
    return parts


def _port(said: str) -> int:
    port = int(said)
    if not _LOWEST_PORT <= port <= _HIGHEST_PORT:
        raise ValueError(said)
    return port


_LOWEST_PORT, _HIGHEST_PORT = 1024, 65535
_NO_KEY = "none"
_LEFT_OUT: Mapping[str, str] = {
    **as_environment(_LoadedAt("half")),
    **as_environment(_ServersKey(_NO_KEY)),
    **as_environment(_HowReached(WIFI, PORT)),
}
_NO_TRANSLATOR: Mapping[str, str] = as_environment(_WhoTranslates("none"))
_USUAL: Mapping[str, str] = {
    **_LEFT_OUT,
    **as_environment(SpeechModels()),
    **_NO_TRANSLATOR,
    **as_environment(_Server(USUAL_SERVER, server_model="")),
}
_MUST_WORK: Mapping[str, _MustWork] = {
    "server_address": _MustWork(server_address, f"isn't an address such as {USUAL_SERVER}"),
    "own_address": _MustWork(own_address, f"is neither {WIFI} nor an address such as {EXAMPLE_ADDRESS}"),
    "port": _MustWork(_port, f"isn't a whole number from {_LOWEST_PORT} to {_HIGHEST_PORT}"),
}
_ALWAYS = (SpeechModels, _LoadedAt, _WhoTranslates, _HowReached)
_FOR_TRANSLATOR: Mapping[str, Sequence[type[Haiku | _Server | _ServersKey]]] = {
    "haiku": (Haiku,),
    "server": (_Server, _ServersKey),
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
    reached = read_settings(said, _HowReached)
    settings = Settings(
        read_settings(said, SpeechModels),
        read_settings(said, _LoadedAt).precision,
        _translator(said),
        own_address=own_address(reached.own_address),
        port=reached.port,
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
    used = [field.name for record in records for field in fields(record)]
    unread = {name: told for record in records for name, told in mistakes_in(said, record).items()}
    unworkable = {
        name.upper(): f"{name.upper()} {must.told}"
        for name, must in _MUST_WORK.items()
        if name in used and name.upper() in said and not _works(must, said[name.upper()])
    }
    return {**unread, **unworkable}


def _works(must: _MustWork, said: str) -> bool:
    try:
        must.reads(said)
    except ValueError:
        return False
    return True


def _translator(said: Mapping[str, str]) -> TranslatorChoice:
    match read_settings(said, _WhoTranslates).translator:
        case "haiku":
            return read_settings(said, Haiku)
        case "server":
            server = read_settings(said, _Server)
            key = read_settings(said, _ServersKey).server_key
            return OpenAiCompatible(server.server_address, server.server_model, None if key == _NO_KEY else key)
        case "none":
            return NoTranslator()


def write(settings: Settings, file: Path) -> None:
    reached = _HowReached(settings.own_address or WIFI, settings.port)
    said = {
        **as_environment(settings.speech_models),
        **as_environment(_LoadedAt(settings.precision)),
        **_as_said(settings.translator),
        **as_environment(reached),
    }
    *smaller, biggest = CTC
    filled_in = _FILE.format(
        **{**dict.fromkeys(_NAMES, ""), **_LEFT_OUT, **said},
        SIZES=f"{', '.join(smaller)} or {biggest}",
        WHERE_4_BIT=WHERE_4_BIT,
        LOWEST_PORT=_LOWEST_PORT,
        HIGHEST_PORT=_HIGHEST_PORT,
    )
    write_privately(file, filled_in.encode())


def name_of(translator: TranslatorChoice) -> TranslatorName:
    match translator:
        case Haiku():
            return "haiku"
        case OpenAiCompatible():
            return "server"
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
                **as_environment(_Server(address, model)),
                **as_environment(_ServersKey(api_key or _NO_KEY)),
            }
        case NoTranslator():
            return named
