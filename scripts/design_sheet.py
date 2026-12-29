import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from voicewell.shared.wire import read_answer, read_each_answer

_PIXELS = 3
_ONE_PLACE = 1

_MARGIN = 160
_GAP = 200
_HEADING_ROOM = 260
_LETTER_ROOM = 90
_ROOM_ABOVE_WORDS = 80
_GAP_IN_KEY = 28
_MOST_IDEAS = 3
_TEXT_LINE = 92
_BACKGROUND, _INK, _OUTLINE, _ORANGE = "#ffffff", "#111111", "#c4c6cc", "#f58a00"
_LINE_COLOURS: Mapping[str, str] = {"A": "#d6006e", "B": "#0068e0", "C": "#00824a", "D": "#7a35c9", "E": "#a83a00"}


def _font(size: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.load_default(size)
    assert isinstance(font, ImageFont.FreeTypeFont)
    return font


_HEADING, _WORDS, _LETTER, _BADGE = _font(104), _font(68), _font(60), _font(52)


@dataclass(frozen=True)
class _Line:
    edges: tuple[str, ...]
    says: str


@dataclass(frozen=True)
class _Box:
    idea: int
    around: tuple[str, ...] | None
    between: tuple[str, ...] | None


@dataclass(frozen=True)
class _Idea:
    picture: str
    says: str


@dataclass(frozen=True)
class _Sheet:
    picture: str
    lines: tuple[_Line, ...]
    boxes: tuple[_Box, ...]
    ideas: tuple[_Idea, ...]


@dataclass(frozen=True)
class _Point:
    x: float
    y: float


@dataclass(frozen=True)
class _Thing:
    id: str
    left: float
    top: float
    right: float
    bottom: float


@dataclass(frozen=True)
class _Places:
    at: Sequence[float]
    upright: bool


@dataclass(frozen=True)
class _Mark:
    letter: str
    at: float
    upright: bool


@dataclass(frozen=True)
class _Words:
    key: Mapping[str, Sequence[str]]
    of_ideas: Sequence[Sequence[str]]


@dataclass(frozen=True)
class _Sides:
    left: float
    top: float
    right: float
    bottom: float

    def at(self, side: str) -> float:
        match side:
            case "left":
                return self.left
            case "top":
                return self.top
            case "right":
                return self.right
            case "bottom":
                return self.bottom
            case _:
                sys.exit(f"{side} is no side of a thing.")


@dataclass(frozen=True)
class _Layout:
    wide: int
    high: int
    top: int

    @property
    def words_top(self) -> int:
        return self.top + self.high + _ROOM_ABOVE_WORDS

    @property
    def phone(self) -> _Sides:
        return _Sides(_MARGIN, top=self.top, right=_MARGIN + self.wide, bottom=self.top + self.high)


class _Measured:
    def __init__(self, picture: Path) -> None:
        self._things = {thing.id: thing for thing in read_each_answer(picture.with_suffix(".json").read_text(), _Thing)}

    def thing(self, name: str) -> _Sides:
        if name not in self._things:
            sys.exit(f'Nothing called "{name}" was measured in this picture.')
        thing = self._things[name]
        return _Sides(
            thing.left * _PIXELS, top=thing.top * _PIXELS, right=thing.right * _PIXELS, bottom=thing.bottom * _PIXELS
        )

    def places(self, edges: Sequence[str]) -> _Places:
        sides = {edge.rpartition(".")[2] for edge in edges}
        upright = sides <= {"left", "right"}
        if len(edges) <= 1 or not (upright or sides <= {"top", "bottom"}):
            sys.exit(f"{_listed(edges)} must be two or more edges, all left or right, or all top or bottom.")
        at = [self.thing(name).at(side) for name, _, side in (edge.rpartition(".") for edge in edges)]
        return _Places(at, upright=upright)


def _listed(edges: Sequence[str]) -> str:
    return " and ".join(edges) or "No edges"


def _draw_lines(draw: ImageDraw.ImageDraw, lines: Sequence[_Line], *, measured: _Measured, layout: _Layout) -> None:
    phone = layout.phone
    marks = [_marked(letter, line, measured) for letter, line in zip(_LINE_COLOURS, lines, strict=False)]
    clear = {True: 0.0, False: 0.0}
    for mark in sorted(marks, key=lambda mark: (mark.upright, mark.at, mark.letter)):
        place, colour = mark.at, _LINE_COLOURS[mark.letter]
        at = max(place, clear[mark.upright])
        clear[mark.upright] = at + 56
        if mark.upright:
            draw.line((phone.left + place, phone.top - 14, phone.left + place, phone.bottom), colour, 5)
            draw.text((phone.left + at, phone.top - 24), mark.letter, colour, _LETTER, anchor="ms")
        else:
            draw.line((phone.left - 14, phone.top + place, phone.right, phone.top + place), colour, 5)
            draw.text((phone.left - 28, phone.top + at), mark.letter, colour, _LETTER, anchor="rm")


def _marked(letter: str, line: _Line, measured: _Measured) -> _Mark:
    places = measured.places(line.edges)
    if max(places.at) - min(places.at) > _ONE_PLACE * _PIXELS:
        stand = ", ".join(f"{edge} at {place / _PIXELS:g}" for edge, place in zip(line.edges, places.at, strict=True))
        sys.exit(f"Line {letter} has no one place to stand: {stand}.")
    return _Mark(letter, sum(places.at) / len(places.at), upright=places.upright)


def _draw_box(draw: ImageDraw.ImageDraw, box: _Box, *, measured: _Measured, layout: _Layout) -> None:
    gap = box.between
    names = box.around if gap is None else tuple(edge.rpartition(".")[0] for edge in gap)
    if names is None:
        sys.exit(f"The box of idea {box.idea} says neither what it is around nor what it is between.")
    around = [measured.thing(name) for name in names]
    x0, y0 = min(thing.left for thing in around), min(thing.top for thing in around)
    x1, y1 = max(thing.right for thing in around), max(thing.bottom for thing in around)
    room = 5 * _PIXELS if gap is None else 0
    if gap is not None:
        places = measured.places(gap)
        if places.upright:
            x0, x1 = min(places.at), max(places.at)
        else:
            y0, y1 = min(places.at), max(places.at)
    phone = layout.phone
    top_left = _Point(max(phone.left + x0 - room, phone.left), y=max(phone.top + y0 - room, phone.top))
    bottom_right = _Point(min(phone.left + x1 + room, phone.right), y=min(phone.top + y1 + room, phone.bottom))
    draw.rounded_rectangle((top_left.x, top_left.y, bottom_right.x, bottom_right.y), 24, outline=_ORANGE, width=9)
    _draw_number(draw, box.idea, _Point(bottom_right.x + 8, y=top_left.y - 8), radius=38, font=_BADGE)


def _draw_number(
    draw: ImageDraw.ImageDraw, number: int, centre: _Point, *, radius: int, font: ImageFont.FreeTypeFont
) -> None:
    draw.circle((centre.x, centre.y), radius, _ORANGE)
    left, top, right, bottom = draw.textbbox((0, 0), str(number), font)
    draw.text((centre.x - (left + right) / 2, centre.y - (top + bottom) / 2), str(number), _BACKGROUND, font)


def _wrapped(says: str, width: int) -> list[str]:
    rows = [""]
    for word in says.split():
        longer = f"{rows[-1]} {word}".strip()
        if _WORDS.getlength(longer) <= width:
            rows[-1] = longer
        else:
            rows.append(word)
    return rows


def _read(described: Path) -> _Sheet:
    sheet = read_answer(described.read_text(encoding="utf-8"), _Sheet)
    ideas = len(sheet.ideas)
    if len(sheet.lines) > len(_LINE_COLOURS) or ideas > _MOST_IDEAS:
        sys.exit("A sheet holds at most five lines and three ideas.")
    if any(box.idea not in range(1, ideas + 1) for box in sheet.boxes):
        sys.exit(f"Every box needs the number of its idea, and there are {ideas} ideas.")
    return sheet


def _draw_pictures(canvas: Image.Image, pictures: Sequence[Image.Image], *, words: _Words, layout: _Layout) -> None:
    draw = ImageDraw.Draw(canvas)
    wide, high, top = layout.wide, layout.high, layout.top
    for column, picture in enumerate(pictures):
        left = _MARGIN + column * (wide + _GAP)
        canvas.paste(picture, (left, top))
        draw.rectangle((left - 3, top - 3, left + wide + 2, top + high + 2), outline=_OUTLINE, width=3)
        if column == 0:
            draw.text((left, _MARGIN + 72), "Today", _INK, _HEADING, anchor="lm")
            continue
        _draw_number(draw, column, _Point(left + 72, y=_MARGIN + 72), radius=72, font=_HEADING)
        for row, said in enumerate(words.of_ideas[column - 1]):
            draw.text((left, layout.words_top + row * _TEXT_LINE), said, _INK, _WORDS)


def _draw_key(draw: ImageDraw.ImageDraw, key: Mapping[str, Sequence[str]], *, top: int) -> None:
    y = top
    for letter, rows in key.items():
        draw.text((_MARGIN, y), letter, _LINE_COLOURS[letter], _WORDS)
        for said in rows:
            draw.text((_MARGIN + _LETTER_ROOM, y), said, _LINE_COLOURS[letter], _WORDS)
            y += _TEXT_LINE
        y += _GAP_IN_KEY


def main(described: Path) -> None:
    sheet = _read(described)
    today = described.parent / sheet.picture
    files = [today, *(described.parent / idea.picture for idea in sheet.ideas)]
    pictures = [Image.open(file).convert("RGB") for file in files]
    layout = _Layout(*pictures[0].size, top=_MARGIN + _HEADING_ROOM + _LETTER_ROOM)
    key = {
        letter: _wrapped(line.says, layout.wide - _LETTER_ROOM)
        for letter, line in zip(_LINE_COLOURS, sheet.lines, strict=False)
    }
    words = _Words(key, [_wrapped(idea.says, layout.wide) for idea in sheet.ideas])
    key_high = sum(len(rows) * _TEXT_LINE + _GAP_IN_KEY for rows in words.key.values())
    words_high = max([key_high, *(len(rows) * _TEXT_LINE for rows in words.of_ideas)])
    across = 2 * _MARGIN + len(pictures) * layout.wide + (len(pictures) - 1) * _GAP

    canvas = Image.new("RGB", (across, layout.words_top + words_high + _MARGIN), _BACKGROUND)
    _draw_pictures(canvas, pictures, words=words, layout=layout)
    draw, measured = ImageDraw.Draw(canvas), _Measured(today)
    _draw_lines(draw, sheet.lines, measured=measured, layout=layout)
    boxes = sheet.boxes
    for box in boxes:
        _draw_box(draw, box, measured=measured, layout=layout)
    _draw_key(draw, words.key, top=layout.words_top)

    drawn = described.with_suffix(".png")
    canvas.save(drawn)
    print(drawn)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
