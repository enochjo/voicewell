import configparser
import json
import re
import tomllib
from collections.abc import Iterable, Iterator, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import PurePath

import grimp

from lint.files import TOP
from lint.let_off import LET_OFF, let_off_for

_RUFF, _MYPY, _CONTRACTS = "lint/ruff.toml", "lint/mypy.ini", "lint/import-linter.toml"
_PROJECT, _BIOME = "pyproject.toml", "lint/biome-settings.json"
_PATTERNS = PurePath("lint/patterns")
_IGNORES = re.compile(r"^ignores:\s*\[([^\]]*)\]|^ignores:\s*$", re.MULTILINE)
_ID = re.compile(r"^id: (\S+)$", re.MULTILINE)
_LOOSENS: Mapping[str, re.Pattern[str]] = {
    _RUFF: re.compile(
        r"^(?!target-version|line-length|lint\.(?:preview|select|isort|flake8-tidy|flake8-bandit|ignore|per-file-ignores))"
    ),
    _MYPY: re.compile(r"^mypy-|= False$|^mypy\.(?:disable|exclude|follow|ignore|allow|silence|untyped)"),
    _CONTRACTS: re.compile(
        r"(?:allowed_importers|ignore_imports|allow_indirect_imports|unmatched\w+)\b|exhaustive = False|layers = .*:"
    ),
    _PROJECT: re.compile(r"^tool\.(?!uv\.|ruff\.extend = )"),
    _BIOME: re.compile(
        r" = \d+$|(?:level|\.\w+) = (?:info|warn)$|enabled = False|ignore(?!Types|File)|gnoreTypes = True"
    ),
}
_SETS_A_TOOL = frozenset({".cfg", ".conf", ".ini", ".json", ".jsonc", ".toml", ".yaml", ".yml"})
_FOLDERS_OF_SETTINGS = (".claude/", ".github/", "lint/patterns/", "lint/patterns_tested/")
_SETTINGS_WE_HAVE = frozenset(
    {
        *(".dockerignore", ".gitignore", ".python-version", "biome.json", "fly.toml", "package.json", "pyproject.toml"),
        *(
            _BIOME,
            _CONTRACTS,
            _MYPY,
            _RUFF,
            str(LET_OFF),
            "lint/knip.json",
            "lint/sgconfig.yml",
            "lint/page/tested.toml",
        ),
        *(
            "lint/lasting.toml",
            "lint/who_reaches_what.toml",
            "phone_page/page/package.json",
            "phone_page/page/tsconfig.json",
        ),
        *("scripts/running_tests/only_by_name.json", "tsconfig.base.json", "tsconfig.json"),
    }
)
_NO_MORE_THAN: Mapping[str, Mapping[str, int]] = {
    "lint/rules.py": {"MOST_LINES": 400, "_MOST_LINES_OF_A_TEST": 600, "_MOST_WORDS_OF_A_RECORD": 250},
    "lint/sizes.py": {"_MOST_BRANCHES": 8, "_MOST_RETURNS": 5, "_MOST_METHODS": 14},
    _RUFF: {
        "max-locals": 15,
        "max-nested-blocks": 4,
        "max-positional-args": 3,
        "max-statements": 25,
        "max-bool-expr": 3,
    },
    _BIOME: {"maxAllowedComplexity": 10, "maxLines": 400, "max": 3},
}
_EACH_CONTRACT = "tool.importlinter.contracts"
_CONTRACTS_KEPT: Mapping[str, str] = {
    "No circle of folders or of files": "acyclic_siblings",
    "Programs import one way": "layers",
    "Only the faked Voicewell uses the Front desk": "protected",
    "A session knows nothing of GPUs being rented": "forbidden",
    "The Front desk imports one way": "layers",
    "What decides on a session waits for nothing": "layers",
    "A session imports one way": "layers",
    "Hearing a session imports one way": "layers",
    "What is shared imports one way": "layers",
    "The Benchmark imports one way": "layers",
    "Only what starts a program, or the fake beyond an adapter, builds one": "protected",
    "Only a session played by code tells its end to a made-up Front desk": "protected",
}
_HOLDS: Mapping[str, tuple[str, ...]] = {
    _RUFF: ("lint.preview = True", "lint.select = ALL", "lint.flake8-bandit.check-typed-exception = True"),
    _MYPY: (
        *("mypy.strict = True", "mypy.disallow_any_explicit = True", "mypy.disallow_any_unimported = True"),
        *("mypy.disallow_any_decorated = True", "mypy.warn_unreachable = True"),
    ),
    _CONTRACTS: tuple(f"{_EACH_CONTRACT}.{name}.type = {kind}" for name, kind in _CONTRACTS_KEPT.items()),
}


@dataclass(frozen=True)
class _Loose:
    file: str
    setting: str


def settings_nobody_lists(paths: Iterable[PurePath]) -> Iterator[str]:
    for path in paths:
        is_one = path.name.startswith(".") or path.name.endswith("rc") or path.suffix in _SETS_A_TOOL
        if is_one and str(path) not in _SETTINGS_WE_HAVE and not str(path).startswith(_FOLDERS_OF_SETTINGS):
            yield (
                f"{path}:1: silencers: A tool may read this by itself, and no rule reads what it lets off. Mend what the tool "
                "says instead, and take this out"
            )


def limits_raised(texts: Mapping[str, str]) -> Iterator[str]:
    for file, limits in _NO_MORE_THAN.items():
        for name, most in limits.items():
            found = [int(number) for number in re.findall(rf'"?\b{re.escape(name)}"?\s*[=:]\s*(\d+)', texts[file])]
            if not found or max(found) > most:
                yield (
                    f"{file}:1: silencers: {name} may be {most} at most, as a limit only ever goes down. Put it back, and split "
                    "what is over it"
                )


def settings_loosened() -> Iterator[str]:
    accepted = {_Loose(file, setting) for file in (*_LOOSENS, *_files_of_patterns()) for setting in let_off_for(file)}
    texts = {file: (TOP / file).read_text() for file in _LOOSENS}
    loose = {_Loose(file, one) for file, text in texts.items() for one in what_loosens(file, text=text)}
    loose |= set(_ignored_by_patterns())
    for file, setting in sorted((one.file, one.setting) for one in loose - accepted):
        yield (
            f"{file}:1: silencers: `{setting}` lets something off. Mend what the tool says instead, or, with a strong reason, "
            f"write both in {LET_OFF}"
        )
    for file, setting in sorted((one.file, one.setting) for one in accepted - loose):
        yield f"{LET_OFF}:1: silencers: {file} no longer says `{setting}`. Take it out"
    for file, wanted in _HOLDS.items():
        for setting in sorted(set(wanted).difference(_leaves(_read(file, text=texts[file]), ""))):
            yield f"{file}:1: silencers: `{setting}` is gone, which lets everything off that it held. Put it back"
    yield from _needed_by_nothing(loose & accepted)


def what_loosens(file: str, *, text: str) -> list[str]:
    return [one for one in _leaves(_read(file, text=text), "") if _LOOSENS[file].search(one)]


def _read(file: str, *, text: str) -> object:
    if file.endswith(".ini"):
        parser = configparser.ConfigParser()
        parser.read_string(text)
        return {name: dict(parser[name]) for name in parser.sections()}
    return json.loads(text) if file.endswith(".json") else tomllib.loads(text)


def _leaves(held: object, within: str) -> Iterator[str]:
    if isinstance(held, dict):
        for name, one in held.items():
            yield from _leaves(one, f"{within}.{name}".removeprefix("."))
    elif isinstance(held, list):
        for one in held:
            place = f"{within}.{one['name']}" if isinstance(one, dict) and "name" in one else within
            yield from _leaves(one, place)
    else:
        yield f"{within} = {held}"


def _files_of_patterns() -> list[str]:
    return [str(_PATTERNS / path.name) for path in sorted((TOP / _PATTERNS).glob("*.yml"))]


def _ignored_by_patterns() -> Iterator[_Loose]:
    for path in _files_of_patterns():
        for rule in (TOP / path).read_text().split("\n---\n"):
            named = _ID.search(rule)
            for ignores in _IGNORES.finditer(rule):
                said = re.findall(r"\"([^\"]+)\"", ignores[0]) or ["a list of its own"]
                yield from (_Loose(path, f"{named[1] if named else ''} ignores {one}") for one in said)


def _needed_by_nothing(loose: AbstractSet[_Loose]) -> Iterator[str]:
    modules = grimp.build_graph("voicewell", cache_dir=None)
    for one in sorted(loose, key=lambda each: (each.file, each.setting)):
        where, _, value = one.setting.rpartition(" = ")
        if where == "tool.voicewell.seams.interfaces" and not modules.find_matching_modules(value):
            yield f"{one.file}:1: silencers: Nothing needs `{one.setting}` any more. Take it out, here and in {LET_OFF}"
