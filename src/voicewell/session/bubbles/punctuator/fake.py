from voicewell.session.bubbles.punctuator import Case, Mark, Written

_MARKS: tuple[Mark, ...] = (".", ",", "?")


class FakePunctuator:
    def __init__(self, properly_written: str) -> None:
        self._known: dict[str, Written] = {}
        for word in properly_written.split():
            mark: Mark = next((mark for mark in _MARKS if word.endswith(mark)), "")
            bare = word.removesuffix(mark)
            self._known[bare.lower()] = Written(_case_of(bare), mark)

    def written(self, words: tuple[str, ...]) -> tuple[Written, ...]:
        return tuple(self._known.get(word, Written("lower", "")) for word in words)


def _case_of(word: str) -> Case:
    if len(word) > 1 and word.isupper():
        return "upper"
    return "capitalised" if word[0].isupper() else "lower"
