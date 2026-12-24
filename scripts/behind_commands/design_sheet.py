"""Draws a design sheet: today's Screen with its lines and boxes, beside up to three ideas for it."""

import json
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

# The pictures have 3 pixels to each CSS pixel, which the measurements are in.
PIXELS = 3
# How far apart, in CSS pixels, edges may stand and still be on one line.
ONE_PLACE = 1

MARGIN = 160
GAP = 200
HEADING_ROOM = 260
LETTER_ROOM = 90
TEXT_LINE = 92
BACKGROUND, INK, OUTLINE, ORANGE = "#ffffff", "#111111", "#c4c6cc", "#f58a00"
LINE_COLOURS = {"A": "#d6006e", "B": "#0068e0", "C": "#00824a", "D": "#7a35c9", "E": "#a83a00"}


def _font(size: int, face: int) -> ImageFont.FreeTypeFont:
    # A macOS font that has Korean too.
    return ImageFont.truetype("/System/Library/Fonts/AppleSDGothicNeo.ttc", size, index=face)


HEADING, WORDS, LETTER, BADGE = _font(104, 6), _font(68, 2), _font(60, 6), _font(52, 6)


class Measured:
    """What the picture shows, by id, with every place in the picture's own pixels."""

    def __init__(self, picture: Path) -> None:
        self._things = {thing["id"]: thing for thing in json.loads(picture.with_suffix(".json").read_text())}

    def thing(self, name: str) -> dict[str, float]:
        if name not in self._things:
            sys.exit(f'Nothing called "{name}" was measured in this picture.')
        return {side: self._things[name][side] * PIXELS for side in ("left", "top", "right", "bottom")}

    def places(self, edges: list[str]) -> tuple[bool, list[float]]:
        """Whether the edges, such as "words-3.left", are upright, and where each is."""
        sides = {edge.rpartition(".")[2] for edge in edges}
        upright = sides <= {"left", "right"}
        if len(edges) < 2 or not (upright or sides <= {"top", "bottom"}):
            sys.exit(f"{_listed(edges)} must be two or more edges, all left or right, or all top or bottom.")
        return upright, [self.thing(name)[side] for name, _, side in (edge.rpartition(".") for edge in edges)]


def _listed(edges: list[str]) -> str:
    return " and ".join(edges) or "No edges"


def _draw_lines(
    draw: ImageDraw.ImageDraw, lines: list[Any], measured: Measured, phone: tuple[int, int, int, int]
) -> None:
    left, top, right, bottom = phone
    marks = []
    for (letter, colour), line in zip(LINE_COLOURS.items(), lines, strict=False):
        upright, places = measured.places(line["edges"])
        if max(places) - min(places) > ONE_PLACE * PIXELS:
            stand = ", ".join(
                f"{edge} at {place / PIXELS:g}" for edge, place in zip(line["edges"], places, strict=True)
            )
            sys.exit(f"Line {letter} has no one place to stand: {stand}.")
        marks.append((upright, sum(places) / len(places), letter, colour))
    # Letters stand outside the phone, each moved along where it would touch the last.
    clear = {True: 0.0, False: 0.0}
    for upright, place, letter, colour in sorted(marks):
        at = max(place, clear[upright])
        clear[upright] = at + 56
        if upright:
            draw.line((left + place, top - 14, left + place, bottom), colour, 5)
            draw.text((left + at, top - 24), letter, colour, LETTER, anchor="ms")
        else:
            draw.line((left - 14, top + place, right, top + place), colour, 5)
            draw.text((left - 28, top + at), letter, colour, LETTER, anchor="rm")


def _draw_box(draw: ImageDraw.ImageDraw, box: Any, measured: Measured, phone: tuple[int, int, int, int]) -> None:
    gap = box.get("between")
    around = [measured.thing(name) for name in ([edge.rpartition(".")[0] for edge in gap] if gap else box["around"])]
    x0, y0 = min(thing["left"] for thing in around), min(thing["top"] for thing in around)
    x1, y1 = max(thing["right"] for thing in around), max(thing["bottom"] for thing in around)
    room = 0 if gap else 5 * PIXELS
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
    draw.rounded_rectangle(corners, 24, outline=ORANGE, width=9)
    _draw_number(draw, box["idea"], (corners[2] + 8, corners[1] - 8), 38, BADGE)


def _draw_number(
    draw: ImageDraw.ImageDraw, number: int, centre: tuple[float, float], radius: int, font: ImageFont.FreeTypeFont
) -> None:
    draw.circle(centre, radius, ORANGE)
    # Centred by the figure's own shape, as the font's middle allows for letters that hang lower.
    left, top, right, bottom = draw.textbbox((0, 0), str(number), font)
    draw.text((centre[0] - (left + right) / 2, centre[1] - (top + bottom) / 2), str(number), BACKGROUND, font)


def _wrapped(says: str, width: int) -> list[str]:
    rows = [""]
    for word in says.split():
        longer = f"{rows[-1]} {word}".strip()
        if WORDS.getlength(longer) <= width:
            rows[-1] = longer
        else:
            rows.append(word)
    return rows


def main(described: Path) -> None:
    sheet = json.loads(described.read_text())
    lines, boxes, ideas = sheet["lines"], sheet["boxes"], sheet["ideas"]
    if len(lines) > len(LINE_COLOURS) or len(ideas) > 3:
        sys.exit("A sheet holds at most five lines and three ideas.")
    if any(box["idea"] not in range(1, len(ideas) + 1) for box in boxes):
        sys.exit(f"Every box needs the number of its idea, and there are {len(ideas)} ideas.")

    today = described.parent / sheet["picture"]
    pictures = [Image.open(described.parent / name).convert("RGB") for name in [today, *(i["picture"] for i in ideas)]]
    wide, high = pictures[0].size
    top = MARGIN + HEADING_ROOM + LETTER_ROOM
    key = [(letter, _wrapped(line["says"], wide - 90)) for letter, line in zip(LINE_COLOURS, lines, strict=False)]
    sentences = [_wrapped(idea["says"], wide) for idea in ideas]
    # Each caption in the key has a little space after it.
    key_high = sum(len(rows) * TEXT_LINE + 28 for _, rows in key)
    words_high = max([key_high, *(len(rows) * TEXT_LINE for rows in sentences)])
    words_top = top + high + 80

    size = (2 * MARGIN + len(pictures) * wide + len(ideas) * GAP, words_top + words_high + MARGIN)
    canvas = Image.new("RGB", size, BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    for column, picture in enumerate(pictures):
        left = MARGIN + column * (wide + GAP)
        canvas.paste(picture, (left, top))
        draw.rectangle((left - 3, top - 3, left + wide + 2, top + high + 2), outline=OUTLINE, width=3)
        if column == 0:
            draw.text((left, MARGIN + 72), "Today", INK, HEADING, anchor="lm")
            continue
        _draw_number(draw, column, (left + 72, MARGIN + 72), 72, HEADING)
        for row, words in enumerate(sentences[column - 1]):
            draw.text((left, words_top + row * TEXT_LINE), words, INK, WORDS)

    measured = Measured(today)
    phone = (MARGIN, top, MARGIN + wide, top + high)
    _draw_lines(draw, lines, measured, phone)
    for box in boxes:
        _draw_box(draw, box, measured, phone)
    y = words_top
    for letter, rows in key:
        draw.text((MARGIN, y), letter, LINE_COLOURS[letter], WORDS)
        for words in rows:
            draw.text((MARGIN + 90, y), words, LINE_COLOURS[letter], WORDS)
            y += TEXT_LINE
        y += 28

    drawn = described.with_suffix(".png")
    canvas.save(drawn)
    print(drawn)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
