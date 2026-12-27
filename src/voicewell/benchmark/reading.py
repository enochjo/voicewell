import asyncio
import json
import statistics
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from voicewell.benchmark import Caption, Played, ShownIn, Spoken
from voicewell.shared.anthropic import Anthropic, form
from voicewell.shared.languages import LANGUAGES

_FRESH_READER = """You read only {language}. Below is everything your phone showed you while people talked in one \
room: numbered lines, each with who said it. For every line, give the number of the Voice you believe said it, and \
retell in English what that person said, as literally as you understood it. If a line makes no sense to you, say so."""
_JUDGE = """You judge strictly and fairly whether someone who read live captions of a conversation understood what \
was said. "said" is every turn that was truly said. "retold" is every line they read, as they understood it, having \
seen only the captions. Each has the second it began. For every turn give:
- lines: the numbers of all the lines that retell the turn or a part of it, even badly. One line may hold several \
turns, one turn may be spread over several lines, and a line may hold nothing anyone said.
- why: the reason for your grade, in a few words.
- grade: 2 if those lines have the point and every fact that matters, 1 if they have the gist with a fact wrong or \
missing, 0 if they are wrong or nonsense, or there are none."""
_MOST_TOKENS = 32_000
_GIST, _EVERY_FACT = 1, 2
_WORST = 10
_BESIDE_SECONDS = 1.0
_COLUMNS = (
    "Room",
    "Read in",
    "Said in",
    "Turns",
    "Stray captions",
    "What and by whom",
    "Every fact",
    "Gist",
    "Right person",
    "Seconds to caption",
)


@dataclass(frozen=True)
class Line:
    caption: Caption
    credited_to: str | None
    understood: str


@dataclass(frozen=True)
class Reading:
    read_in: str
    spoken: Spoken
    lines: tuple[Line, ...]
    strays: tuple[Caption, ...]
    right_person: bool
    grade: int
    why: str

    @property
    def right(self) -> bool:
        return self.right_person and self.grade == _EVERY_FACT

    @property
    def waited(self) -> float | None:
        shown_at = max((line.caption.shown_at for line in self.lines), default=None)
        return None if shown_at is None else shown_at - self.spoken.end


@dataclass(frozen=True)
class Read:
    room: str
    readings: tuple[Reading, ...]


async def read(played: Played, haiku: Anthropic) -> Read:
    readings = await asyncio.gather(*(_read_in(haiku, played.spoken, shown) for shown in played.shown))
    return Read(played.room, tuple(each for some in readings for each in some))


async def _read_in(haiku: Anthropic, spoken: Sequence[Spoken], shown: ShownIn) -> list[Reading]:
    people = _people(spoken, shown.captions)
    lines = await _retold(haiku, shown, people)
    judged = await _judged(haiku, spoken, lines)
    holding = {
        turn: [
            number
            for number, line in lines.items()
            if number in judged[turn].lines and _overlap(said, line.caption) > -_BESIDE_SECONDS
        ]
        for turn, said in enumerate(spoken)
    }
    heard_in = {number: {spoken[turn].person for turn, its in holding.items() if number in its} for number in lines}
    strays: dict[int, list[Caption]] = {}
    for number, caption in enumerate(shown.captions, 1):
        if not heard_in.get(number):
            beside = max(range(len(spoken)), key=lambda turn: _overlap(spoken[turn], caption))
            strays.setdefault(beside, []).append(caption)
    readings = []
    for turn, said in enumerate(spoken):
        its = holding[turn]
        readings.append(
            Reading(
                shown.language,
                said,
                tuple(lines[number] for number in its),
                tuple(strays.get(turn, ())),
                bool(its)
                and all(
                    lines[number].credited_to == said.person and heard_in[number] == {said.person} for number in its
                ),
                judged[turn].grade if its else 0,
                judged[turn].why,
            )
        )
    return readings


async def _retold(haiku: Anthropic, shown: ShownIn, people: Mapping[int, str]) -> dict[int, Line]:
    screen = "\n".join(f"{number}. Voice {each.voice}: {each.text}" for number, each in enumerate(shown.captions, 1))
    items = await _items(
        haiku,
        form(line={"type": "integer"}, voice={"type": "integer"}, understood={"type": "string"}),
        instructions=_FRESH_READER.format(language=LANGUAGES[shown.language].english_name),
        given=f"Your phone showed:\n{screen}",
        thinks=False,
    )
    retold: dict[int, tuple[str | None, str]] = {}
    for each in items:
        match each:
            case {"line": int(number), "voice": int(voice), "understood": str(understood)}:
                retold[number] = people.get(voice), understood
            case _:
                raise ValueError(f"a reader retold a line as {each}")
    return {
        number: Line(caption, *retold[number]) for number, caption in enumerate(shown.captions, 1) if number in retold
    }


@dataclass(frozen=True)
class _Judged:
    lines: Collection[object]
    grade: int
    why: str


async def _judged(haiku: Anthropic, spoken: Sequence[Spoken], lines: Mapping[int, Line]) -> dict[int, _Judged]:
    said = [{"turn": turn, "began": round(each.start, 1), "said": each.text} for turn, each in enumerate(spoken)]
    retold = [
        {"line": number, "began": round(each.caption.start, 1), "retold": each.understood}
        for number, each in lines.items()
    ]
    items = await _items(
        haiku,
        form(
            turn={"type": "integer"},
            lines={"type": "array", "items": {"type": "integer"}},
            why={"type": "string"},
            grade={"type": "integer", "enum": [0, _GIST, _EVERY_FACT]},
        ),
        instructions=_JUDGE,
        given=json.dumps({"said": said, "retold": retold}, ensure_ascii=False),
        thinks=True,
    )
    judged: dict[int, _Judged] = {}
    for each in items:
        match each:
            case {"turn": int(turn), "lines": list(its), "grade": int(grade), "why": str(why)}:
                judged[turn] = _Judged(its, grade, why)
            case _:
                raise ValueError(f"the judge graded a turn as {each}")
    return judged


async def _items(
    haiku: Anthropic, item: Mapping[str, object], *, instructions: str, given: str, thinks: bool
) -> list[object]:
    answered = await haiku.fill_in(
        form(items={"type": "array", "items": item}),
        instructions=instructions,
        given=given,
        most_tokens=_MOST_TOKENS,
        thinks=thinks,
    )
    assert answered is not None, "Haiku gave the Benchmark no answer"
    items = answered["items"]
    assert isinstance(items, list), f"Haiku listed {items}"
    return items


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


@dataclass(frozen=True)
class _Group:
    room: str
    read_in: str
    said_in: str
    readings: Sequence[Reading]


def report(rooms: Sequence[Read]) -> str:
    rows = [
        f"| {' | '.join(_COLUMNS)} |",
        "|" + "---|" * len(_COLUMNS),
        *(_row(group) for group in _groups(rooms)),
    ]
    return "\n".join([*rows, "", *_worst(rooms)])


def _groups(rooms: Sequence[Read]) -> Iterable[_Group]:
    everything = [reading for room in rooms for reading in room.readings]
    for room, readings in [("all", everything), *((each.room, each.readings) for each in rooms)]:
        if translated := [each for each in readings if each.read_in != each.spoken.language]:
            yield _Group(room, "all translated", "", translated)
        pairs: dict[tuple[str, str], list[Reading]] = {}
        for each in readings:
            pairs.setdefault((_name(each.read_in), _name(each.spoken.language)), []).append(each)
        for (read_in, said_in), some in sorted(pairs.items()):
            yield _Group(room, read_in, said_in, some)


def _row(group: _Group) -> str:
    each, strays = group.readings, sum(len(reading.strays) for reading in group.readings)
    turns = len(each)
    cells = [
        group.room,
        group.read_in,
        group.said_in,
        str(turns),
        str(strays),
        _share(sum(reading.right for reading in each), of=turns + strays),
        _share(sum(reading.grade == _EVERY_FACT for reading in each), of=turns),
        _share(sum(reading.grade >= _GIST for reading in each), of=turns),
        _share(sum(reading.right_person for reading in each), of=turns),
        _wait([reading.waited for reading in each if reading.waited is not None]),
    ]
    return f"| {' | '.join(cells)} |"


def _name(language: str) -> str:
    return LANGUAGES[language].english_name


def _share(right: int, *, of: int) -> str:
    return f"{100 * right / of:.0f}%"


def _wait(waits: Sequence[float]) -> str:
    return f"{statistics.median(waits):.1f} (most {max(waits):.1f})" if waits else "no caption"


def _worst(rooms: Sequence[Read]) -> Iterable[str]:
    wrong = [(room.room, reading) for room in rooms for reading in room.readings if not reading.right or reading.strays]
    wrong.sort(key=lambda each: (each[1].grade + each[1].right_person, -len(each[1].strays)))
    yield f"The worst {min(_WORST, len(wrong))} of {len(wrong)} that went wrong:"
    for room, reading in wrong[:_WORST]:
        yield f"\n{room}, read in {_name(reading.read_in)}. {reading.why}"
        yield f"  said by {reading.spoken.person}: {reading.spoken.text}"
        for line in reading.lines:
            yield f"  saw under {line.credited_to or 'nobody known'}: {line.caption.text}"
            yield f"  understood: {line.understood}"
        if not reading.lines:
            yield "  saw nothing of it"
        for stray in reading.strays:
            yield f"  saw beside it, though nobody said it: {stray.text}"
