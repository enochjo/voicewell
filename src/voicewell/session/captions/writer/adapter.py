from voicewell.session.captions.writer import ToWrite, Written
from voicewell.shared.anthropic import Anthropic, form
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.languages import LANGUAGES

_ENGLISH = "english"
_MOST_TOKENS = 1024
_INSTRUCTIONS = """\
You write live captions for people in one room who speak different languages. A speech recogniser wrote down each \
turn by sound alone, in whatever language it was spoken. Write the newest turn in {language}, as that person would \
naturally say it, with capitals and punctuation. The turn may carry on from what the same person said just before: \
then write only its own words.
There are several hearings of the turn, through different phones and models; the last is usually the best. The \
recogniser mishears: a word may be swapped for one that sounds alike, letters may be missing, names may be misspelt, \
and there is no punctuation. A hearing may also be noise, or catch someone else who talked at the same time. Work out \
from the sounds what was really said, going by what makes sense in one language and by what the hearings share.
Every word you write must come from the hearings. Use the conversation only to choose between words that sound alike, \
never to fill in, finish or repeat something. People often answer in one or two words: a short turn stays short, so \
"great" is "Great." and "ninety dollars" is "Ninety dollars."
Keep names, numbers, negation, who did what, and whether it is a question exact. Never add, explain, answer or \
comment. Where part can't be made out, write … for that part only. If no words can be made out, leave both empty.
First put what was said into plain English. Then write that in {language}."""


class HaikuWriter:
    def __init__(self, anthropic: Anthropic) -> None:
        self._anthropic = anthropic

    @property
    def used(self) -> HaikuUse:
        return self._anthropic.used

    async def write(self, request: ToWrite) -> Written | None:
        language = LANGUAGES[request.language].english_name
        answered = await self._anthropic.fill_in(
            form(**{written: {"type": "string"} for written in (_ENGLISH, language.lower())}),
            instructions=_INSTRUCTIONS.replace("{language}", language),
            given=_in_words(request),
            most_tokens=_MOST_TOKENS,
            thinks=False,
        )
        if answered is None:
            return None
        return Written(_in_one_line(answered[_ENGLISH]), _in_one_line(answered[language.lower()]))


def _in_words(request: ToWrite) -> str:
    before = "\n".join(f"Voice {said.voice}: {said.words}" for said in request.before)
    hearings = "\n".join(f"- {hearing}" for hearing in (*request.other_hearings, request.best_hearing))
    return f"Conversation so far:\n{before or '(nothing yet)'}\n\nNewest turn, by Voice {request.voice}:\n{hearings}"


def _in_one_line(text: object) -> str:
    return " ".join(str(text).split())
