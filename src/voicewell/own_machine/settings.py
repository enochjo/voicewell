import sys
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from voicewell.own_machine.private_files import write_privately
from voicewell.shared.settings import as_environment, read_settings
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["EXAMPLE_ADDRESS", "FILE_NAME", "OWN_FOLDER", "PORT", "Settings", "is_an_https_address", "read", "write"]

PORT = 8443
EXAMPLE_ADDRESS = "https://voicewell.example.com"
OWN_FOLDER = Path(__file__).resolve().parents[3] / "own-machine"
FILE_NAME = "settings.txt"

_FILE = """\
# How Voicewell runs on this machine. Only you can read this file.
# Change what you like and run scripts/run-at-home again, or have it ask with scripts/run-at-home --ask.

# The size of each speech model: 300M, 1B, 3B or 7B.
CTC={CTC}
LLM={LLM}
# half, or 8-bit, which takes less memory.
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

# The port Voicewell listens on.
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
    translator: Literal["haiku", "server", "none"]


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


_NO_KEY, _WIFI = "none", "wifi"
_LEFT_OUT: Mapping[str, str] = {
    **as_environment(_LoadedAt("half")),
    **as_environment(_ServersKey(_NO_KEY)),
    **as_environment(_HowReached(_WIFI, PORT)),
}
_IN_THE_FILE = (SpeechModels, _LoadedAt, _WhoTranslates, Haiku, _Server, _ServersKey, _HowReached)
_NAMES = frozenset(field.name.upper() for record in _IN_THE_FILE for field in fields(record))


def is_an_https_address(address: str) -> bool:
    parts = urlsplit(address)
    return parts.scheme == "https" and bool(parts.hostname) and not (parts.path or parts.query or parts.fragment)


def read(file: Path) -> Settings:
    said = _said_in(file)
    reached = read_settings(said, _HowReached)
    own_address = reached.own_address.rstrip("/")
    if own_address != _WIFI and not is_an_https_address(own_address):
        sys.exit(f"OWN_ADDRESS in {file} is neither {_WIFI} nor an address such as {EXAMPLE_ADDRESS}.")
    return Settings(
        read_settings(said, SpeechModels),
        read_settings(said, _LoadedAt).precision,
        _translator(said),
        own_address=None if own_address == _WIFI else own_address,
        port=reached.port,
    )


def _said_in(file: Path) -> Mapping[str, str]:
    lines = [line.strip() for line in file.read_text(encoding="utf-8").splitlines()]
    said = {}
    for line in lines:
        if not line or line.startswith("#"):
            continue
        name, equals, value = line.partition("=")
        if not equals or name.strip() not in _NAMES:
            sys.exit(f"{file} has a line that is no setting of Voicewell's: {name.strip()}")
        said[name.strip()] = value.strip().strip("\"'")
    return {**_LEFT_OUT, **{name: value for name, value in said.items() if value}}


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
    reached = _HowReached(settings.own_address or _WIFI, settings.port)
    said = {
        **as_environment(settings.speech_models),
        **as_environment(_LoadedAt(settings.precision)),
        **_as_said(settings.translator),
        **as_environment(reached),
    }
    write_privately(file, _FILE.format(**{**dict.fromkeys(_NAMES, ""), **_LEFT_OUT, **said}).encode())


def _as_said(translator: TranslatorChoice) -> Mapping[str, str]:
    match translator:
        case Haiku():
            return {**as_environment(_WhoTranslates("haiku")), **as_environment(translator)}
        case OpenAiCompatible(address, model, api_key):
            return {
                **as_environment(_WhoTranslates("server")),
                **as_environment(_Server(address, model)),
                **as_environment(_ServersKey(api_key or _NO_KEY)),
            }
        case NoTranslator():
            return as_environment(_WhoTranslates("none"))
