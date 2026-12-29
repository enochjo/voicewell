import asyncio
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from io import BytesIO

import numpy as np
import numpy.typing as npt
from PIL import Image
from playwright.async_api import Page

__all__ = ["CLOCK_HIGH", "CONTROLS_HIGH", "ways_it_falls_short"]

CLOCK_HIGH = 59
CONTROLS_HIGH = 83
_REST_AT_MOST_PX = 40
_STEP = 150
_PLACES = 6
_HIDDEN_AT_LEAST_TWICE = 2
_FEWEST_ROWS = 5
_LOOKS_AGAIN_AFTER_SECONDS = 1
_FAINTEST = 24
_SPECKS = 2

_LAID_OUT = """() => {
  const page = document.scrollingElement;
  const scrolls = (box) =>
    box !== page && /auto|scroll/.test(getComputedStyle(box).overflowY) && box.scrollHeight > box.clientHeight + 1;
  return {
    wide: innerWidth,
    high: innerHeight,
    ends: page.scrollHeight - innerHeight,
    covers: /viewport-fit=cover/.test(document.querySelector("meta[name=viewport]")?.content),
    boxes: [document.body, ...document.body.querySelectorAll("*")]
      .filter((box) => box.clientWidth >= innerWidth * 0.95 || box.clientHeight >= innerHeight * 0.6)
      .filter(scrolls)
      .map((box) => box.className || box.id || box.localName),
  };
}"""


type _Rows = npt.NDArray[np.int16]


@dataclass(frozen=True)
class _LaidOut:
    wide: int
    high: int
    ends: int
    covers: bool
    boxes: Sequence[str]


@dataclass(frozen=True)
class _Seen:
    at: int
    picture: Image.Image

    def rows(self, top: int, *, high: int) -> _Rows:
        return np.asarray(self.picture.crop((0, top, self.picture.width, top + high)), dtype=np.int16)


async def ways_it_falls_short(page: Page) -> Sequence[str]:
    if not await _looked_over(page):
        return []
    await asyncio.sleep(_LOOKS_AGAIN_AFTER_SECONDS)
    return await _looked_over(page)


async def _looked_over(page: Page) -> Sequence[str]:
    laid_out = _LaidOut(**await page.evaluate(_LAID_OUT))
    short = [f'"{box}" scrolls inside itself, so its words stop short of the edges.' for box in laid_out.boxes]
    if not laid_out.covers:
        short.append("The page doesn't ask for the whole screen: viewport-fit=cover is gone.")
    if laid_out.ends <= 1:
        return short
    async with _held_still(page):
        last = max(0, laid_out.ends - _STEP)
        moves = [
            (await _seen(page, at), await _seen(page, min(at + _STEP, laid_out.ends)))
            for at in sorted({round(last * place / (_PLACES - 1)) for place in range(_PLACES)})
        ]
        end = await _seen(page, laid_out.ends)
    return [*short, *_covered(moves, laid_out), *_ending_wrong(end.picture, laid_out)]


@asynccontextmanager
async def _held_still(page: Page) -> AsyncGenerator[None, None]:
    was = await page.evaluate("scrollY")
    await page.emulate_media(reduced_motion="reduce")
    try:
        yield
    finally:
        await page.emulate_media(reduced_motion="no-preference")
        await _scroll(page, was)


async def _scroll(page: Page, to: float) -> None:
    await page.evaluate("(top) => scrollTo({ top, behavior: 'instant' })", to)


async def _seen(page: Page, at: int) -> _Seen:
    await _scroll(page, at)
    png = await page.screenshot(scale="css", animations="disabled")
    return _Seen(at, Image.open(BytesIO(png)).convert("RGB"))


def _covered(moves: Sequence[tuple[_Seen, _Seen]], laid_out: _LaidOut) -> Sequence[str]:
    controls = laid_out.high - CONTROLS_HIGH
    under_the_clock = [
        (below.rows(0, high=CLOCK_HIGH), above.rows(below.at - above.at, high=CLOCK_HIGH)) for above, below in moves
    ]
    under_the_controls = [
        (above.rows(controls, high=CONTROLS_HIGH), below.rows(controls - (below.at - above.at), high=CONTROLS_HIGH))
        for above, below in moves
    ]
    told = "Something covers what scrolls"
    return [
        *([f"{told} under the clock, in the top {CLOCK_HIGH}px."] if _hides(under_the_clock) else []),
        *([f"{told} under Safari's controls, in the bottom {CONTROLS_HIGH}px."] if _hides(under_the_controls) else []),
    ]


def _hides(places: Sequence[tuple[_Rows, _Rows]]) -> bool:
    drawn = np.array([np.ptp(clear, axis=1).max(axis=1) > _FAINTEST for _, clear in places])
    alike = np.array(
        [(np.abs(there - clear).max(axis=2) > _FAINTEST).sum(axis=1) <= _SPECKS for there, clear in places]
    )
    hidden = (drawn & ~alike).sum(axis=0) >= min(_HIDDEN_AT_LEAST_TWICE, len(places))
    return bool((hidden & ~(drawn & alike).any(axis=0)).sum() >= _FEWEST_ROWS)


def _ending_wrong(end: Image.Image, laid_out: _LaidOut) -> Sequence[str]:
    controls = laid_out.high - CONTROLS_HIGH
    if not _is_blank(end.crop((0, controls, laid_out.wide, laid_out.high))):
        return ["Scrolled to its end, the last words are still behind Safari's controls."]
    if _is_blank(end.crop((0, controls - _REST_AT_MOST_PX, laid_out.wide, controls))):
        return [f"Scrolled to its end, the last words rest more than {_REST_AT_MOST_PX}px above Safari's controls."]
    return []


def _is_blank(part: Image.Image) -> bool:
    shades = [shade for shade, pixels in enumerate(part.convert("L").histogram()) if pixels]
    return shades[-1] - shades[0] <= _FAINTEST
