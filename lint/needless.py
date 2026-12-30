import json
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from lint.files import TOP, is_generated, listed
from lint.left_off import BEGINS, LEFT_OFF, LET_BE, WHY
from lint.let_off import ACCEPTED, LET_OFF
from lint.who_reaches_what import REASONS, TABLE

_FEWEST_WORDS = 5
_RUFF, _BIOME, _KNIP = "lint/ruff.toml", "lint/biome-settings.json", "lint/knip.json"
_REASONS = "lint/left_off.py"
_LETS_BE = re.compile(r"^ignore = \[.*?^\]$|^\[lint\.per-file-ignores\]\n(?:\".*\n)*", re.MULTILINE | re.DOTALL)
_SAID_BY_RUFF = re.compile(r"^(\S+?):\d+:\d+: ([\w-]+)", re.MULTILINE)
_SAID_BY_BIOME = re.compile(r"title=lint/\w+/(\w+),file=([^,]+),")
_NEEDS = "Nothing breaks this rule, so it needs no exception. Take it out"


@dataclass(frozen=True)
class _Bent:
    places: Sequence[str]
    levels: Mapping[str, object]
    linter: object

    def lets_be(self) -> Sequence[str]:
        return [place for place in self.places if place.startswith("!")]


type _Hits = frozenset[tuple[str, str]]


def main() -> int:
    ruff = tomllib.loads((TOP / _RUFF).read_text())["lint"]
    breaches = [
        *_unexplained(),
        *_needless_in_ruff(ruff),
        *_needless_in_biome((TOP / _BIOME).read_text()),
        *_needless_in_knip((TOP / _KNIP).read_text()),
        *_files_let_be(ruff, (TOP / _BIOME).read_text()),
    ]
    print(*breaches, sep="\n")
    return 1 if breaches else 0


def _unexplained() -> Iterator[str]:
    settings = (TOP / _RUFF).read_text() + (TOP / _BIOME).read_text()
    given = [(_REASONS, why, why) for why in (*WHY, *BEGINS.values(), *LET_BE.values())]
    given += [(str(LET_OFF), named, why) for reasons in ACCEPTED.values() for named, why in reasons.items()]
    given += [(TABLE, named, why) for named, why in REASONS.items()]
    for file, named, why in given:
        if len(set(re.findall(r"[^\W\d_]{2,}", why.lower()))) < _FEWEST_WORDS:
            yield f"{_at(file, of=named)}: exceptions.reason: This doesn't say why. Say what is lost by keeping the rule"
    for names in WHY.values():
        for name in names:
            if f'"{name}"' not in settings:
                yield f"{_at(_REASONS, of=name)}: exceptions.unneeded: {name} isn't off anywhere. Take it out"


def _files_let_be(ruff: Mapping[str, object], biome: str) -> Iterator[str]:
    in_one = ruff["per-file-ignores"]
    assert isinstance(in_one, dict)
    places = [each[4:] for bent in json.loads(biome)["overrides"] for each in bent["includes"] if each.startswith("!")]
    named = {**dict.fromkeys(in_one, _RUFF), **dict.fromkeys(places, _BIOME)}
    for path, settings in named.items():
        if not (TOP / path).is_file():
            yield f"{_at(settings, of=path)}: exceptions.one: {path} is no one file. Name each file that is let be"
        elif path not in LET_BE:
            yield f"{_at(settings, of=path)}: exceptions.reason: Say in LET_BE of {_REASONS} why {path} is let be"
    for path in LET_BE.keys() - named.keys():
        yield f"{_at(_REASONS, of=path)}: exceptions.unneeded: {path} isn't let be anywhere. Take it out"


def _needless_in_ruff(settings: Mapping[str, object]) -> Iterator[str]:
    broken = _broken_in_python()
    ignored = settings["ignore"]
    assert isinstance(ignored, list)
    for name in ignored:
        if name in LEFT_OFF and "-" in name and name not in {rule for _, rule in broken}:
            yield f"{_at(_RUFF, of=name)}: exceptions.unneeded: {name}: {_NEEDS}"
    in_one = settings["per-file-ignores"]
    assert isinstance(in_one, dict)
    for path, names in in_one.items():
        for name in names:
            if (path, name) not in broken:
                yield f"{_at(_RUFF, of=path)}: exceptions.unneeded: {name} in {path}: {_NEEDS}"


def _broken_in_python() -> _Hits:
    held = _LETS_BE.sub("", (TOP / _RUFF).read_text())
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".toml") as settings:
        settings.write(held)
        settings.flush()
        said = _said_by(["ruff", "check", f"--config={settings.name}", "--output-format=concise", "."])
    return frozenset((path, rule) for path, rule in _SAID_BY_RUFF.findall(said))


def _needless_in_biome(settings: str) -> Iterator[str]:
    bent = [
        _Bent(
            each["includes"],
            {
                f"{group}/{name}": level
                for group, rules in each["linter"]["rules"].items()
                for name, level in rules.items()
            },
            each["linter"],
        )
        for each in json.loads(settings)["overrides"]
        if "linter" in each
    ]
    broken = _broken_with(bent) | _broken_where_let_be(bent)
    for places, named in _left_off(bent):
        name = named.partition("/")[2]
        if not any(rule == name and _is_among(path, places) for path, rule in broken):
            yield f"{_at(_BIOME, of=name)}: exceptions.unneeded: {name} in {', '.join(places)}: {_NEEDS}"


def _left_off(bent: Sequence[_Bent]) -> Iterator[tuple[Sequence[str], str]]:
    for each in bent:
        for named, level in each.levels.items():
            if level == "off":
                yield each.places, named
            yield from (([place[1:]], named) for place in each.lets_be())


def _broken_with(bent: Sequence[_Bent]) -> _Hits:
    off = {f"--only={named}" for each in bent for named, level in each.levels.items() if level == "off"}
    return _said_by_biome(sorted(off))


def _broken_where_let_be(bent: Sequence[_Bent]) -> _Hits:
    held = [
        {"includes": [place for place in each.places if place not in each.lets_be()], "linter": each.linter}
        for each in bent
        if each.lets_be()
    ]
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "biome.json").write_text(json.dumps({"overrides": held}))
        return _said_by_biome([f"--config-path={folder}"])


def _needless_in_knip(settings: str) -> Iterator[str]:
    begins = [each for workspace in json.loads(settings)["workspaces"].values() for each in workspace["entry"]]
    for one in begins:
        if one not in BEGINS:
            yield f"{_at(_KNIP, of=one)}: exceptions.reason: Say in BEGINS of {_REASONS} what loads {one}, or let knip follow it"
        elif one.endswith("!") and _finds_no_more(settings.replace(f'"{one}"', '"none"')):
            yield f"{_at(_KNIP, of=one)}: exceptions.unneeded: {one} is followed from elsewhere. Take it out"
    for one in BEGINS.keys() - begins:
        yield f"{_at(_REASONS, of=one)}: exceptions.unneeded: knip isn't told to begin with {one}. Take it out"


def _finds_no_more(settings: str) -> bool:
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json") as held:
        held.write(settings)
        held.flush()
        command = ("node_modules/.bin/knip", f"--config={held.name}", "--production", "--no-config-hints")
        ran = subprocess.run([*command, "--include=files,types,exports"], cwd=TOP, capture_output=True, check=False)
    return ran.returncode == 0


def _said_by_biome(asked: Sequence[str]) -> _Hits:
    command = ("node_modules/.bin/biome", "lint", "--reporter=github", "--max-diagnostics=none")
    said = _said_by([*command, *asked, *_read_by_biome()])
    return frozenset((path.removeprefix(f"{TOP}/"), rule) for rule, path in _SAID_BY_BIOME.findall(said))


def _read_by_biome() -> Iterator[str]:
    ends = {".ts", ".tsx", ".js", ".mjs", ".css", ".html"}
    yield from (str(path) for path in listed() if path.suffix in ends and not is_generated(path))


def _is_among(path: str, places: Sequence[str]) -> bool:
    return any(fnmatch(path, place.removeprefix("**/")) for place in places)


def _said_by(command: Sequence[str]) -> str:
    ran = subprocess.run(command, cwd=TOP, capture_output=True, text=True, check=False)
    assert ran.stdout, ran.stderr
    return ran.stdout


def _at(path: str, *, of: str) -> str:
    lines = (TOP / path).read_text().splitlines()
    return f"{path}:{next((at for at, line in enumerate(lines, 1) if of in line), 1)}"


if __name__ == "__main__":
    sys.exit(main())
