import asyncio
import json
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from voicewell.benchmark import Caption, Played, Screen, Spoken
from voicewell.session.phones.captions.writer.anthropic import Anthropic
from voicewell.shared.languages import LANGUAGES

_READER = """You read only {language}. Below is everything your phone showed you while people talked in one room: \
numbered lines, each with who said it. For every line, retell in English what that person said, as literally as you \
understood it. If a line makes no sense to you, say so."""
_JUDGE = """You judge strictly and fairly whether a reader of live captions understood what was said. "said" is what \
was truly said. "told" is what the reader, who saw only the captions, believes was said; it may also hold words from \
the turn before or after, which you ignore unless they contradict. Grade 2: the reader has the point and every fact \
that matters. Grade 1: the gist, with a fact wrong or missing. Grade 0: wrong, missing or nonsense. Say why in a few \
words."""
_OVERLAPS_SECONDS = 0.4
_JUDGED_AT_ONCE = 8
_AT_ONCE = 12
_EVERY_FACT = 2


@dataclass(frozen=True)
class Reading:
    room: str
    spoken: Spoken
    reads: str
    hearings: tuple[str, ...]
    captions: tuple[str, ...]
    told: tuple[str, ...]
    right_person: bool
    waited: float | None
    grade: int
    why: str


@dataclass(frozen=True)
class _Grade:
    grade: int
    why: str


async def read(rooms: Sequence[Played], haiku: Anthropic) -> list[Reading]:
    asking = _Asking(haiku)
    readings = await asyncio.gather(
        *(_read_in(asking, played, screen) for played in rooms for screen in played.screens)
    )
    return [each for some in readings for each in some]


class _Asking:
    def __init__(self, haiku: Anthropic) -> None:
        self._haiku = haiku
        self._room = asyncio.Semaphore(_AT_ONCE)

    async def __call__(self, system: str, *, asked: str, item: Mapping[str, object], thinks: bool) -> list[object]:
        schema = _object(items={"type": "array", "items": item})
        async with self._room:
            answered = await self._haiku.asked(
                {
                    "model": self._haiku.used.model,
                    "max_tokens": 16_000,
                    "thinking": {"type": "adaptive" if thinks else "disabled"},
                    "system": system,
                    "messages": [{"role": "user", "content": asked}],
                    "output_config": {"format": {"type": "json_schema", "schema": schema}},
                }
            )
        assert answered is not None, "Haiku gave a reader no answer"
        texts = [block["text"] for block in answered if isinstance(block, dict) and block.get("type") == "text"]
        items: list[object] = json.loads("".join(texts))["items"]
        return items


def _object(**properties: object) -> dict[str, object]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


async def _read_in(asking: _Asking, played: Played, screen: Screen) -> list[Reading]:
    language, captions = screen.language, screen.captions
    lines = "\n".join(f"{number}. Voice {each.voice}: {each.text}" for number, each in enumerate(captions, 1))
    told: dict[int, str] = {}
    retold = await asking(
        _READER.format(language=LANGUAGES[language].english_name),
        asked=lines,
        item=_object(line={"type": "integer"}, told={"type": "string"}),
        thinks=False,
    )
    for each in retold:
        match each:
            case {"line": int(line), "told": str(what)}:
                told[line - 1] = what
            case _:
                raise ValueError(f"a reader retold a line as {each}")
    seen = _seen(played.spoken, captions)
    grades = await _grades(asking, played.spoken, [[told.get(number, "") for number in each.lines] for each in seen])
    return [
        Reading(
            played.room,
            spoken,
            language,
            tuple(hearing for number in each.lines for hearing in captions[number].hearings),
            tuple(captions[number].text for number in each.lines),
            tuple(told.get(number, "") for number in each.lines),
            each.right_person,
            max((captions[number].shown_at for number in each.lines), default=None),
            grade.grade,
            grade.why,
        )
        for spoken, each, grade in zip(played.spoken, seen, grades, strict=True)
    ]


@dataclass(frozen=True)
class _Seen:
    lines: tuple[int, ...]
    right_person: bool


def _seen(spoken: Sequence[Spoken], captions: Sequence[Caption]) -> list[_Seen]:
    people = _people(spoken, captions)
    seen = []
    for said in spoken:
        together = [number for number, each in enumerate(captions) if _overlap(said, each) > _OVERLAPS_SECONDS]
        theirs = tuple(number for number in together if people.get(captions[number].voice) == said.person)
        seen.append(_Seen(theirs or tuple(together), bool(theirs)))
    return seen


async def _grades(asking: _Asking, spoken: Sequence[Spoken], told: Sequence[Sequence[str]]) -> list[_Grade]:
    items = [
        {"number": number, "said": each.text, "told": some}
        for number, (each, some) in enumerate(zip(spoken, told, strict=True))
    ]
    form = _object(number={"type": "integer"}, why={"type": "string"}, grade={"type": "integer", "enum": [0, 1, 2]})
    judged = await asyncio.gather(
        *(
            asking(
                _JUDGE,
                asked=json.dumps(items[start : start + _JUDGED_AT_ONCE], ensure_ascii=False),
                item=form,
                thinks=True,
            )
            for start in range(0, len(items), _JUDGED_AT_ONCE)
        )
    )
    grades: dict[int, _Grade] = {}
    for each in (one for some in judged for one in some):
        match each:
            case {"number": int(number), "grade": int(grade), "why": str(why)}:
                grades[number] = _Grade(grade, why)
            case _:
                raise ValueError(f"the judge graded a line as {each}")
    return [grades[number] for number in range(len(spoken))]


def _overlap(spoken: Spoken, caption: Caption) -> float:
    return min(spoken.end, caption.end) - max(spoken.start, caption.start)


def _people(spoken: Sequence[Spoken], captions: Sequence[Caption]) -> dict[int, str]:
    together: Counter[tuple[int, str]] = Counter()
    for said in spoken:
        for caption in captions:
            together[caption.voice, said.person] += round(1000 * max(0.0, _overlap(said, caption)))
    people: dict[int, str] = {}
    for (voice, person), _ in together.most_common():
        if voice not in people and person not in people.values():
            people[voice] = person
    return people


def table(readings: Sequence[Reading]) -> str:
    rows = [
        "| Room | Read in | Said in | Turns | Every fact | Gist | Right person | Seconds to caption |",
        "|" + "---|" * 8,
    ]
    groups: dict[tuple[str, str, str], list[Reading]] = {}
    for each in readings:
        groups.setdefault((each.room, each.reads, each.spoken.language), []).append(each)
        groups.setdefault(("all", each.reads, each.spoken.language), []).append(each)
        if each.reads != each.spoken.language:
            groups.setdefault((each.room, "all translated", ""), []).append(each)
            groups.setdefault(("all", "all translated", ""), []).append(each)
    for (room, reads, spoken), some in sorted(groups.items()):
        waits = [each.waited - each.spoken.end for each in some if each.waited is not None]
        rows.append(
            f"| {room} | {_called(reads)} | {_called(spoken)} | {len(some)} | {_share(each.grade == _EVERY_FACT for each in some)} "
            f"| {_share(each.grade > 0 for each in some)} | {_share(each.right_person for each in some)} "
            f"| {statistics.median(waits):.1f} (most {max(waits):.1f}) |"
        )
    return "\n".join(rows)


def _called(language: str) -> str:
    return LANGUAGES[language].english_name if language in LANGUAGES else language


def _share(right: Iterable[bool]) -> str:
    each = list(right)
    return f"{100 * sum(each) / len(each):.0f}%"
