from collections.abc import Mapping, Sequence
from dataclasses import dataclass, make_dataclass

from voicewell.session.writer import Said, ToRead, ToTranslate
from voicewell.shared.anthropic import Anthropic, HaikuFailed, ToFillIn
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.languages import LANGUAGES, Language

_MOST_TOKENS = 1024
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


@dataclass(frozen=True)
class _Read:
    readings: tuple[str, ...]


_TRANSLATED: Mapping[Language, type[object]] = {
    code: make_dataclass("_Translated", dict.fromkeys(("english", language.english_name.lower()), str).items())
    for code, language in LANGUAGES.items()
}


class HaikuWriter:
    def __init__(self, anthropic: Anthropic) -> None:
        self._anthropic = anthropic

    @property
    def used(self) -> HaikuUse:
        return self._anthropic.used

    async def readings(self, request: ToRead) -> tuple[str, ...]:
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
        answered = await self._anthropic.fill_in(asked)
        return tuple(words for reading in answered.readings if (words := _in_one_line(reading)))

    async def translated(self, request: ToTranslate) -> str:
        language = LANGUAGES[request.into].english_name
        asked = ToFillIn(
            _TRANSLATED[request.into],
            instructions=_TRANSLATE.replace("{language}", language),
            given=_after(
                request.before,
                f"Newest turn, by Voice {request.said.voice}:",
                [request.said.words, *request.or_perhaps],
            ),
            most_tokens=_MOST_TOKENS,
            thinks=False,
        )
        answered = await self._anthropic.fill_in(asked)
        translated = _in_one_line(getattr(answered, language.lower()))
        if not translated:
            raise HaikuFailed(f"Haiku gave no words in {request.into}")
        return translated


def _after(before: Sequence[Said], newest: str, its_words: Sequence[str]) -> str:
    conversation = [f"Voice {said.voice}: {said.words}" for said in before] or ["(nothing yet)"]
    return "\n".join(["Conversation so far:", *conversation, "", newest, *its_words])


def _in_one_line(text: str) -> str:
    return " ".join(text.split())
