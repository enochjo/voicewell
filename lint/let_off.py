import tomllib
from collections.abc import Mapping
from pathlib import PurePath

from lint.files import TOP

LET_OFF = PurePath("lint/let_off.toml")
_ACCEPTED: Mapping[str, Mapping[str, str]] = tomllib.loads((TOP / LET_OFF).read_text())


def let_off_for(file: str) -> Mapping[str, str]:
    return _ACCEPTED.get(file, {})
