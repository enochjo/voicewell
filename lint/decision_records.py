import re
from collections.abc import Collection, Iterator, Mapping
from pathlib import PurePath

_FOLDER = "docs/adr"
_CITED = re.compile(r"\bADR (\d+)")
_IN_CODE_FONT = re.compile(r"`([\w./-]+)`")
_FILE = re.compile(r"\.(?:css|md|mjs|py|toml|tsx?)$")


def misdirections(documents: Mapping[PurePath, str], listed: Collection[PurePath]) -> Iterator[str]:
    records = dict[int, PurePath]()
    for path in sorted(path for path in documents if path.is_relative_to(_FOLDER)):
        number = int(path.name[:4])
        first = records.setdefault(number, path)
        if first != path:
            yield f"{path}:1: adrs: {first} has the number {number} too. Give this the next number that no record has"
        if not documents[path].startswith(f"# {number}. "):
            yield f"{path}:1: adrs: Its heading doesn't start with its own number, {number}"
    yield from _citing_no_record(documents, records.keys())
    yield from _naming_no_place(documents, listed)


def _citing_no_record(documents: Mapping[PurePath, str], records: Collection[int]) -> Iterator[str]:
    for path, line, number in _found(_CITED, documents):
        if int(number) not in records:
            yield f"{path}:{line}: adrs: There is no ADR {number}"


def _naming_no_place(documents: Mapping[PurePath, str], listed: Collection[PurePath]) -> Iterator[str]:
    there = {str(place) for path in listed for place in (path, *path.parents)}
    tops = {path.parts[0] for path in listed}
    for path, line, named in _found(_IN_CODE_FONT, documents):
        place = PurePath(named)
        is_a_place = bool(place.parts) and (place.parts[0] in tops or _FILE.search(named) is not None)
        if is_a_place and str(place) not in there:
            yield f"{path}:{line}: adrs: There is no {named}. Name what is there now"


def _found(sought: re.Pattern[str], documents: Mapping[PurePath, str]) -> Iterator[tuple[PurePath, int, str]]:
    for path, body in documents.items():
        for line, text in enumerate(body.splitlines(), 1):
            for said in sought.findall(text):
                yield path, line, said
