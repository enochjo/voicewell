import asyncio
import re
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from playwright.async_api import Error, Locator, Page, Route, async_playwright
from playwright.async_api import TimeoutError as NeverShown

from voicewell.faked_voicewell.filling import CLOCK_HIGH, CONTROLS_HIGH, ways_it_falls_short
from voicewell.faked_voicewell.held_phone import PICTURES, SHOWS_WITHIN_SECONDS, FromTheTab, NoPhone, NotOnTheScreen

__all__ = ["ENGINES", "BrowserPhone", "Engine", "browser_phone"]

type Engine = Literal["chromium", "webkit"]
ENGINES: Mapping[Engine, str] = {"chromium": "Android's browser engine", "webkit": "Safari's browser engine"}

_WIDE, _HIGH = 393, 852
_COVERED: Mapping[str, int] = {"top": CLOCK_HIGH, "right": 0, "bottom": CONTROLS_HIGH, "left": 0}
_BELOW_THE_TAB: Mapping[FromTheTab, int] = {"far-from": 260, "near": 100, "beside": 0}

_SAFE_AREA = re.compile(r"env\(\s*safe-area-inset-(top|right|bottom|left)\s*(?:,[^)]*)?\)")


class DoesNotFillTheScreen(Exception):
    pass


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
        )
        try:
            await named.first.tap()
        except NeverShown as never:
            raise await self._not_there(name, does="tap") from never

    async def types(self, words: str) -> None:
        await self._shows(self.page.locator("input:focus"), within=SHOWS_WITHIN_SECONDS, does="type", what=words)
        await self.page.keyboard.type(words)

    async def swipes_down(self) -> None:
        await self.page.evaluate("scrollBy(0, -innerHeight / 2)")

    async def scrolls(self, words: str, to: FromTheTab) -> None:
        said = self.page.get_by_text(words).first
        await self._shows(said, within=SHOWS_WITHIN_SECONDS, does="scroll to", what=words)
        tab = self.page.get_by_role("button", name="Menu", exact=True)
        await said.evaluate(
            """(words, [tab, below]) => {
              const { top, bottom } = tab.getBoundingClientRect();
              scrollBy({ top: words.getBoundingClientRect().top - (top + bottom) / 2 - below, behavior: "instant" });
            }""",
            [await tab.element_handle(), _BELOW_THE_TAB[to]],
        )

    async def reloads(self) -> None:
        await self.page.reload()

    async def sees(self, words: str) -> None:
        await self.sees_within(SHOWS_WITHIN_SECONDS, words)

    async def sees_within(self, seconds: float, words: str) -> None:
        shown = self.page.get_by_text(words).or_(self.page.get_by_label(words))
        await self._shows(shown.first, within=seconds, does="see", what=words)

    async def pictured(self, file: Path) -> None:
        short = await ways_it_falls_short(self.page)
        before, now = b"", await self.page.screenshot()
        async with asyncio.timeout(SHOWS_WITHIN_SECONDS):
            while now != before:
                before, now = now, await self.page.screenshot(animations="disabled")
        await asyncio.to_thread(_saved, now, file)
        if short:
            raise DoesNotFillTheScreen("\n  ".join([f"The page doesn't fill the screen in {file}.", *short]))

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
async def browser_phone(engine: Engine) -> AsyncGenerator[BrowserPhone, None]:
    async with async_playwright() as playwright:
        try:
            browser = await playwright[engine].launch()
        except Error as failed:
            raise NoPhone(
                f"{ENGINES[engine]} couldn't be started. To install it, run:\n"
                f"  uv run playwright install --with-deps {engine}\n{failed.message}"
            ) from failed
        context = await browser.new_context(
            viewport={"width": _WIDE, "height": _HIGH},
            screen={"width": _WIDE, "height": _HIGH},
            device_scale_factor=3,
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
    await route.fulfill(response=answer, body=styles)
