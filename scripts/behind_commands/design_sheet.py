import json
import sys
from pathlib import Path
from typing import TypedDict, final

from PIL import Image, ImageDraw, ImageFont

_PIXELS = 3
_ONE_PLACE = 1

_MARGIN = 160
_GAP = 200
_HEADING_ROOM = 260
_LETTER_ROOM = 90
_TEXT_LINE = 92
_BACKGROUND, _INK, _OUTLINE, _ORANGE = "#ffffff", "#111111", "#c4c6cc", "#f58a00"
_LINE_COLOURS = {"A": "#d6006e", "B": "#0068e0", "C": "#00824a", "D": "#7a35c9", "E": "#a83a00"}


def _font(size: int, *, face: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype("/System/Library/Fonts/AppleSDGothicNeo.ttc", size, index=face)


_HEADING, _WORDS, _LETTER, _BADGE = _font(104, face=6), _font(68, face=2), _font(60, face=6), _font(52, face=6)


class _Line(TypedDict):
    edges: list[str]
    says: str


@final
class _Around(TypedDict):
    idea: int
    around: list[str]


@final
class _Between(TypedDict):
    idea: int
    between: list[str]


class _Idea(TypedDict):
    picture: str
    says: str


class _Sheet(TypedDict):
    picture: str
    lines: list[_Line]
    boxes: list[_Around | _Between]
    ideas: list[_Idea]


class _Measured:
    def __init__(self, picture: Path) -> None:
        self._things = {thing["id"]: thing for thing in json.loads(picture.with_suffix(".json").read_text())}

    def thing(self, name: str) -> dict[str, float]:
        if name not in self._things:
            sys.exit(f'Nothing called "{name}" was measured in this picture.')
        return {side: self._things[name][side] * _PIXELS for side in ("left", "top", "right", "bottom")}

    def places(self, edges: list[str]) -> tuple[bool, list[float]]:
        sides = {edge.rpartition(".")[2] for edge in edges}
        upright = sides <= {"left", "right"}
        if len(edges) < 2 or not (upright or sides <= {"top", "bottom"}):
            sys.exit(f"{_listed(edges)} must be two or more edges, all left or right, or all top or bottom.")
        return upright, [self.thing(name)[side] for name, _, side in (edge.rpartition(".") for edge in edges)]


def _listed(edges: list[str]) -> str:
    return " and ".join(edges) or "No edges"


def _draw_lines(
    draw: ImageDraw.ImageDraw, lines: list[_Line], measured: _Measured, phone: tuple[int, int, int, int]
) -> None:
    left, top, right, bottom = phone
    marks = []
    for (letter, colour), line in zip(_LINE_COLOURS.items(), lines, strict=False):
        upright, places = measured.places(line["edges"])
        if max(places) - min(places) > _ONE_PLACE * _PIXELS:
            stand = ", ".join(
                f"{edge} at {place / _PIXELS:g}" for edge, place in zip(line["edges"], places, strict=True)
            )
            sys.exit(f"Line {letter} has no one place to stand: {stand}.")
        marks.append((upright, sum(places) / len(places), letter, colour))
    clear = {True: 0.0, False: 0.0}
    for upright, place, letter, colour in sorted(marks):
        at = max(place, clear[upright])
        clear[upright] = at + 56
        if upright:
            draw.line((left + place, top - 14, left + place, bottom), colour, 5)
            draw.text((left + at, top - 24), letter, colour, _LETTER, anchor="ms")
        else:
            draw.line((left - 14, top + place, right, top + place), colour, 5)
            draw.text((left - 28, top + at), letter, colour, _LETTER, anchor="rm")


def _draw_box(
    draw: ImageDraw.ImageDraw, box: _Around | _Between, measured: _Measured, phone: tuple[int, int, int, int]
) -> None:
    if "between" in box:
        gap = box["between"]
        names = [edge.rpartition(".")[0] for edge in gap]
    else:
        gap, names = [], box["around"]
    around = [measured.thing(name) for name in names]
    x0, y0 = min(thing["left"] for thing in around), min(thing["top"] for thing in around)
    x1, y1 = max(thing["right"] for thing in around), max(thing["bottom"] for thing in around)
    room = 0 if gap else 5 * _PIXELS
    if gap:
        upright, places = measured.places(gap)
        if upright:
            x0, x1 = min(places), max(places)
        else:
            y0, y1 = min(places), max(places)
    left, top, right, bottom = phone
    corners = (
        max(left + x0 - room, left),
        max(top + y0 - room, top),
        min(left + x1 + room, right),
        min(top + y1 + room, bottom),
    )
    draw.rounded_rectangle(corners, 24, outline=_ORANGE, width=9)
    _draw_number(draw, box["idea"], (corners[2] + 8, corners[1] - 8), radius=38, font=_BADGE)


def _draw_number(
    draw: ImageDraw.ImageDraw, number: int, centre: tuple[float, float], *, radius: int, font: ImageFont.FreeTypeFont
) -> None:
    draw.circle(centre, radius, _ORANGE)
    left, top, right, bottom = draw.textbbox((0, 0), str(number), font)
    draw.text((centre[0] - (left + right) / 2, centre[1] - (top + bottom) / 2), str(number), _BACKGROUND, font)


def _wrapped(says: str, width: int) -> list[str]:
    rows = [""]
    for word in says.split():
        longer = f"{rows[-1]} {word}".strip()
        if _WORDS.getlength(longer) <= width:
            rows[-1] = longer
        else:
            rows.append(word)
    return rows


def main(described: Path) -> None:
    sheet: _Sheet = json.loads(described.read_text())
    lines, boxes, ideas = sheet["lines"], sheet["boxes"], sheet["ideas"]
    if len(lines) > len(_LINE_COLOURS) or len(ideas) > 3:
        sys.exit("A sheet holds at most five lines and three ideas.")
    if any(box["idea"] not in range(1, len(ideas) + 1) for box in boxes):
        sys.exit(f"Every box needs the number of its idea, and there are {len(ideas)} ideas.")

    today = described.parent / sheet["picture"]
    files = [today, *(described.parent / idea["picture"] for idea in ideas)]
    pictures = [Image.open(file).convert("RGB") for file in files]
    wide, high = pictures[0].size
    top = _MARGIN + _HEADING_ROOM + _LETTER_ROOM
    key = [(letter, _wrapped(line["says"], wide - 90)) for letter, line in zip(_LINE_COLOURS, lines, strict=False)]
    sentences = [_wrapped(idea["says"], wide) for idea in ideas]
    key_high = sum(len(rows) * _TEXT_LINE + 28 for _, rows in key)
    words_high = max([key_high, *(len(rows) * _TEXT_LINE for rows in sentences)])
    words_top = top + high + 80

    size = (2 * _MARGIN + len(pictures) * wide + len(ideas) * _GAP, words_top + words_high + _MARGIN)
    canvas = Image.new("RGB", size, _BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    for column, picture in enumerate(pictures):
        left = _MARGIN + column * (wide + _GAP)
        canvas.paste(picture, (left, top))
        draw.rectangle((left - 3, top - 3, left + wide + 2, top + high + 2), outline=_OUTLINE, width=3)
        if column == 0:
            draw.text((left, _MARGIN + 72), "Today", _INK, _HEADING, anchor="lm")
            continue
        _draw_number(draw, column, (left + 72, _MARGIN + 72), radius=72, font=_HEADING)
        for row, words in enumerate(sentences[column - 1]):
            draw.text((left, words_top + row * _TEXT_LINE), words, _INK, _WORDS)

    measured = _Measured(today)
    phone = (_MARGIN, top, _MARGIN + wide, top + high)
    _draw_lines(draw, lines, measured, phone)
    for box in boxes:
        _draw_box(draw, box, measured, phone)
    y = words_top
    for letter, rows in key:
        draw.text((_MARGIN, y), letter, _LINE_COLOURS[letter], _WORDS)
        for words in rows:
            draw.text((_MARGIN + 90, y), words, _LINE_COLOURS[letter], _WORDS)
            y += _TEXT_LINE
        y += 28

    drawn = described.with_suffix(".png")
    canvas.save(drawn)
    print(drawn)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
