import re
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from difflib import SequenceMatcher
from itertools import accumulate, groupby, pairwise

from voicewell.session.listener import MAY_END_A_WORD, letters
from voicewell.session.messages import Part, Words

__all__ = ["finished", "in_doubt_after", "shared_out", "with_doubt"]

_ENDS_A_SENTENCE = (".", "?", "!", "。", "？", "！", "។", "៕")
_TITLES = ("Mr", "Mrs", "Ms", "Dr", "St")
_NO_TITLE = "".join(rf"(?<!\b{title}\.)" for title in _TITLES)
_SENTENCES_END = re.compile(rf"(?<!\.\.)(?:{'|'.join(map(re.escape, _ENDS_A_SENTENCE))}){_NO_TITLE}[\"'”’)»]*(?!\S)")
_LETTERS_OFF_A_WORDS_END = 1


def finished(words: str) -> str:
    end = max((end.end() for end in _SENTENCES_END.finditer(words)), default=0)
    return words[:end] if letters(words[end:]) else words


def shared_out(words: str, among: Sequence[str]) -> Sequence[str] | None:
    heard = [letters(each) for each in among]
    written = letters(words)
    alike = SequenceMatcher(None, "".join(heard), written, autojunk=False).get_opcodes()
    word_ends = [0, *(word.end() for word in MAY_END_A_WORD.finditer(words))]
    letters_by = [len(letters(words[:end])) for end in word_ends]
    cuts = [0]
    for ends in accumulate(len(each) for each in heard[:-1]):
        goes_to = next((min(there + ends - here, to) for _, here, by, there, to in alike if here <= ends <= by), 0)
        nearest = min(range(len(word_ends)), key=lambda each: abs(letters_by[each] - goes_to))
        if abs(letters_by[nearest] - goes_to) > _LETTERS_OFF_A_WORDS_END:
            return None
        cuts.append(max(cuts[-1], word_ends[nearest]))
    return [words[since:to].strip() for since, to in pairwise([*cuts, len(words)])]


def with_doubt(words: str, in_doubt: AbstractSet[int]) -> Words:
    doubted, place = list[bool](), 0
    for letter in words:
        spells = len(letters(letter))
        is_inside_a_word = spells > 0 or (place - 1 in in_doubt and not letter.isspace())
        doubted.append(is_inside_a_word and place in in_doubt)
        place += spells
    return tuple(
        Part("".join(letter for letter, _ in alike), is_doubted)
        for is_doubted, alike in groupby(zip(words, doubted, strict=True), key=lambda each: each[1])
    )


def in_doubt_after(words: str, in_doubt: AbstractSet[int]) -> frozenset[int]:
    before = len(letters(words))
    return frozenset(place - before for place in in_doubt if place >= before)
