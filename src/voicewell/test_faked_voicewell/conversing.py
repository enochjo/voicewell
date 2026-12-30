import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import asynccontextmanager
from dataclasses import dataclass
from itertools import pairwise
from typing import Protocol
from urllib.parse import urlsplit

from playwright.async_api import Locator, WebSocketRoute

from voicewell.faked_voicewell.browser import BrowserPhone
from voicewell.faked_voicewell.held_phone import CONTROLS_HIGH, HIGH
from voicewell.faked_voicewell.moments import GROUP, opens
from voicewell.faked_voicewell.served import served
from voicewell.session.ids import TurnId, VoiceNumber
from voicewell.session.messages import TEXT_PATH, Bubble, BubbleGone, CaughtUp, SaidBy, ToPhone
from voicewell.shared.wire import written

_STILL_SECONDS = 0.5
A_WORD_SECONDS = 0.4
_SCREENS_PER_SECOND = 60
_FEWEST_FRAMES = 4
ROUNDED_PX = 2
_LINE_PX = 20
_CONTROLS_TOP = HIGH - CONTROLS_HIGH
LAST, NEXT = 19, 20
_SAYS_MORE = (
    "It says a little more than fits on one line.",
    "Everything the grandmother remembered turned out to belong to somebody else.",
    "Nobody had ever corrected her, and she never asked why.",
)
_WATCHES = """() => {
  const numbers = new WeakMap();
  let [frames, voicewells, before, moved] = [[], 0, "", 0];
  const numbered = (bubble) => {
    const circle = bubble.parentElement.querySelector('[data-part^="circle "]');
    return circle === null ? --voicewells : Number(circle.dataset.part.split(" ")[1]);
  };
  const draws = (at) => {
    requestAnimationFrame(draws);
    const bubbles = [...document.querySelectorAll(".below-invitation .bubble")];
    for (const bubble of bubbles) {
      numbers.has(bubble) || numbers.set(bubble, numbered(bubble));
    }
    const seen = new IntersectionObserver((entries) => {
      seen.disconnect();
      const drawnFirst = new Map(entries.toReversed().map((entry) => [entry.target, entry.boundingClientRect]));
      const places = [...drawnFirst].map(([bubble, { top, bottom }]) => [numbers.get(bubble), top, bottom]);
      const now = JSON.stringify(places);
      [before, moved] = now === before ? [before, moved] : [now, at];
      frames.push([at, places]);
    });
    bubbles.forEach((bubble) => seen.observe(bubble));
  };
  requestAnimationFrame(draws);
  window.startsWatching = () => {
    frames = frames.slice(-1);
  };
  window.watchedUntilStill = async (still) => {
    const from = performance.now();
    while (performance.now() - Math.max(from, moved) < still) {
      await new Promise(requestAnimationFrame);
    }
    return frames;
  };
}"""


@dataclass(frozen=True)
class _Place:
    top: float
    bottom: float

    @property
    def high(self) -> float:
        return self.bottom - self.top


@dataclass(frozen=True)
class Frame:
    at: float
    bubbles: Mapping[int, _Place]

    @property
    def newest(self) -> _Place:
        return self.bubbles[max(self.bubbles)]


type Watched = Sequence[Frame]


class Conversation:
    def __init__(self, phone: BrowserPhone) -> None:
        self.phone = phone
        self._said: dict[TurnId, Bubble] = {}
        self._session: WebSocketRoute
        self._caught_up = asyncio.Event()

    def connects(self, session: WebSocketRoute) -> None:
        self._session = session
        served = session.connect_to_server()

        def passed_on(message: str | bytes) -> None:
            is_caught_up = message == written(CaughtUp())
            for bubble in self._said.values() if is_caught_up else ():
                session.send(written(bubble))
                session.send(written(_voice_of(bubble)))
            session.send(message)
            if is_caught_up:
                self._caught_up.set()

        served.on_message(passed_on)

    def is_told(self, message: ToPhone) -> None:
        self._keeps(message)
        self._session.send(written(message))

    def _keeps(self, message: ToPhone) -> None:
        if isinstance(message, Bubble):
            self._said[message.id] = message
        if isinstance(message, BubbleGone):
            self._said.pop(message.id, None)

    async def reconnects(self, *, meanwhile: Sequence[ToPhone]) -> None:
        self._caught_up.clear()
        await self._session.close()
        for message in meanwhile:
            self._keeps(message)
        await self._caught_up.wait()
        await self.phone.sees("This is Bubble")

    async def watched(self, told: Sequence[ToPhone], *, every: float) -> Watched:
        page = self.phone.page
        await page.evaluate("startsWatching()")
        for message in told:
            self.is_told(message)
            await asyncio.sleep(every)
        frames = await page.evaluate("(still) => watchedUntilStill(still)", _STILL_SECONDS * 1000)
        return [
            Frame(at / 1000, {number: _Place(top, bottom) for number, top, bottom in bubbles})
            for at, bubbles in sorted(frames)
        ]

    async def watched_in_turn(self, said: Mapping[str, ToPhone]) -> dict[str, Watched]:
        return {name: await self.watched([message], every=0) for name, message in said.items()}


def says(number: int, *, more: int) -> Bubble:
    return Bubble(TurnId(number), " ".join((f"This is Bubble {number}.", *_SAYS_MORE[:more])), None, "written")


def _voice_of(bubble: Bubble) -> SaidBy:
    return SaidBy(VoiceNumber(bubble.id % 2), (bubble.id,))


@asynccontextmanager
async def conversing(phone: BrowserPhone, *, already: int) -> AsyncGenerator[Conversation, None]:
    conversation = Conversation(phone)
    await phone.page.route_web_socket(lambda address: urlsplit(address).path.endswith(TEXT_PATH), conversation.connects)
    async with served(0, []) as voicewell:
        host = voicewell.someone("host")
        await host.signs_in()
        started = await host.starts(await host.makes(GROUP))
        await opens(voicewell, phone, f"/#key={started.guest_key}")
        await phone.taps("Join session")
        await phone.sees("Listening.")
        for number in range(already):
            conversation.is_told(says(number, more=0))
            conversation.is_told(_voice_of(says(number, more=0)))
        if already > 0:
            await phone.sees(says(already - 1, more=0).caption)
        await phone.page.evaluate(_WATCHES)
        await conversation.watched([], every=0)
        yield conversation


def latest_on(conversation: Conversation) -> Locator:
    return conversation.phone.page.get_by_role("button", name="Latest", exact=True)


def hidden_px(watched: Watched) -> float:
    hidden = 0.0
    for frame in watched:
        earlier = [one for one in watched if one.at <= frame.at - A_WORD_SECONDS] or watched[:1]
        for number, was in earlier[-1].bubbles.items():
            if number in frame.bubbles:
                place = frame.bubbles[number]
                hidden = max(hidden, place.top + min(place.high, was.high) - _CONTROLS_TOP)
    return round(hidden, 1)


def jumped_px(watched: Watched) -> float:
    jumped = 0.0
    for number in watched[-1].bubbles:
        each = [(frame.at, frame.bubbles[number]) for frame in watched if number in frame.bubbles]
        way = max(place.top for _, place in each) - min(place.top for _, place in each)
        for (before, was), (after, now) in pairwise(each):
            moved = abs(now.top - was.top)
            glides = way * (after - before) * _SCREENS_PER_SECOND / _FEWEST_FRAMES + ROUNDED_PX
            if moved > glides and max(was.bottom, now.bottom) > 0:
                jumped = max(jumped, moved)
    return round(jumped, 1)


def strayed_px(watched: Watched, numbers: AbstractSet[int]) -> float:
    strayed = [
        abs(frame.bubbles[number].top - watched[0].bubbles[number].top) for frame in watched for number in numbers
    ]
    return round(max(strayed), 1)


def bubbles_in_view(frame: Frame) -> set[int]:
    return {number for number, place in frame.bubbles.items() if place.bottom > 0 and place.top < _CONTROLS_TOP}


def grew(watched: Watched, number: int) -> int:
    now = watched[-1].bubbles[number]
    by = now.high - watched[0].bubbles.get(number, now).high
    return round(by / abs(by)) if abs(by) >= _LINE_PX else 0


def over(most: float, measured: Callable[[Watched], float], watched: Mapping[str, Watched]) -> dict[str, float]:
    return {name: px for name, one in watched.items() if (px := measured(one)) > most}


type Follows = Callable[[Conversation], Awaitable[Mapping[str, Watched]]]


class Followed(Protocol):
    def __call__(self, follows: Follows, *, already: int = NEXT) -> Mapping[str, Watched]: ...
