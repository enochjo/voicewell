import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable, Mapping, Sequence
from contextlib import AsyncExitStack
from functools import partial
from pathlib import Path
from urllib.parse import urlencode

from playwright.async_api import Locator, Page, Request, expect
from playwright.async_api import TimeoutError as NeverShown

from voicewell.faked_voicewell.browser import ENGINES, BrowserPhone, Engine, browser_phone
from voicewell.faked_voicewell.held_phone import SHOWS_WITHIN_SECONDS, NoPhone, NotOnTheScreen
from voicewell.front_desk.faked import FakedVoicewell
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.machine_memory import a_run

_PHONE_MB = 700
_IN_REACH = ":not([inert], [inert] *)"


class _Asked(argparse.Namespace):
    run: Path
    journey: str
    on: Engine


class _Unreadable(Exception):
    pass


def _shown(page: Page, words: str) -> Locator:
    said = page.get_by_text(words).or_(page.get_by_label(words))
    return said.and_(page.locator(_IN_REACH)).filter(visible=True)


async def _sees(page: Page, words: str) -> None:
    try:
        await _shown(page, words).first.wait_for(timeout=SHOWS_WITHIN_SECONDS * 1000)
    except NeverShown as never:
        has = await page.locator("body").aria_snapshot()
        raise NotOnTheScreen(f'Can\'t see "{words}". The page has, folded away or not:\n{has}') from never


async def _loses(page: Page, words: str) -> None:
    await expect(_shown(page, words)).to_have_count(0, timeout=SHOWS_WITHIN_SECONDS * 1000)


class _Journey:
    def __init__(self, asked: _Asked, open_phones: AsyncExitStack[bool | None]) -> None:
        self._address = (asked.run / "address").read_text(encoding="utf-8").strip()
        self._disk = next(asked.run.glob("disk/*/front_desk.sqlite3")).parent
        self._engine = asked.on
        self._open_phones = open_phones
        self._phones: dict[str, BrowserPhone] = {}
        self._copied: dict[str, str] = {}
        self.evidence = asked.run / asked.journey
        self.evidence.mkdir(parents=True, exist_ok=True)

    async def goes(self, step: str) -> str:
        who, does, words = [*step.split(maxsplit=2), "", ""][:3]
        if (who, does) == ("owner", "runs"):
            return self._owner_runs(words)
        done_by = self._done_by(who, await self._phone(who))
        if does not in done_by:
            raise _Unreadable(f'no step is written "{step}"')
        await done_by[does](words)
        return ""

    def _done_by(self, who: str, phone: BrowserPhone) -> Mapping[str, Callable[[str], Awaitable[None]]]:
        async def opens(page: str) -> None:
            await phone.opens(f"{self._address}/faked/as/{who}?{urlencode({'then': page})}")

        async def follows(other: str) -> None:
            if other not in self._copied:
                raise _Unreadable(f"{other} has copied no link yet")
            await opens(self._copied[other].removeprefix(self._address))

        async def confirms(name: str) -> None:
            await phone.page.get_by_role("button", name=name, exact=True).nth(1).tap()

        async def reloads(_: str) -> None:
            await phone.reloads()

        async def pictures(name: str) -> None:
            names = await phone.page.locator("body").aria_snapshot()
            (self.evidence / f"{name}.aria.txt").write_text(names, encoding="utf-8")
            await phone.page.screenshot(path=self.evidence / f"{name}.png", animations="disabled")

        return {
            "opens": opens,
            "follows": follows,
            "taps": phone.taps,
            "confirms": confirms,
            "types": phone.types,
            "sees": partial(_sees, phone.page),
            "loses": partial(_loses, phone.page),
            "reloads": reloads,
            "pictures": pictures,
        }

    async def stuck(self) -> None:
        for name, phone in self._phones.items():
            await phone.page.screenshot(path=self.evidence / f"stuck-{name}.png")

    async def _phone(self, name: str) -> BrowserPhone:
        if name not in self._phones:
            phone = await self._open_phones.enter_async_context(browser_phone(self._engine, dots_per_px=3))

            def hears(request: Request) -> None:
                if request.url.endswith("/faked/copied"):
                    self._copied[name] = request.post_data or ""

            phone.page.on("request", hears)
            self._phones[name] = phone
        return self._phones[name]

    def _owner_runs(self, words: str) -> str:
        async def nothing(_settings: Mapping[str, str]) -> None:
            pass

        return FakedVoicewell(SystemClock(), self._disk, nothing).owner_runs(*words.split())


async def _drives(asked: _Asked, steps: Sequence[str]) -> int:
    clock = SystemClock()
    began = clock.machine_seconds()
    async with AsyncExitStack() as open_phones:
        journey = _Journey(asked, open_phones)
        with (journey.evidence / "steps.txt").open("w", encoding="utf-8") as kept:

            def says(line: str) -> None:
                print(line, file=kept, flush=True)
                print(line, flush=True)

            for step in steps:
                try:
                    answer = await journey.goes(step)
                except (NotOnTheScreen, NeverShown, AssertionError, _Unreadable) as wrong:
                    says(f"{clock.machine_seconds() - began:6.1f} s  FAILED  {step}\n{wrong}")
                    await journey.stuck()
                    return 1
                says(f"{clock.machine_seconds() - began:6.1f} s  done    {step}")
                if answer:
                    says(answer.rstrip())
            says(f"Every step was done. The evidence is in {journey.evidence}.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="verify drive", description="Drives phones through the steps it is given.")
    parser.add_argument("run", type=Path)
    parser.add_argument("journey", help="what to name the folder of evidence")
    parser.add_argument("--on", choices=[*ENGINES], default="chromium", help="the browser engine of every phone")
    asked = parser.parse_args(namespace=_Asked())
    steps = [line.strip() for line in sys.stdin if line.strip() and not line.startswith("#")]
    phones = {step.split()[0] for step in steps if not step.startswith("owner runs ")}
    try:
        with a_run(f"verify drive {asked.journey}", SystemClock(), megabytes=_PHONE_MB * len(phones)):
            sys.exit(asyncio.run(_drives(asked, steps)))
    except NoPhone as told:
        print(told, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
