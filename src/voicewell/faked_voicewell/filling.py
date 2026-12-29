from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
from typing import Literal

import numpy as np
import numpy.typing as npt
from PIL import Image
from playwright.async_api import Page

from voicewell.faked_voicewell.held_phone import CLOCK_HIGH, CONTROLS_HIGH
from voicewell.shared.wire import read_by_name

__all__ = ["Fault", "faults_in_filling"]

type Fault = Literal[
    "keeps to the safe area",
    "scrolls inside",
    "cut off",
    "covered above",
    "covered below",
    "end hidden",
    "end too high",
]

_REST_AT_MOST_PX = 40
_STEP_AT_LEAST = 150
_FEWEST_ROWS = 5
_FEWEST_EDGES = 2
_MOST_OF_THEM = 0.5
_FAINTEST = 24
_FAINTEST_BUBBLE = 4

_LAID_OUT = """() => {
  const page = document.scrollingElement;
  const named = (box) => box.className || box.id || box.localName;
  const large = [document.body, ...document.body.querySelectorAll("*")].filter(
    (box) => box !== page && (box.clientWidth >= innerWidth * 0.95 || box.clientHeight >= innerHeight * 0.6),
  );
  const holdsMore = (box) => box.scrollHeight > box.clientHeight + 1;
  const flows = (box, how) => how.test(getComputedStyle(box).overflowY);
  const stuck = holdsMore(page) && [page, document.body].some((box) => flows(box, /hidden|clip/));
  return {
    wide: innerWidth,
    high: innerHeight,
    ends: page.scrollHeight - innerHeight,
    covers: /viewport-fit=cover/.test(document.querySelector("meta[name=viewport]")?.content),
    scroll: large.filter((box) => holdsMore(box) && flows(box, /auto|scroll/)).map(named),
    cut: [...(stuck ? ["page"] : []), ...large.filter((box) => holdsMore(box) && flows(box, /hidden|clip/)).map(named)],
  };
}"""


type _Rows = npt.NDArray[np.int16]


@dataclass(frozen=True)
class _LaidOut:
    wide: int
    high: int
    ends: int
    covers: bool
    scroll: tuple[str, ...]
    cut: tuple[str, ...]


@dataclass(frozen=True)
class _Seen:
    at: int
    picture: Image.Image

    def rows(self, top: int, *, high: int) -> _Rows:
        return np.asarray(self.picture.crop((0, top, self.picture.width, top + high)), dtype=np.int16)


async def faults_in_filling(page: Page) -> Mapping[Fault, str]:
    laid_out = read_by_name(await page.evaluate(_LAID_OUT), _LaidOut)
    faults = _wrongly_laid_out(laid_out)
    if laid_out.ends <= 1:
        return faults
    steps = max(1, laid_out.ends // _STEP_AT_LEAST)
    async with _held_still(page):
        seen = [await _seen(page, round(laid_out.ends * step / steps)) for step in range(steps + 1)]
    return {**faults, **_covered(seen, laid_out), **_ending_wrong(seen[-1].picture, laid_out)}


def _wrongly_laid_out(laid_out: _LaidOut) -> Mapping[Fault, str]:
    faults = dict[Fault, str]()
    if not laid_out.covers:
        faults["keeps to the safe area"] = "The page doesn't ask for the whole screen: viewport-fit=cover is gone."
    if laid_out.scroll:
        faults["scrolls inside"] = (
            f"{_quoted(laid_out.scroll)} scrolls inside itself, so its words stop short of the edges."
        )
    if laid_out.cut:
        faults["cut off"] = f"{_quoted(laid_out.cut)} holds more than it shows, and can't be scrolled to the rest."
    return faults


def _quoted(boxes: Sequence[str]) -> str:
    return " in ".join(f'"{box}"' for box in reversed(boxes))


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
    await page.evaluate(
        """(top) => {
          scrollTo({ top, behavior: "instant" });
          return new Promise((drawn) => requestAnimationFrame(() => requestAnimationFrame(drawn)));
        }""",
        to,
    )


async def _seen(page: Page, at: int) -> _Seen:
    await _scroll(page, at)
    png = await page.screenshot(scale="css", animations="disabled")
    return _Seen(at, Image.open(BytesIO(png)).convert("RGB"))


def _covered(seen: Sequence[_Seen], laid_out: _LaidOut) -> Mapping[Fault, str]:
    faults = dict[Fault, str]()
    controls = laid_out.high - CONTROLS_HIGH
    moves = [(above, below, below.at - above.at) for above, below in pairwise(seen)]
    if any(
        _hides(below.rows(0, high=CLOCK_HIGH), clear=above.rows(moved, high=CLOCK_HIGH))
        for above, below, moved in moves
    ):
        faults["covered above"] = f"Something covers what scrolls under the clock, in the top {CLOCK_HIGH}px."
    if any(
        _hides(above.rows(controls, high=CONTROLS_HIGH), clear=below.rows(controls - moved, high=CONTROLS_HIGH))
        for above, below, moved in moves
    ):
        faults["covered below"] = (
            f"Something covers what scrolls under Safari's controls, in the bottom {CONTROLS_HIGH}px."
        )
    return faults


def _hides(there: _Rows, *, clear: _Rows) -> bool:
    edges_there, edges = np.diff(there, axis=1), np.diff(clear, axis=1)
    drawn = np.abs(edges).max(axis=2) > _FAINTEST
    kept = drawn & (np.abs(edges_there - edges).max(axis=2) <= _FAINTEST)
    of, still = drawn.sum(axis=1), kept.sum(axis=1)
    return bool(((of >= _FEWEST_EDGES) & (still < of * _MOST_OF_THEM)).sum() >= _FEWEST_ROWS)


def _ending_wrong(end: Image.Image, laid_out: _LaidOut) -> Mapping[Fault, str]:
    faults = dict[Fault, str]()
    controls = laid_out.high - CONTROLS_HIGH
    if not _is_blank(end.crop((0, controls, laid_out.wide, laid_out.high))):
        faults["end hidden"] = "Scrolled to its end, the last words are still behind Safari's controls."
    elif _is_blank(end.crop((0, controls - _REST_AT_MOST_PX, laid_out.wide, controls))):
        faults["end too high"] = (
            f"Scrolled to its end, the last words rest more than {_REST_AT_MOST_PX}px above Safari's controls."
        )
    return faults


def _is_blank(part: Image.Image) -> bool:
    shades = [shade for shade, pixels in enumerate(part.convert("L").histogram()) if pixels]
    return shades[-1] - shades[0] <= _FAINTEST_BUBBLE
