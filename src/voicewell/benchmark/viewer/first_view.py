"""A run's first view, the same at the end of scripts/bench and at the top of the Viewer, whatever the run's size: a
one-line verdict, a grid with a square for each Translation Language pair or Diarization Condition, a card only for each
that moved, one line for those that held steady, and notes on what wasn't played or has no limit yet. Each is judged
by three headline Metrics, moved as its Whole run marks say."""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field

from voicewell import languages
from voicewell.benchmark.plan import Languages
from voicewell.benchmark.translation.results import ERASURE, FIGURES_SAID, LATENCY, QUALITY_ESTIMATE
from voicewell.benchmark.viewer_file import FirstCard, FirstSquare, FirstView, ErrorFound, SquareMoved, WholeRunMark

# The headline figures of each benchmark, by their Whole run marks' names: on Translation median Latency, the final
# Quality estimate and Erasure; on Diarization each Condition's median Coverage, Purity and Voices.
_HEADLINE_TRANSLATION = frozenset(
    name
    for figure, name, _ in FIGURES_SAID
    if figure in {f"{LATENCY}.median_s", f"{QUALITY_ESTIMATE}.final", f"{ERASURE}.per_100_characters"}
)
_HEADLINE_DIARIZATION = frozenset({"Coverage, median", "Purity, median", "Speaker count error, median voices"})
# Each square's mark in the end-of-run message's grid.
_SIGN: dict[SquareMoved, str] = {
    "worse": "▼",
    "better": "▲",
    "about the same": "·",
    "no limit yet": "?",
    "not played": "–",
}
_GRID_KEY = "  ▼ worse  ▲ better  · about the same  ? no limit yet  – not played  (a number: its new Errors)"


@dataclass(frozen=True)
class Played:
    """One folder of a run's sides as played: its languages; how each of its figures moved; its Errors; the first Clip or
    stretch it played, by its picker value; on Translation, whether its pair has a Quality estimate limit yet; and on
    Diarization, the Condition each Clip played in, by its picker value, so each Condition is a square of its own."""

    languages: Languages
    marks: tuple[WholeRunMark, ...]
    errors: tuple[ErrorFound, ...]
    place: str
    has_quality_estimate_limit: bool
    conditions: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class NotPlayed:
    """A Language pair the run's plan named that it kept none of, and what its material lacks, such as "no Test meetings
    yet", or None when it lacks nothing."""

    languages: Languages
    why: str | None


def first_view(played: Sequence[Played], not_played: Sequence[NotPlayed] = ()) -> FirstView:
    """What a run of the sides `played`, in its plan's order, shows first, with a note for each of `not_played`."""
    squares: list[FirstSquare] = []
    cards: list[FirstCard] = []
    no_limit: list[str] = []
    for sides, name, marks, errors, place in _squared(played):
        new = sum(error.status == "new" for error in errors)
        headline = [mark for mark in marks if _is_headline(mark)]
        moved = [mark for mark in headline if mark.moved != "about the same"]
        # Diarization holds no figure to a limit, judging each by the way its Metric points.
        limited = sides.has_quality_estimate_limit if sides.languages.reading is not None else True
        said: SquareMoved = "about the same" if limited else "no limit yet"
        if any(mark.moved == "worse" for mark in moved):
            said = "worse"
        elif moved:
            said = "better"
        if not limited:
            no_limit.append(name)
        squares.append(FirstSquare(sides.languages.spoken, sides.languages.reading, name, said, new, place))
        if said in ("worse", "better"):
            cards.append(
                FirstCard(
                    sides.languages.spoken,
                    sides.languages.reading,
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
    every = [*(sides.languages for sides in played), *(each.languages for each in not_played)]
    said_in = tuple(dict.fromkeys(pair.spoken for pair in every))
    # Read in along the top in the run's order of languages, those said in first, so a set's grid is square.
    read_in = {pair.reading for pair in every if pair.reading is not None}
    translation = bool(read_in)
    worse = sum(square.moved == "worse" for square in squares)
    noun = ("Language pair", "Language pairs") if translation else ("Condition", "Conditions")
    total = len(squares) - len(not_played)
    notes = [f"{each.languages.said}: not played{', ' + each.why if each.why else ''}" for each in not_played]
    if no_limit:
        its = "its" if len(no_limit) == 1 else "their"
        notes.append(
            f"No Quality estimate limit yet for {', '.join(no_limit)}: {its} Quality estimates show, none counted an Error."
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
    count of squares about the same, and the notes."""
    lines = [view.verdict, *_grid(view), _GRID_KEY]
    for card in view.cards:
        errors = f", {card.new_errors} new Error{'s' * (card.new_errors != 1)}" if card.new_errors else ""
        lines.append(f"{card.moved.capitalize()}: {card.name}{errors}")
        lines += [
            f"  {'' if mark.row is None else mark.row + ': '}{mark.name}: {mark.before} → {mark.after}"
            for mark in card.marks
        ]
    if view.steady:
        lines.append(f"About the same in {len(view.steady)}.")
    lines += view.notes
    return "\n".join(lines) + "\n"


def _grid(view: FirstView) -> list[str]:
    """The grid's lines: on Translation, a row for each language said in and a column for each read in; on Diarization, a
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
    """A square's mark, with its count of new Errors beside it, if any."""
    return _SIGN[square.moved] + (str(square.new_errors) if square.new_errors else "")


def _squared(
    played: Sequence[Played],
) -> Iterator[tuple[Played, str, tuple[WholeRunMark, ...], tuple[ErrorFound, ...], str]]:
    """Each square of `played`, with its sides, name, marks, Errors and first place: one for each Translation
    Language pair, and one for each Condition of a Diarization run, or one for the run when it kept none."""
    for sides in played:
        rows = dict.fromkeys(mark.row for mark in sides.marks if mark.row is not None)
        if sides.languages.reading is not None or not rows:
            yield sides, sides.languages.said, sides.marks, sides.errors, sides.place
            continue
        for row in rows:
            places = [place for place, condition in sides.conditions.items() if condition == row]
            yield (
                sides,
                row,
                tuple(mark for mark in sides.marks if mark.row == row),
                tuple(error for error in sides.errors if error.place in places),
                places[0],
            )


def _is_headline(mark: WholeRunMark) -> bool:
    return mark.name in (_HEADLINE_DIARIZATION if mark.reading is None else _HEADLINE_TRANSLATION)
