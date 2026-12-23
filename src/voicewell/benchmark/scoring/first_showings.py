"""When each word of a played table's Saved lines first showed on a Phone, read from what the Phones were sent."""

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence, Set

from voicewell.played_table import Bubble, LineSaved, LiveLine, LiveLineEnded, PlayedTable

# A line a Phone was sent, by the id of its Live line, as Bubbles hold each line: a Saved line is its Live line's.
type _LineKey = int


def first_showings(played: PlayedTable) -> dict[tuple[int, int], float]:
    """When each Saved line's word, by the line's place as saved and the word's in it, first showed on any Phone."""
    saved_of = {line.live_line: number for number, line in enumerate(played.saved)}
    shown_at: dict[tuple[int, int], float] = {}
    showings = sorted(
        (
            showing
            for name in played.shown
            # A Phone reading a Source language shows Bubbles, as heard; any other, its lines.
            for showing in (_in_bubbles if name in played.as_heard else _in_lines)(played, name)
        ),
        key=lambda showing: showing[0],
    )
    for at, lines in showings:
        for line, finals in lines:
            number = line.id if isinstance(line, LineSaved) else saved_of.get(line.id)
            # A Live line that ended with no word final is no Saved line's, so none of its words are kept.
            if number is None:
                continue
            words = [word.text for word in played.saved[number].words]
            final = [(number, place) for place in range(min(finals, len(words)))]
            may_change = [
                (number, place)
                for place, word in enumerate(_words_of(line)[finals:], start=finals)
                if place < len(words) and words[place] == word
            ]
            for word in (*final, *may_change):
                shown_at.setdefault(word, at)
    # shortcut: a reader of Bubbles can't always tell two lines alike apart, so such a line's words count as shown when
    # its Saved line first reached a Phone.
    reached: dict[tuple[int, int], float] = {}
    for name in played.shown:
        for received in played.received[name]:
            if isinstance(saved := received.message, LineSaved):
                for place in range(len(_words_of(saved))):
                    reached[saved.id, place] = min(received.at, reached.get((saved.id, place), received.at))
    for word, at in reached.items():
        shown_at.setdefault(word, at)
    assert len(shown_at) == sum(len(line.words) for line in played.saved), "playing a table shows every Saved line"
    return shown_at


# Each line whose words a Phone showed at one instant, with how many of them, from the first, it showed final.
type _LinesShown = tuple[float, list[tuple[LineSaved | LiveLine, int]]]


def _in_lines(played: PlayedTable, phone: str) -> Iterator[_LinesShown]:
    for showing in played.shown[phone]:
        yield (
            showing.at,
            [(line, len(_words_of(line) if isinstance(line, LineSaved) else line.final)) for line in showing.lines],
        )


def _in_bubbles(played: PlayedTable, phone: str) -> Iterator[_LinesShown]:
    """Each Bubble as heard the Phone named `phone` was sent, as it arrived, by the lines it showed."""
    for at, message, lines in _bubbles_split(played, phone):
        final = len(message.translated)
        showed: list[tuple[LineSaved | LiveLine, int]] = []
        for line, count in lines:
            showed.append((line, max(0, min(final - sum(each for _, each in showed), count))))
        yield at, showed


def _bubbles_split(
    played: PlayedTable, phone: str
) -> Iterator[tuple[float, Bubble, list[tuple[LineSaved | LiveLine, int]]]]:
    """Each Bubble the Phone named `phone` was sent, as it arrived: when, and its words split into the lines it was
    sent, with how many words each gives. A Bubble that can't be split into lines the Phone was sent is a bug."""
    # Every set of words each line was sent with, by its first word, with the line's key, and the line as last sent
    # with them and when, by the messages sent before; and, by its key, the Bubble that last showed each line.
    sent: dict[str, dict[tuple[_LineKey, tuple[str, ...]], tuple[int, LineSaved | LiveLine]]] = {}
    shown_in: dict[_LineKey, int] = {}
    # The Live lines that ended with no word final: each leaves its Bubble as it ends, so a later Bubble shows it only
    # as it was before, and it is the last tried.
    ended: set[_LineKey] = set()
    for number, received in enumerate(played.received[phone]):
        message = received.message
        if isinstance(message, LineSaved | LiveLine) and (words := tuple(_words_of(message))):
            sent.setdefault(words[0], {})[_line_key(message), words] = number, message
        if isinstance(message, LiveLineEnded):
            ended.add(message.id)
        if not isinstance(message, Bubble):
            continue
        lines = _split_into_lines((*message.translated, *message.spoken), sent, shown_in, ended, message.id)
        assert lines is not None, f"a Bubble as heard shows its lines' words one after another: {message}"
        for line, _ in lines:
            shown_in[_line_key(line)] = message.id
        yield received.at, message, lines


def _split_into_lines(
    words: Sequence[str],
    sent: Mapping[str, Mapping[tuple[_LineKey, tuple[str, ...]], tuple[int, LineSaved | LiveLine]]],
    shown_in: Mapping[_LineKey, int],
    ended: Set[_LineKey],
    bubble: int,
) -> list[tuple[LineSaved | LiveLine, int]] | None:
    """`words`, the Bubble `bubble`'s, as lines `sent`, each once, with how many words each gives, or None when they
    can't be. Of lines alike, those last shown in this Bubble come first, and a Live line that `ended` last."""

    def fits_at(at: int, said: tuple[str, ...]) -> bool:
        return tuple(words[at : at + len(said)]) == said

    # Whether the words from each place on can be lines one after another at all, were each line allowed more than
    # once: a line is tried only where the words after it can.
    can_end = [False] * len(words) + [True]
    for at in reversed(range(len(words))):
        can_end[at] = any(can_end[at + len(said)] for _, said in sent.get(words[at], {}) if fits_at(at, said))
    # Lines alike split the rest of the words alike, so each place is tried once per count of each kind used; else a
    # Bubble where many lines start alike is split by trying every order of those lines.
    kind_of: dict[_LineKey, frozenset[tuple[str, ...]]] = {}
    for at in range(len(words)):
        for key, said in sent.get(words[at], {}):
            if fits_at(at, said) and can_end[at + len(said)]:
                kind_of[key] = kind_of.get(key, frozenset()) | {said}
    failed: set[tuple[int, frozenset[tuple[frozenset[tuple[str, ...]], int]]]] = set()

    def rank(key: _LineKey, when: int) -> tuple[int, int]:
        shown = shown_in.get(key)
        return (3 if key in ended else 0 if shown == bubble else 1 if shown is None else 2), -when

    def split(at: int, used: frozenset[_LineKey]) -> list[tuple[LineSaved | LiveLine, int]] | None:
        if at == len(words):
            return []
        tried = (at, frozenset(Counter(kind_of[key] for key in used).items()))
        if tried in failed:
            return None
        fitting = sorted(
            (
                (rank(key, when), key, line, len(said))
                for (key, said), (when, line) in sent.get(words[at], {}).items()
                if key not in used and fits_at(at, said) and can_end[at + len(said)]
            ),
            key=lambda fits: fits[0],
        )
        for _, key, line, count in fitting:
            rest = split(at + count, used | {key})
            if rest is not None:
                return [(line, count), *rest]
        failed.add(tried)
        return None

    return split(0, frozenset())


def _line_key(line: LineSaved | LiveLine) -> _LineKey:
    return line.live_line if isinstance(line, LineSaved) else line.id


def _words_of(line: LineSaved | LiveLine) -> tuple[str, ...]:
    return (*line.final, *line.provisional) if isinstance(line, LiveLine) else line.words
