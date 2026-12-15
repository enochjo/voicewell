"""A run's first view, the same at the end of scripts/bench and at the top of Watching, whatever the run's size: a
one-line verdict, a grid with a square for each reading, a card only for each reading that moved, one line for those
that held steady, and notes on what wasn't played or has no limit yet. Each reading is judged by three headline
Measures, moved as its Whole run marks say."""

from collections.abc import Sequence
from dataclasses import dataclass

from voicewell import languages
from voicewell.bench.comparison import FIRST_READING
from voicewell.bench.plan import Languages
from voicewell.bench.translation.results import ERASURE, FIGURES_SAID, LAG, MEANING_SCORE
from voicewell.bench.watching_file import FirstCard, FirstSquare, FirstView, Flag, SquareMoved, WholeRunMark

# The three headline figures of each route, by their Whole run marks' names: on Translation typical Lag, the Meaning
# score as finally shown and Erasure; on Hearing words heard wrong, words under the wrong person, and typical First shown.
_HEADLINE_TRANSLATION = frozenset(
    name
    for figure, name, _ in FIGURES_SAID
    if figure in {f"{LAG}.typical_s", f"{MEANING_SCORE}.finally_shown", f"{ERASURE}.per_100_characters"}
)
# Heard wrong is kept under tcpWER's name whatever the unit, so it is tcpCER too on a table scored in characters.
_HEADLINE_HEARING_TCPWER_OR_TCPCER = frozenset({"tcpWER, share", "wrong person, share", "First shown, typical"})
# Each square's mark in the end-of-run message's grid.
_SIGN: dict[SquareMoved, str] = {
    "worse": "▼",
    "better": "▲",
    "about the same": "·",
    "no limit yet": "?",
    "not played": "–",
}
_GRID_KEY = "  ▼ worse  ▲ better  · about the same  ? no limit yet  – not played  (a number: its new Flags)"


@dataclass(frozen=True)
class Played:
    """A reading of a run as played: its languages; how each of its figures moved; its Flags; the first Test clip or
    stretch it played, by its picker value; on Translation, whether its pair has a Meaning-strayed limit yet; and
    whether it was a first reading, with nothing before. A Hearing reading has a limit while any of its headline figures
    is held to one."""

    languages: Languages
    marks: tuple[WholeRunMark, ...]
    flags: tuple[Flag, ...]
    place: str
    meaning_strayed_limit: bool
    first: bool


@dataclass(frozen=True)
class NotPlayed:
    """A reading the run's plan named that it kept none of, and what its material lacks, such as "no Test meetings
    yet", or None when it lacks nothing."""

    languages: Languages
    why: str | None


def first_view(played: Sequence[Played], not_played: Sequence[NotPlayed] = ()) -> FirstView:
    """What a run of the readings `played`, in its plan's order, shows first, with a note for each of `not_played`."""
    squares: list[FirstSquare] = []
    cards: list[FirstCard] = []
    no_limit: list[str] = []
    for reading in played:
        name = reading.languages.said
        # A first reading's Flags are new only against nothing, so none is counted new.
        new = 0 if reading.first else sum(flag.status == "new" for flag in reading.flags)
        headline = [mark for mark in reading.marks if _is_headline(mark)]
        moved = [mark for mark in headline if mark.moved != "about the same"]
        limited = (
            reading.meaning_strayed_limit
            if reading.languages.reading is not None
            else any(mark.limit is not None for mark in headline)
        )
        said: SquareMoved = "about the same" if limited else "no limit yet"
        if any(mark.moved == "worse" for mark in moved):
            said = "worse"
        elif moved:
            said = "better"
        if not limited:
            no_limit.append(name)
        squares.append(FirstSquare(reading.languages.spoken, reading.languages.reading, name, said, new, reading.place))
        if said in ("worse", "better"):
            cards.append(
                FirstCard(
                    reading.languages.spoken,
                    reading.languages.reading,
                    name,
                    "worse" if said == "worse" else "better",
                    new,
                    tuple(moved),
                )
            )
    squares += [
        FirstSquare(each.languages.spoken, each.languages.reading, each.languages.said, "not played", 0, None)
        for each in not_played
    ]
    every = [*(reading.languages for reading in played), *(each.languages for each in not_played)]
    said_in = tuple(dict.fromkeys(pair.spoken for pair in every))
    # Read in along the top in the run's order of languages, those said in first, so a set's grid is square.
    read_in = {pair.reading for pair in every if pair.reading is not None}
    translation = bool(read_in)
    worse = sum(square.moved == "worse" for square in squares)
    noun = ("Language pair", "Language pairs") if translation else ("table", "tables")
    total = len(played)
    notes = [f"{reading.languages.said}: {FIRST_READING}" for reading in played if reading.first]
    notes += [f"{each.languages.said}: not played{', ' + each.why if each.why else ''}" for each in not_played]
    if no_limit:
        its = "its" if len(no_limit) == 1 else "their"
        notes.append(
            f"No Meaning-strayed limit yet for {', '.join(no_limit)}: {its} Meaning scores show, unflagged."
            if translation
            else f"No limit yet on the headline Measures of {', '.join(no_limit)}: {its} figures show, unjudged."
        )
    return FirstView(
        f"Worse in {worse} of {total} {noun[total != 1]}" if worse else "Nothing got worse",
        said_in,
        tuple(code for code in dict.fromkeys([*said_in, *read_in]) if code in read_in),
        tuple(squares),
        tuple(sorted(cards, key=lambda card: card.moved != "worse")),
        tuple(square.name for square in squares if square.moved == "about the same"),
        tuple(notes),
    )


def said(view: FirstView) -> str:
    """`view` as the end-of-run message prints it, in plain text: the verdict, the grid and its key, each card, the
    count of readings about the same, and the notes."""
    lines = [view.verdict, *_grid(view), _GRID_KEY]
    for card in view.cards:
        flags = f", {card.new_flags} new Flag{'s' * (card.new_flags != 1)}" if card.new_flags else ""
        lines.append(f"{card.moved.capitalize()}: {card.name}{flags}")
        lines += [
            f"  {'' if mark.row is None else mark.row + ': '}{mark.name}: {mark.before} → {mark.after}"
            for mark in card.marks
        ]
    if view.steady:
        lines.append(f"About the same in {len(view.steady)}.")
    lines += view.notes
    return "\n".join(lines) + "\n"


def _grid(view: FirstView) -> list[str]:
    """The grid's lines: on Translation, a row for each language said in and a column for each read in; on Hearing, a
    line for each table."""
    if not view.read_in:
        return [f"  {_sign(square)} {square.name}" for square in view.squares]
    rows = [languages.english_name(code) for code in view.said_in]
    columns = [languages.english_name(code) for code in view.read_in]
    side = max(len(row) for row in rows) + 2
    width = max(len(column) for column in columns) + 2
    squares = {(square.spoken, square.reading): square for square in view.squares}
    lines = [" " * (2 + side) + "".join(column.ljust(width) for column in columns)]
    for code, row in zip(view.said_in, rows, strict=True):
        cells = [squares.get((code, reading)) for reading in view.read_in]
        lines.append(
            f"  {row.ljust(side)}" + "".join(("" if cell is None else _sign(cell)).ljust(width) for cell in cells)
        )
    return [line.rstrip() for line in lines]


def _sign(square: FirstSquare) -> str:
    """A square's mark, with its count of new Flags beside it, if any."""
    return _SIGN[square.moved] + (str(square.new_flags) if square.new_flags else "")


def _is_headline(mark: WholeRunMark) -> bool:
    return mark.name in (_HEADLINE_HEARING_TCPWER_OR_TCPCER if mark.reading is None else _HEADLINE_TRANSLATION)
