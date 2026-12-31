import re
from collections.abc import Sequence
from difflib import SequenceMatcher
from itertools import accumulate, pairwise

from voicewell.session.listener import as_heard

__all__ = ["finished", "letters", "shared_out"]

_KHMER_LETTER = r"\u1780-\u17b3"
_MAY_END_A_WORD = re.compile(
    rf"[{_KHMER_LETTER}](?:\u17d2[{_KHMER_LETTER}]|[^\s{_KHMER_LETTER}])*|[^\s{_KHMER_LETTER}]+"
)
_ENDS_A_SENTENCE = (".", "?", "!", "。", "？", "！", "។", "៕")
_TITLES = ("Mr", "Mrs", "Ms", "Dr", "St")
_NO_TITLE = "".join(rf"(?<!\b{title}\.)" for title in _TITLES)
_SENTENCES_END = re.compile(rf"(?<!\.\.)(?:{'|'.join(map(re.escape, _ENDS_A_SENTENCE))}){_NO_TITLE}[\"'”’)»]*(?!\S)")
_LETTERS_OFF_A_WORDS_END = 1


def letters(words: str) -> str:
    return as_heard(words).replace(" ", "").replace("'", "")


def finished(words: str) -> str:
    end = max((end.end() for end in _SENTENCES_END.finditer(words)), default=0)
    return words[:end] if letters(words[end:]) else words


def shared_out(words: str, among: Sequence[str]) -> Sequence[str] | None:
    heard = [letters(each) for each in among]
    written = letters(words)
    alike = SequenceMatcher(None, "".join(heard), written, autojunk=False).get_opcodes()
    word_ends = [0, *(word.end() for word in _MAY_END_A_WORD.finditer(words))]
    letters_by = [len(letters(words[:end])) for end in word_ends]
    cuts = [0]
    for ends in accumulate(len(each) for each in heard[:-1]):
        goes_to = next((min(there + ends - here, to) for _, here, by, there, to in alike if here <= ends <= by), 0)
        nearest = min(range(len(word_ends)), key=lambda each: abs(letters_by[each] - goes_to))
        if abs(letters_by[nearest] - goes_to) > _LETTERS_OFF_A_WORDS_END:
            return None
        cuts.append(max(cuts[-1], word_ends[nearest]))
    return [words[since:to].strip() for since, to in pairwise([*cuts, len(words)])]
