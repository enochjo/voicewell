import asyncio
import re
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from playwright.async_api import ElementHandle, Error, Locator, Page, Route, async_playwright
from playwright.async_api import TimeoutError as NeverShown

from voicewell.faked_voicewell.filling import Fault, faults_in_filling
from voicewell.faked_voicewell.finger import swipes
from voicewell.faked_voicewell.held_phone import (
    BELOW_THE_TAB,
    CLOCK_HIGH,
    CONTROLS_HIGH,
    HIGH,
    PICTURES,
    SHOWS_WITHIN_SECONDS,
    FromTheTab,
    NoPhone,
    NotOnTheScreen,
)

__all__ = ["ENGINES", "BrowserPhone", "Engine", "browser_phone"]

type Engine = Literal["chromium", "webkit"]
ENGINES: Mapping[Engine, str] = {"chromium": "Android's browser engine", "webkit": "Safari's browser engine"}

_WIDE = 393
_COVERED: Mapping[str, int] = {"top": CLOCK_HIGH, "right": 0, "bottom": CONTROLS_HIGH, "left": 0}

_NO_CLOCK_ON_ITS_SIDE = "@media (orientation: landscape) { :root { --safe-area-top: 0px; } }"
_SAFE_AREA = re.compile(r"env\(\s*safe-area-inset-(top|right|bottom|left)\s*(?:,[^)]*)?\)")

_IN_REACH = ":not([inert], [inert] *)"

_STILL_FRAMES = 20
_HOLDS_STILL = """(frames) => new Promise((still) => {
  const page = document.scrollingElement;
  const moves = (animation) => animation.playState === "running" && animation.effect.getComputedTiming().endTime !== Infinity;
  let [before, since] = ["", 0];
  const look = () => {
    const now = `${scrollY} ${page.scrollHeight}`;
    since = now === before && !document.getAnimations().some(moves) ? since + 1 : 0;
    before = now;
    since < frames ? requestAnimationFrame(look) : still();
  };
  look();
})"""

_FIRST_IN_VIEW_ONCE_STILL = """async (all) => {
  const drawn = () => new Promise(requestAnimationFrame);
  const places = () => all.map((one) => Object.values(one.getBoundingClientRect().toJSON())).join();
  for (let before = null; before !== places(); ) {
    before = places();
    await drawn();
    await drawn();
  }
  const isInView = (one) => {
    const { top, bottom } = one.getBoundingClientRect();
    return bottom > 0 && top < innerHeight;
  };
  return all.find(isInView) ?? null;
}"""
_BELOW_THE_MIDDLE = """(one) => {
  const { top, bottom } = one.getBoundingClientRect();
  return (top + bottom - innerHeight) / 2;
}"""


class DoesNotFillTheScreen(Exception):
    def __init__(self, file: Path, faults: Mapping[Fault, str]) -> None:
        super().__init__("\n  ".join([f"The page doesn't fill the screen in {file}.", *faults.values()]))
        self.faults = frozenset(faults)


class BrowserPhone:
    def __init__(self, page: Page, engine: Engine) -> None:
        self.page = page
        self.kind = engine

    async def opens(self, address: str) -> None:
        await self.page.goto(address)

    async def taps(self, name: str) -> None:
        on = self.page
        named = (
            on.get_by_role("button", name=name, exact=True)
            .or_(on.get_by_role("link", name=name, exact=True))
            .or_(on.get_by_role("textbox", name=name, exact=True))
            .or_(on.get_by_role("switch", name=name, exact=True))
            .or_(on.get_by_role("radio", name=name, exact=True))
        )
        try:
            await (await self._brought_into_view(named)).tap()
        except NeverShown as never:
            raise await self._not_there(name, does="tap") from never

    async def _brought_into_view(self, named: Locator) -> Locator | ElementHandle:
        await named.first.wait_for()
        in_view = await self.page.evaluate_handle(_FIRST_IN_VIEW_ONCE_STILL, await named.element_handles())
        seen = in_view.as_element()
        if seen is None:
            await self.swipes(await named.first.evaluate(_BELOW_THE_MIDDLE))
        return seen or named.first

    async def types(self, words: str) -> None:
        await self._shows(self.page.locator("input:focus"), within=SHOWS_WITHIN_SECONDS, does="type", what=words)
        await self.page.keyboard.type(words)

    async def swipes_down(self) -> None:
        await self.swipes(-HIGH / 2)

    async def swipes(self, by: float) -> None:
        await swipes(self.page, by)

    async def turns(self, way: Literal["on its side", "upright"]) -> None:
        wide, high = (HIGH, _WIDE) if way == "on its side" else (_WIDE, HIGH)
        await self.page.set_viewport_size({"width": wide, "height": high})

    async def scrolls(self, words: str, to: FromTheTab) -> None:
        said = self.page.get_by_text(words).first
        await self._shows(said, within=SHOWS_WITHIN_SECONDS, does="scroll to", what=words)
        tab = self.page.get_by_role("button", name="Menu", exact=True)
        by: float = await said.evaluate(
            """(words, [tab, below]) => {
              const { top, bottom } = tab.getBoundingClientRect();
              return words.getBoundingClientRect().top - (top + bottom) / 2 - below;
            }""",
            [await tab.element_handle(), BELOW_THE_TAB[to]],
        )
        await self.swipes(by)

    async def reloads(self) -> None:
        await self.page.reload()

    async def sees(self, words: str) -> None:
        await self.sees_within(SHOWS_WITHIN_SECONDS, words)

    async def sees_within(self, seconds: float, words: str) -> None:
        await self._shows(self._in_reach(words).first, within=seconds, does="see", what=words)

    async def loses(self, words: str) -> None:
        try:
            await self._in_reach(words).first.wait_for(state="hidden", timeout=SHOWS_WITHIN_SECONDS * 1000)
        except NeverShown as never:
            raise await self._not_there(words, does="lose") from never

    def _in_reach(self, words: str) -> Locator:
        said = self.page.get_by_text(words).or_(self.page.get_by_label(words))
        return said.and_(self.page.locator(_IN_REACH)).filter(visible=True)

    async def pictured(self, file: Path) -> None:
        await self._holds_still()
        faults = await faults_in_filling(self.page)
        await self._holds_still()
        await asyncio.to_thread(_saved, await self.page.screenshot(animations="disabled"), file)
        if faults:
            raise DoesNotFillTheScreen(file, faults)

    async def _holds_still(self) -> None:
        try:
            async with asyncio.timeout(SHOWS_WITHIN_SECONDS):
                await self.page.evaluate(_HOLDS_STILL, _STILL_FRAMES)
        except TimeoutError as restless:
            raise NotOnTheScreen(f"The page never held still for a picture in {SHOWS_WITHIN_SECONDS} s.") from restless

    async def _shows(self, sought: Locator, *, within: float, does: str, what: str) -> None:
        try:
            await sought.wait_for(timeout=within * 1000)
        except NeverShown as never:
            raise await self._not_there(what, does=does) from never

    async def _not_there(self, what: str, *, does: str) -> NotOnTheScreen:
        file = PICTURES / self.kind / "stuck.png"
        await asyncio.to_thread(_saved, await self.page.screenshot(), file)
        has = await self.page.locator("body").aria_snapshot()
        return NotOnTheScreen(f'Can\'t {does} "{what}". The screen is in {file}, and has:\n{has}')


def _saved(picture: bytes, file: Path) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(picture)


@asynccontextmanager
async def browser_phone(engine: Engine, *, dots_per_px: int) -> AsyncGenerator[BrowserPhone, None]:
    async with async_playwright() as playwright:
        try:
            browser = await playwright[engine].launch()
        except Error as failed:
            raise NoPhone(
                f"{ENGINES[engine]} couldn't be started. To install it, run:\n"
                f"  uv run playwright install --with-deps {engine}\n{failed.message}"
            ) from failed
        context = await browser.new_context(
            viewport={"width": _WIDE, "height": HIGH},
            screen={"width": _WIDE, "height": HIGH},
            device_scale_factor=dots_per_px,
            is_mobile=True,
            has_touch=True,
        )
        context.set_default_timeout(SHOWS_WITHIN_SECONDS * 1000)
        if engine == "chromium":
            await context.grant_permissions(["clipboard-read", "clipboard-write"])
        await context.route("**/*.css", _covered)
        try:
            yield BrowserPhone(await context.new_page(), engine)
        finally:
            await browser.close()


async def _covered(route: Route) -> None:
    answer = await route.fetch()
    styles = _SAFE_AREA.sub(lambda inset: f"{_COVERED[inset[1]]}px", await answer.text())
    await route.fulfill(response=answer, body=f"{styles}\n{_NO_CLOCK_ON_ITS_SIDE}")
