import re
from collections.abc import Iterator, Mapping
from pathlib import PurePath

GLOSSARY = PurePath("GLOSSARY.md")
_TERM = re.compile(r"\*\*(?P<term>[^*]+)\*\*:\n.*?(?=\n\*\*[^*]+\*\*:\n|\Z)", re.DOTALL)
_AVOIDED = re.compile(r"^_Avoid_: (.+)$", re.MULTILINE)
_ASIDE = re.compile(r"\([^)]*\)|, (?:or \w+, )?which .*")
_WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")
_MEANS_OTHER_THINGS_TOO = frozenset(
    {
        *("app", "view", "state", "status", "settings", "server", "token", "tokens", "invite", "bucket"),
        *("room", "user", "owner", "balance", "bill", "primary", "correction", "guess", "speaker", "message"),
        *(
            "translation",
            "card",
            "driver",
            "fixture",
            "client",
            "environment",
            "notice",
            "drawer",
            "clip",
            "backend",
            "test suite",
        ),
    }
)
_KEEPS_OLD_WORDS = (PurePath("lint"), PurePath("docs"), GLOSSARY)


def misnamed(files: Mapping[PurePath, str], *, glossary: str) -> Iterator[str]:
    better = {
        word.strip().lower(): entry["term"]
        for entry in _TERM.finditer(glossary)
        for words in _AVOIDED.findall(entry[0])
        for word in _ASIDE.sub("", words).split(",")
    }
    unused = _MEANS_OTHER_THINGS_TOO - better.keys()
    yield from (
        f"lint/glossary.py:1: words: {GLOSSARY} no longer avoids {word}. Take it out" for word in sorted(unused)
    )
    avoided = {word: term for word, term in better.items() if word not in _MEANS_OTHER_THINGS_TOO}
    for path, body in files.items():
        if any(path.is_relative_to(kept) for kept in _KEEPS_OLD_WORDS):
            continue
        for place, line in enumerate(body.splitlines(), 1):
            said = f" {' '.join(_WORD.findall(line)).lower()} "
            for word, term in avoided.items():
                if f" {word} " in said:
                    yield f"{path}:{place}: words: Say {term}, not {word}, as {GLOSSARY} does"
