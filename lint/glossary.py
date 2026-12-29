import re
from collections.abc import Iterator, Mapping
from pathlib import PurePath

from lint.claims import ASKS_THE_DATABASE, texts
from lint.rules import is_test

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
            "device",
            "test suite",
        ),
    }
)
_FINE_IN_A_SENTENCE = frozenset(
    {"card", "correction", "guess", "message", "owner", "primary", "room", "speaker", "token", "tokens"}
)
_SPEAKS_TO_PEOPLE = (
    PurePath("src/voicewell/front_desk"),
    PurePath("src/voicewell/gpus"),
    PurePath("phone_page/page/src"),
)
_FEWEST_WORDS_OF_A_SENTENCE = 2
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
    in_a_sentence = {word: better[word] for word in _MEANS_OTHER_THINGS_TOO & better.keys() - _FINE_IN_A_SENTENCE}
    for path, body in files.items():
        yield from _said_to_people(path, body, in_a_sentence)
        if any(path.is_relative_to(kept) for kept in _KEEPS_OLD_WORDS):
            continue
        for place, line in enumerate(body.splitlines(), 1):
            said = f" {' '.join(_WORD.findall(line)).lower()} "
            for word, term in avoided.items():
                if f" {word} " in said:
                    yield f"{path}:{place}: words: Say {term}, not {word}, as {GLOSSARY} does"


def _said_to_people(path: PurePath, body: str, in_a_sentence: Mapping[str, str]) -> Iterator[str]:
    is_shown = path.suffix == ".py" and path.name != "adapter.py" and not is_test(path)
    for text, line in texts(path, body) if is_shown and any(map(path.is_relative_to, _SPEAKS_TO_PEOPLE)) else ():
        if len(text.split()) >= _FEWEST_WORDS_OF_A_SENTENCE and not ASKS_THE_DATABASE.match(text):
            for word in {each.lower().removesuffix("s") for each in _WORD.findall(text)} & in_a_sentence.keys():
                yield f"{path}:{line}: words: Tell people of {in_a_sentence[word]}, not of a {word}, as {GLOSSARY} does"
