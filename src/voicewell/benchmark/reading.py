import asyncio
import json
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from voicewell.benchmark import EVERY_FACT, GIST, Caption, Line, Played, Read, Reading, ShownIn, Spoken
from voicewell.shared.anthropic import Anthropic, form
from voicewell.shared.languages import LANGUAGES

__all__ = ["read"]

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
_BESIDE_SECONDS = 1.0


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
            grade={"type": "integer", "enum": [0, GIST, EVERY_FACT]},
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
