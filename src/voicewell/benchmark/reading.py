import json
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from voicewell.benchmark import (
    Caption,
    Grade,
    Line,
    Played,
    Read,
    Reading,
    ShownIn,
    Spoken,
    Stopped,
)
from voicewell.session.ids import VoiceNumber
from voicewell.shared.anthropic import Anthropic, HaikuFailed, ToFillIn
from voicewell.shared.languages import LANGUAGES
from voicewell.shared.tasks import each_answer

__all__ = ["read"]

_FRESH_READER = """You read only {language}. Below is everything your phone showed you while people talked in one \
room: numbered lines, each with who said it. For every line, give the number of the Voice you believe said it, and \
retell in English what that person said, as literally as you understood it. If a line makes no sense to you, say so."""
_JUDGE = f"""You judge strictly and fairly whether someone who read live captions of a conversation understood what \
was said. "said" is every turn that was truly said. "retold" is every line they read, as they understood it, having \
seen only the captions. Each has the second it began. For every turn give:
- lines: the numbers of all the lines that retell the turn or a part of it, even badly. One line may hold several \
turns, one turn may be spread over several lines, and a line may hold nothing anyone said.
- why: the reason for your grade, in a few words.
- grade: {Grade.EVERY_FACT} if those lines have the point and every fact that matters, {Grade.GIST} if they have the gist with a \
fact wrong or missing, {Grade.NEITHER} if they are wrong or nonsense, or there are none."""
_MOST_TOKENS = 32_000
_BESIDE_SECONDS = 1.0
_ASKS = 3


@dataclass(frozen=True)
class _Retold:
    line: int
    voice: VoiceNumber
    understood: str


@dataclass(frozen=True)
class _Judged:
    turn: int
    lines: tuple[int, ...]
    why: str
    grade: Grade


class _Each[Answer](Protocol):
    @property
    def items(self) -> tuple[Answer, ...]: ...


@dataclass(frozen=True)
class _EachLine:
    items: tuple[_Retold, ...]


@dataclass(frozen=True)
class _EachTurn:
    items: tuple[_Judged, ...]


async def read(played: Played, haiku: Anthropic) -> Read:
    readings = await each_answer(*(_read_in(haiku, played, shown) for shown in played.shown))
    return Read(played.room, tuple(each for some in readings for each in some))


async def _read_in(haiku: Anthropic, played: Played, shown: ShownIn) -> list[Reading]:
    spoken, english_name = played.spoken, LANGUAGES[shown.language].english_name
    asking = _Asking(haiku, f"{played.room} read in {english_name}")
    captions = dict(enumerate(shown.captions, 1))
    retold = await _retold(asking, captions, english_name)
    judged = await _judged(asking, spoken, captions, retold=retold)
    holding = {
        turn: [number for number in captions if number in judged[turn].lines and _is_beside(said, captions[number])]
        for turn, said in enumerate(spoken)
    }
    heard_in = {number: {spoken[turn].person for turn, its in holding.items() if number in its} for number in captions}
    strays: dict[int, list[Caption]] = {turn: [] for turn in holding}
    for number, caption in captions.items():
        if not heard_in[number]:
            strays[max(strays, key=lambda turn: _overlap(spoken[turn], caption))].append(caption)
    people = _people(spoken, shown.captions)
    lines = {number: Line(captions[number], people.get(each.voice), each.understood) for number, each in retold.items()}
    return [
        Reading(
            shown.language,
            said,
            lines=tuple(lines[number] for number in holding[turn]),
            strays=tuple(strays[turn]),
            right_person=bool(holding[turn])
            and all(
                lines[number].credited_to == said.person and heard_in[number] == {said.person}
                for number in holding[turn]
            ),
            grade=judged[turn].grade if holding[turn] else Grade.NEITHER,
            why=judged[turn].why,
        )
        for turn, said in enumerate(spoken)
    ]


async def _retold(asking: "_Asking", captions: Mapping[int, Caption], english_name: str) -> dict[int, _Retold]:
    screen = "\n".join(f"{number}. Voice {each.voice}: {each.text}" for number, each in captions.items())
    return await asking.about_each(
        captions,
        ToFillIn(
            _EachLine,
            instructions=_FRESH_READER.format(language=english_name),
            given=f"Your phone showed:\n{screen}",
            most_tokens=_MOST_TOKENS,
            thinks=False,
        ),
        one="line",
        number_of=lambda each: each.line,
    )


async def _judged(
    asking: "_Asking", spoken: Sequence[Spoken], captions: Mapping[int, Caption], *, retold: Mapping[int, _Retold]
) -> dict[int, _Judged]:
    said = [{"turn": turn, "began": round(each.start, 1), "said": each.text} for turn, each in enumerate(spoken)]
    lines = [
        {"line": number, "began": round(each.start, 1), "retold": retold[number].understood}
        for number, each in captions.items()
    ]
    return await asking.about_each(
        range(len(spoken)),
        ToFillIn(
            _EachTurn,
            instructions=_JUDGE,
            given=json.dumps({"said": said, "retold": lines}, ensure_ascii=False),
            most_tokens=_MOST_TOKENS,
            thinks=True,
        ),
        one="turn",
        number_of=lambda each: each.turn,
    )


@dataclass(frozen=True)
class _Asking:
    haiku: Anthropic
    reading: str

    async def about_each[Answer](
        self, numbers: Collection[int], asked: ToFillIn[_Each[Answer]], *, one: str, number_of: Callable[[Answer], int]
    ) -> dict[int, Answer]:
        answers: dict[int, Answer] = {}
        for _ in range(_ASKS):
            try:
                answered = await self.haiku.fill_in(asked)
            except HaikuFailed as failed:
                raise Stopped(f"{self.reading}: {failed}. Read it again.") from failed
            answers = {number_of(each): each for each in answered.items}
            if answers.keys() >= set(numbers):
                return {number: answers[number] for number in numbers}
        left_out = ", ".join(str(number) for number in numbers if number not in answers)
        raise Stopped(f"{self.reading}: Haiku said nothing of {one} {left_out}. Read it again.")


def _is_beside(spoken: Spoken, caption: Caption) -> bool:
    return _overlap(spoken, caption) > -_BESIDE_SECONDS


def _overlap(spoken: Spoken, caption: Caption) -> float:
    return min(spoken.end, caption.end) - max(spoken.start, caption.start)


@dataclass(frozen=True)
class _Together:
    voice: VoiceNumber
    person: str


def _people(spoken: Sequence[Spoken], captions: Sequence[Caption]) -> dict[VoiceNumber, str]:
    together: Counter[_Together] = Counter()
    for said in spoken:
        for caption in captions:
            together[_Together(caption.voice, said.person)] += round(1000 * max(0.0, _overlap(said, caption)))
    people: dict[VoiceNumber, str] = {}
    for each, _ in together.most_common():
        if each.voice not in people and each.person not in people.values():
            people[each.voice] = each.person
    return people
