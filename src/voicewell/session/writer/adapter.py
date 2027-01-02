import re
from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, make_dataclass

import httpx2

from voicewell.session.listener import letters
from voicewell.session.messages import Words, marked, plain
from voicewell.session.writer import Said, ToRead, ToTranslate, Writer
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.languages import LANGUAGES, LanguageCode
from voicewell.shared.translator import NoTranslator, ToFillIn, Translator, TranslatorChoice, words_in
from voicewell.shared.translator.adapter import translator_of

__all__ = ["PromptingWriter", "writer_of"]

_MOST_TOKENS = 4096
_AROUND = 12
_SPACED_LETTER = r"[0-9A-Za-z\u00c0-\u024f\u0400-\u04ff]"
_NOT_INSIDE_A_WORD = f"(?!(?<={_SPACED_LETTER}){_SPACED_LETTER})"
_READ = """\
People in one room talk with each other, each in their own language. Speech recognisers wrote down the newest turn, \
spoken in {language}, by sound alone. They mishear: a word may be swapped for one that sounds alike, letters may be \
missing, and words may be split or joined wrongly.
Work out what was really said and write it in {language}, spelled as it should be. Give three different readings, the \
likeliest first. Each sounds almost exactly like the hearings, and is what a native speaker would naturally say \
there. They differ where the hearings leave doubt: a word that sounds alike, a number, a name.
Every word must come from the sound of the hearings. The conversation only helps to choose between words that sound \
alike: never repeat, finish or answer it, and add nothing. One or two words stay one or two words. Write numbers in \
words, as spoken. Use capitals and punctuation, with a question mark for a question.
People pause in the middle of a sentence, so the turn may not be over yet. End it with a full stop or question mark \
only if its last sentence is complete; otherwise end it with a comma or with nothing.
Only if the hearings are plainly no words at all, such as a cough or "hm", give no reading."""
_TRANSLATE = """\
You interpret for people in one room who speak different languages. Say the newest turn in {language}, just as that \
person would naturally say it in {language}, with capitals and punctuation.
The words were written down by ear. The likeliest wording comes first; after it comes what else was made out of the \
same sound, where a word may be nearer to what was said. Work out what that person surely said, going by the sounds \
and by what makes sense in the conversation, and translate only that. The conversation is there to choose between \
words that sound alike and to show what they refer to: never repeat, finish or answer it. The turn may be part of a \
sentence, or carry on from what the same person said just before: then say only its own words.
Keep names, numbers, negation, who does what, and whether it is a question exact. Write numbers in digits. Never add, \
explain, answer or comment. A short turn stays short. Where the words make no sense, never guess: write … for that part.
First put it into plain English. Then say that in {language}."""
_CARRY_DOUBT = """
Parts of the turn were hard to hear. They are listed after it, and one may be only some letters of a word. Read the \
turn as a whole, and translate it as if they weren't listed. Last, for each part, copy out of your {language} the \
words that say it there, as few as will do and letter for letter. Copy only {language} words, never the part itself. \
Before them, copy the same words with a word or two around them, to show which place in your {language} is meant."""


def _hard_to_hear_in(into: LanguageCode) -> str:
    return f"hard_to_hear_in_{LANGUAGES[into].english_name.lower()}"


@dataclass(frozen=True)
class _Read:
    readings: tuple[str, ...]


@dataclass(frozen=True)
class _Copied:
    with_words_around: str
    words: str


_TRANSLATED: Mapping[LanguageCode, type[object]] = {
    code: make_dataclass("_Translated", dict.fromkeys(("english", language.english_name.lower()), str).items())
    for code, language in LANGUAGES.items()
}
_TRANSLATED_IN_DOUBT: Mapping[LanguageCode, type[object]] = {
    code: make_dataclass("_TranslatedInDoubt", [(_hard_to_hear_in(code), tuple[_Copied, ...])], bases=(form,))
    for code, form in _TRANSLATED.items()
}


def writer_of(
    choice: TranslatorChoice, clock: Clock, *, made: Callable[[], httpx2.AsyncBaseTransport]
) -> Writer | NoTranslator:
    if isinstance(choice, NoTranslator):
        return choice
    return PromptingWriter(translator_of(choice, clock, made=made))


class PromptingWriter:
    def __init__(self, translator: Translator) -> None:
        self._translator = translator

    @property
    def haiku_used(self) -> HaikuUse:
        return self._translator.haiku_used

    async def readings(self, request: ToRead) -> tuple[str, ...] | None:
        language = LANGUAGES[request.language].english_name
        asked = ToFillIn(
            _Read,
            instructions=_READ.replace("{language}", language),
            given=_after(
                request.before,
                f"Newest turn, by Voice {request.voice}, in {language}. Hearings:",
                [f"- {hearing}" for hearing in request.hearings],
            ),
            most_tokens=_MOST_TOKENS,
            thinks=False,
        )
        if (answered := await self._translator.fill_in(asked)) is None:
            return None
        return tuple(words for reading in answered.readings if (words := words_in(reading)))

    async def translated(self, request: ToTranslate) -> Words | None:
        language = LANGUAGES[request.into].english_name
        hard_to_hear = _listed(request.words)
        asked = ToFillIn(
            (_TRANSLATED_IN_DOUBT if hard_to_hear else _TRANSLATED)[request.into],
            instructions=(_TRANSLATE + (_CARRY_DOUBT if hard_to_hear else "")).replace("{language}", language),
            given=_after(
                request.before,
                f"Newest turn, by Voice {request.voice}:",
                [
                    plain(request.words),
                    *request.or_perhaps,
                    *(["", "Hard to hear:", *hard_to_hear] if hard_to_hear else []),
                ],
            ),
            most_tokens=_MOST_TOKENS,
            thinks=False,
        )
        answered = await self._translator.fill_in(asked)
        translated = None if answered is None else words_in(getattr(answered, language.lower()))
        if translated is None:
            return None
        return _doubting(translated, getattr(answered, _hard_to_hear_in(request.into), ()))


def _after(before: Sequence[Said], newest: str, its_words: Sequence[str]) -> str:
    conversation = [f"Voice {said.voice}: {said.words}" for said in before] or ["(nothing yet)"]
    return "\n".join(["Conversation so far:", *conversation, "", newest, *its_words])


def _listed(words: Words) -> Sequence[str]:
    whole, listed, since = plain(words), list[str](), 0
    for part in words:
        to = since + len(part.says)
        if part.in_doubt:
            around = (whole[max(0, since - reach) : to + reach].strip() for reach in range(_AROUND, 0, -1))
            only_there = next((each for each in around if each.count(part.says) == 1), part.says)
            listed.append(f"- {part.says}" + (f' (in "{only_there}")' if whole.count(part.says) > 1 else ""))
        since = to
    return listed


def _doubting(translated: str, hard_to_hear: Sequence[_Copied]) -> Words:
    in_doubt = set[int]()
    for copied in hard_to_hear:
        in_doubt.update(_place_of(copied, translated, taken=in_doubt))
    return marked(translated, (place in in_doubt for place in range(len(translated))))


def _place_of(copied: _Copied, translated: str, *, taken: AbstractSet[int]) -> range:
    words, around = words_in(copied.words), words_in(copied.with_words_around)
    if words is None:
        return range(0)
    places, meant = (
        _found(words, translated=translated),
        _whole_words(_found(around or words, translated=translated), translated),
    )
    nearest = [
        place for place in places if any(each.start <= place.start and place.stop <= each.stop for each in meant)
    ]
    best = _whole_words(nearest or places, translated)
    return next((place for place in best if place.start not in taken), next(iter(best), range(0)))


def _found(words: str, *, translated: str) -> Sequence[range]:
    found = re.finditer(f"{_NOT_INSIDE_A_WORD}{re.escape(words)}{_NOT_INSIDE_A_WORD}", translated)
    return [range(each.start(), each.end()) for each in found]


def _whole_words(places: Sequence[range], translated: str) -> Sequence[range]:
    return [
        place
        for place in places
        if not letters(translated[: place.start][-1:] + translated[place.stop : place.stop + 1])
    ] or places
