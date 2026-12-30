import asyncio
import re
from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping, MutableMapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from types import MappingProxyType
from urllib.parse import quote, urlsplit

import pytest
from playwright.async_api import WebSocketRoute
from results import COULDNT_RUN

from voicewell.faked_voicewell.browser import ENGINES, BrowserPhone, DoesNotFillTheScreen, Engine, browser_phone
from voicewell.faked_voicewell.filling import Fault
from voicewell.faked_voicewell.held_phone import CONTROLS_HIGH, HIGH, FromTheTab, NoPhone
from voicewell.faked_voicewell.moments import GROUP, MOMENTS, Scrolled, opens, pictured
from voicewell.faked_voicewell.served import served
from voicewell.faked_voicewell.sessions import SESSIONS, played
from voicewell.session.ids import TurnId, VoiceNumber
from voicewell.session.messages import TEXT_PATH, Bubble, BubbleGone, SaidBy, ToPhone
from voicewell.shared.wire import written

MEMORY_MB = 5000
_CIRCLE_MOVES_PX = 14
_LONG_PAGE = (
    '<!doctype html><meta name="viewport" content="width=device-width, viewport-fit=cover">'
    "<style>body { margin: 0; padding: 80px 20px 100px }</style>"
    f"<main>{'<p>Good morning everyone, shall we start?</p>' * 40}</main>"
)
_NEARS_ITS_END = """<script>
  const page = document.scrollingElement;
  const looks = () =>
    page.classList.toggle("nears-its-end", page.scrollHeight - innerHeight - page.scrollTop < 200);
  addEventListener("scroll", looks);
  looks();
</script>"""
_PINNED = "body::after { content: ''; position: fixed; left: 0; right: 0;"
_STOPS_SHORT = MappingProxyType(
    {
        "nothing": "",
        "strip below": f"{_PINNED} bottom: 0; height: 83px; background: white }}",
        "fade below": f"{_PINNED} bottom: 0; height: 83px; background: linear-gradient(#fff0, #fff) }}",
        "strip above": f"{_PINNED} top: 0; height: 59px; background: white }}",
        "tall strip above": f"{_PINNED} top: 0; height: 143px; background: white }}",
        "strip above that goes near the end": f"html:not(.nears-its-end) {_PINNED} top: 0; height: 59px; background: white }}",
        "strip below that comes near the end": f".nears-its-end {_PINNED} bottom: 0; height: 143px; background: white }}",
        "scrolling body": "html { height: 100%; overflow: hidden } body { box-sizing: border-box; height: 100%; overflow-y: auto }",
        "scrolling box": "html, body { box-sizing: border-box; height: 100%; overflow: hidden } main { height: 600px; overflow-y: auto }",
        "cut page": "html { overflow: hidden }",
        "cut box": "main { height: 600px; overflow: hidden }",
        "end hidden": "body { padding-bottom: 0 }",
        "end too high": "body { padding-bottom: 200px }",
    }
)

_STILL_SECONDS = 0.5
_A_WORD_SECONDS = 0.4
_SCREENS_PER_SECOND = 60
_FEWEST_FRAMES = 4
_ROUNDED_PX = 2
_LINE_PX = 20
_SMALL_SWIPE_PX = 40
_CONTROLS_TOP = HIGH - CONTROLS_HIGH
_EARLY, _IN_VIEW, _LAST, _NEXT = 3, 17, 19, 20
_SAYS_MORE = (
    "It says a little more than fits on one line.",
    "Everything the grandmother remembered turned out to belong to somebody else.",
    "Nobody had ever corrected her, and she never asked why.",
)
_BROWSER_SCROLLS_UP = """() => {
  const was = scrollY;
  scrollBy({ top: -innerHeight / 2, behavior: "instant" });
  return was - scrollY;
}"""
_WATCHES = """() => {
  const numbers = new WeakMap();
  let [frames, shown, before, moved] = [[], 0, "", 0];
  const draws = (at) => {
    requestAnimationFrame(draws);
    const bubbles = [...document.querySelectorAll(".feed .bubble")];
    for (const bubble of bubbles) {
      numbers.has(bubble) || numbers.set(bubble, shown++);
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


@pytest.fixture(scope="session", params=ENGINES)
def engine(request: pytest.FixtureRequest) -> Engine:
    named: Engine = request.param
    return named


def shown_on[Done](engine: Engine, does: Callable[[BrowserPhone], Awaitable[Done]]) -> Done:
    async def done() -> Done:
        async with browser_phone(engine, dots_per_px=3) as phone:
            return await does(phone)

    try:
        return asyncio.run(done())
    except NoPhone as told:
        pytest.exit(str(told), returncode=COULDNT_RUN)


def test_every_moment_opens_and_fills_the_screen(engine: Engine) -> None:
    async def opened(moment: str) -> None:
        async with browser_phone(engine, dots_per_px=3) as phone:
            await pictured(moment, phone, taps=[], scrolled=[])

    async def all_at_once(_: BrowserPhone) -> list[BaseException | None]:
        return await asyncio.gather(*(opened(moment) for moment in MOMENTS), return_exceptions=True)

    went = shown_on(engine, all_at_once)

    assert {moment: wrong for moment, wrong in zip(MOMENTS, went, strict=True) if wrong is not None} == {}


def test_github_offers_the_owner_exactly_the_moments_and_sessions_there_are() -> None:
    offers = Path(".github/workflows/iphone.yml").read_text(encoding="utf-8").partition("options:\n")[2]

    assert re.findall(r"^ +- (.+)$", offers.partition("\n\n")[0], re.MULTILINE) == ["all", *MOMENTS, *SESSIONS]


def test_a_page_that_stops_short_of_the_screens_edges_is_refused(engine: Engine, tmp_path: Path) -> None:
    async def refused(phone: BrowserPhone) -> dict[str, frozenset[Fault]]:
        faults = {}
        for name, breaks in _STOPS_SHORT.items():
            await phone.opens(f"data:text/html,{quote(f'{_LONG_PAGE}<style>{breaks}</style>{_NEARS_ITS_END}')}")
            try:
                await phone.pictured(tmp_path / f"{name}.png")
            except DoesNotFillTheScreen as short:
                faults[name] = short.faults
        return faults

    assert shown_on(engine, refused) == {
        "strip below": {"covered below"},
        "fade below": {"covered below"},
        "strip above": {"covered above"},
        "tall strip above": {"covered above"},
        "strip above that goes near the end": {"covered above"},
        "strip below that comes near the end": {"covered below", "end too high"},
        "scrolling body": {"scrolls inside"},
        "scrolling box": {"scrolls inside"},
        "cut page": {"cut off"},
        "cut box": {"cut off"},
        "end hidden": {"end hidden"},
        "end too high": {"end too high"},
    }


def test_the_lists_of_languages_and_groups_open(engine: Engine) -> None:
    async def listed(phone: BrowserPhone) -> list[set[str]]:
        opened = [
            await pictured("More Groups than fit", phone, taps=[], scrolled=[]),
            await pictured("Start", phone, taps=["English"], scrolled=[]),
            await pictured("You're invited", phone, taps=["English"], scrolled=[]),
        ]
        return [{thing["says"] for thing in one.shown.things} for (one,) in opened]

    groups, languages, guests_languages = shown_on(engine, listed)

    assert groups >= {"Family", "Work", "Neighbours", "Choir"}
    assert languages >= {"한국어", "Español"}
    assert guests_languages >= {"한국어", "Español"}


def test_a_host_whose_phone_refuses_storage_holds_a_whole_session_with_a_guest(engine: Engine) -> None:
    session = shown_on(engine, lambda phone: played("A whole session as its Host", phone))

    signed_in, naming, inviting, talking, menu, receipt, reading_back = session.screens.values()
    assert "Start a session" in signed_in
    assert "Create" in naming
    assert "Copy link" in inviting
    assert "We're here." in talking
    assert "End session" in menu
    assert "receipt" in receipt
    assert "Good morning." in reading_back
    assert session.other_phone.captions == ("[kor_Hang] GOOD MORNING.", "[kor_Hang] WE'RE HERE.")
    assert session.other_phone.screen.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)


def test_a_guest_gets_past_a_refused_mic_a_lost_session_and_a_blocked_google(engine: Engine) -> None:
    session = shown_on(engine, lambda phone: played("A whole session as a Guest", phone))

    invited, mic_refused, talking, connection_lost, ended, google_blocked, start = session.screens.values()
    assert "Book club" in invited
    assert "isn't allowed to use the mic" in mic_refused
    assert "Good morning." in talking
    assert "Connection lost" in connection_lost
    assert "has ended" in ended
    assert "couldn't load" in google_blocked
    assert "Start a session" in start
    assert "[kor_Hang] GOOD MORNING." in session.other_phone.captions
    assert session.other_phone.screen.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)


def test_beside_the_menus_tab_a_named_and_an_unnamed_voices_circle_move_alike_and_words_keep_their_lines(
    engine: Engine,
) -> None:
    messages = ("Although the translation", "Wonderful, because", "That silence")
    places: tuple[FromTheTab, ...] = ("far-from", "near", "beside")
    scrolled = [Scrolled(place, message) for message in messages for place in places]
    pictures = shown_on(engine, lambda phone: pictured("Long session", phone, taps=[], scrolled=scrolled))

    lines: dict[str, list[list[float]]] = {message: [] for message in messages}
    circles: dict[str, list[float]] = {message: [] for message in messages[:2]}
    for to, picture in zip(scrolled, pictures, strict=True):
        message, shown = to.words, picture.shown
        words = next(one for one in shown.things if one["kind"] == "words" and one["says"].startswith(message))
        tab = next(thing for thing in shown.things if thing["says"] == "Menu")
        least, most = {"far-from": (200, 320), "near": (60, 140), "beside": (-20, 20)}[to.place]
        assert least <= words["top"] - (tab["top"] + tab["bottom"]) / 2 <= most
        assert min(words["lines"]) > 0
        lines[message].append(words["lines"])
        if message in circles:
            above = [one for one in shown.things if one["says"].startswith("Name ") and one["top"] < words["top"]]
            circles[message].append(max(above, key=lambda one: one["top"])["left"])
    for far, near, beside in lines.values():
        assert far == near == beside
    for rests, partly_drawn_in, drawn_in in circles.values():
        assert rests > partly_drawn_in > drawn_in
        assert round(rests - drawn_in) == _CIRCLE_MOVES_PX


@dataclass(frozen=True)
class _Place:
    top: float
    bottom: float

    @property
    def high(self) -> float:
        return self.bottom - self.top


@dataclass(frozen=True)
class _Frame:
    at: float
    bubbles: Mapping[int, _Place]

    @property
    def newest(self) -> _Place:
        return self.bubbles[max(self.bubbles)]


type _Watched = Sequence[_Frame]


class _Conversation:
    def __init__(self, phone: BrowserPhone, session: WebSocketRoute) -> None:
        self.phone = phone
        self._session = session

    def is_told(self, message: ToPhone) -> None:
        self._session.send(written(message))

    async def watched(self, told: Sequence[ToPhone], *, every: float) -> _Watched:
        page = self.phone.page
        await page.evaluate("startsWatching()")
        for message in told:
            self.is_told(message)
            await asyncio.sleep(every)
        frames = await page.evaluate("(still) => watchedUntilStill(still)", _STILL_SECONDS * 1000)
        return [
            _Frame(at / 1000, {number: _Place(top, bottom) for number, top, bottom in bubbles})
            for at, bubbles in sorted(frames)
        ]

    async def watched_in_turn(self, said: Mapping[str, Bubble]) -> dict[str, _Watched]:
        return {name: await self.watched([bubble], every=0) for name, bubble in said.items()}


def _says(number: int, *, more: int) -> Bubble:
    return Bubble(TurnId(number), " ".join((f"This is Bubble {number}.", *_SAYS_MORE[:more])), None, "written")


@asynccontextmanager
async def _conversing(phone: BrowserPhone) -> AsyncGenerator[_Conversation, None]:
    sessions: list[WebSocketRoute] = []

    def connected(session: WebSocketRoute) -> None:
        session.connect_to_server()
        sessions.append(session)

    await phone.page.route_web_socket(lambda address: urlsplit(address).path.endswith(TEXT_PATH), connected)
    async with served(0, []) as voicewell:
        host = voicewell.someone("host")
        await host.signs_in()
        started = await host.starts(await host.makes(GROUP))
        await opens(voicewell, phone, f"/#key={started.guest_key}")
        await phone.taps("Join session")
        await phone.sees("Listening.")
        conversation = _Conversation(phone, sessions[-1])
        for number in range(_NEXT):
            conversation.is_told(_says(number, more=0))
            conversation.is_told(SaidBy(VoiceNumber(number % 2), (TurnId(number),)))
        await phone.sees(_says(_LAST, more=0).caption)
        await phone.page.evaluate(_WATCHES)
        await conversation.watched([], every=0)
        yield conversation


def _hidden_px(watched: _Watched) -> float:
    hidden = 0.0
    for frame in watched:
        earlier = [one for one in watched if one.at <= frame.at - _A_WORD_SECONDS] or watched[:1]
        for number, was in earlier[-1].bubbles.items():
            if number in frame.bubbles:
                place = frame.bubbles[number]
                hidden = max(hidden, place.top + min(place.high, was.high) - _CONTROLS_TOP)
    return round(hidden, 1)


def _jumped_px(watched: _Watched) -> float:
    jumped = 0.0
    for number in watched[-1].bubbles:
        each = [(frame.at, frame.bubbles[number]) for frame in watched if number in frame.bubbles]
        way = max(place.top for _, place in each) - min(place.top for _, place in each)
        for (before, was), (after, now) in pairwise(each):
            moved = abs(now.top - was.top)
            glides = way * (after - before) * _SCREENS_PER_SECOND / _FEWEST_FRAMES + _ROUNDED_PX
            if moved > glides and max(was.bottom, now.bottom) > 0:
                jumped = max(jumped, moved)
    return round(jumped, 1)


def _strayed_px(watched: _Watched, numbers: AbstractSet[int]) -> float:
    strayed = [
        abs(frame.bubbles[number].top - watched[0].bubbles[number].top) for frame in watched for number in numbers
    ]
    return round(max(strayed), 1)


def _in_view(frame: _Frame) -> set[int]:
    return {number for number, place in frame.bubbles.items() if place.bottom > 0 and place.top < _CONTROLS_TOP}


def _grew(watched: _Watched, number: int) -> int:
    now = watched[-1].bubbles[number]
    by = now.high - watched[0].bubbles.get(number, now).high
    return round(by / abs(by)) if abs(by) >= _LINE_PX else 0


def _over(most: float, measured: Callable[[_Watched], float], watched: Mapping[str, _Watched]) -> dict[str, float]:
    return {name: px for name, one in watched.items() if (px := measured(one)) > most}


type _Follows = Callable[[_Conversation], Awaitable[Mapping[str, _Watched]]]
type _Followed = Callable[[_Follows], Mapping[str, _Watched]]
type _Went = Mapping[Engine, Mapping[str, _Watched] | BaseException]


@pytest.fixture(scope="session")
def followed_in_each_engine() -> dict[str, _Went]:
    return {}


@pytest.fixture
def followed(
    engine: Engine, request: pytest.FixtureRequest, followed_in_each_engine: MutableMapping[str, _Went]
) -> _Followed:
    async def on(engine: Engine, follows: _Follows) -> Mapping[str, _Watched]:
        async with browser_phone(engine, dots_per_px=1) as phone, _conversing(phone) as conversation:
            return await follows(conversation)

    async def side_by_side(follows: _Follows) -> _Went:
        went = await asyncio.gather(*(on(engine, follows) for engine in ENGINES), return_exceptions=True)
        return dict(zip(ENGINES, went, strict=True))

    def watched(follows: _Follows) -> Mapping[str, _Watched]:
        test = request.function.__name__
        if test not in followed_in_each_engine:
            followed_in_each_engine[test] = asyncio.run(side_by_side(follows))
        match followed_in_each_engine[test][engine]:
            case NoPhone() as told:
                pytest.exit(str(told), returncode=COULDNT_RUN)
            case BaseException() as failed:
                raise failed
            case seen:
                return seen

    return watched


def test_however_fast_people_talk_the_newest_words_stay_in_view(followed: _Followed) -> None:
    said = [_says(number, more=more) for number in range(_NEXT, 30) for more in range(4)]

    async def talk(conversation: _Conversation) -> dict[str, _Watched]:
        return {"fast talk": await conversation.watched(said, every=0.05)}

    watched = followed(talk)

    before, after = watched["fast talk"][0], watched["fast talk"][-1]
    assert (max(before.bubbles), max(after.bubbles)) == (_LAST, 29)
    assert _over(0, _hidden_px, watched) == {}
    assert abs(after.newest.bottom - before.newest.bottom) <= _ROUNDED_PX


def test_new_words_glide_into_view_and_never_jump(followed: _Followed) -> None:
    said = {
        "a new Bubble": _says(_NEXT, more=0),
        "it gains a line": _says(_NEXT, more=1),
        "it gains more": _says(_NEXT, more=2),
        "it gains still more": _says(_NEXT, more=3),
        "it loses them": _says(_NEXT, more=0),
        "a long Bubble after that": _says(21, more=3),
    }
    corrected = replace(_says(21, more=3), caption=_says(21, more=3).caption.replace("little", "lot"))

    async def talk(conversation: _Conversation) -> dict[str, _Watched]:
        watched = await conversation.watched_in_turn({**said, "one word of it is corrected": corrected})
        await conversation.phone.sees("It says a lot more")
        return watched

    watched = followed(talk)

    assert [_grew(watched[name], bubble.id) for name, bubble in said.items()] == [0, 1, 1, 1, -1, 0]
    assert [max(watched[name][-1].bubbles) for name in said] == [20, 20, 20, 20, 20, 21]
    wrong = {"hidden": _over(0, _hidden_px, watched), "jumped": _over(0, _jumped_px, watched)}
    assert wrong == {"hidden": {}, "jumped": {}}


def test_the_newest_bubble_stays_where_it_is_while_an_older_one_changes_height(followed: _Followed) -> None:
    said = {
        "one in view gains a line": _says(_IN_VIEW, more=1),
        "one in view loses a line": _says(_IN_VIEW, more=0),
        "one out of view gains a line": _says(_EARLY, more=1),
        "one out of view loses a line": _says(_EARLY, more=0),
    }

    watched = followed(lambda conversation: conversation.watched_in_turn(said))

    assert [_grew(watched[name], bubble.id) for name, bubble in said.items()] == [1, -1, 1, -1]
    strayed = _over(_ROUNDED_PX, lambda one: _strayed_px(one, {_LAST}), watched)
    assert {"strayed": strayed, "jumped": _over(0, _jumped_px, watched)} == {"strayed": {}, "jumped": {}}


def test_a_scroll_the_reader_didnt_make_never_stops_the_following(followed: _Followed) -> None:
    async def scrolled(conversation: _Conversation) -> dict[str, _Watched]:
        moved = await conversation.phone.page.evaluate(_BROWSER_SCROLLS_UP)
        assert moved > CONTROLS_HIGH
        await asyncio.sleep(_A_WORD_SECONDS)
        return await conversation.watched_in_turn({"a new Bubble": _says(_NEXT, more=0)})

    watched = followed(scrolled)

    assert max(watched["a new Bubble"][-1].bubbles) == _NEXT
    assert _over(0, _hidden_px, watched) == {}


def test_bubbles_taken_back_as_others_come_never_stop_the_following(followed: _Followed) -> None:
    async def taken_back(conversation: _Conversation) -> dict[str, _Watched]:
        await conversation.watched([_says(_NEXT, more=3)], every=0)
        return {
            f"{number} instead of {number - 1}": await conversation.watched(
                [BubbleGone(TurnId(number - 1)), _says(number, more=3)], every=0
            )
            for number in (21, 22, 23)
        }

    watched = followed(taken_back)

    assert [sorted(one[0].bubbles)[-2:] for one in watched.values()] == [[19, 20], [19, 21], [19, 22]]
    assert [sorted(one[-1].bubbles)[-2:] for one in watched.values()] == [[19, 21], [19, 22], [19, 23]]
    assert _over(0, _hidden_px, watched) == {}


def test_what_is_left_glides_down_when_the_newest_bubble_is_taken_back(followed: _Followed) -> None:
    comes, goes = _says(_NEXT, more=3), BubbleGone(TurnId(_NEXT))

    async def taken_back(conversation: _Conversation) -> dict[str, _Watched]:
        followed = {
            "it comes": await conversation.watched([comes], every=0),
            "it goes": await conversation.watched([goes], every=0),
        }
        await conversation.watched([replace(comes, id=TurnId(_NEXT + 1))], every=0)
        await conversation.phone.swipes(-_SMALL_SWIPE_PX)
        await conversation.watched([], every=0)
        gone = await conversation.watched([BubbleGone(TurnId(_NEXT + 1))], every=0)
        return {**followed, "it goes from a reader near the end": gone}

    watched = followed(taken_back)

    before = watched["it comes"][0].newest.bottom
    after = [one[-1] for one in watched.values()]
    assert [max(frame.bubbles) for frame in after] == [_NEXT, _LAST, _LAST]
    assert max(abs(frame.newest.bottom - before) for frame in after) <= _ROUNDED_PX
    assert _over(0, _jumped_px, watched) == {}


def test_a_reader_who_scrolled_up_keeps_their_place(followed: _Followed) -> None:
    said = {
        "a new Bubble": _says(_NEXT, more=3),
        "one above gains a line": _says(_EARLY, more=1),
        "one above loses a line": _says(_EARLY, more=0),
        "one below gains a line": _says(_LAST, more=1),
        "one below loses a line": _says(_LAST, more=0),
    }

    async def read(conversation: _Conversation) -> dict[str, _Watched]:
        await conversation.phone.swipes_down()
        return await conversation.watched_in_turn(said)

    watched = followed(read)

    in_view = _in_view(watched["a new Bubble"][0])
    assert _EARLY < min(in_view) < max(in_view) < _LAST
    assert max(watched["a new Bubble"][-1].bubbles) == _NEXT
    assert [_grew(watched[name], bubble.id) for name, bubble in said.items()] == [0, 1, -1, 1, -1]
    assert _over(_ROUNDED_PX, lambda one: _strayed_px(one, in_view), watched) == {}


def test_a_small_swipe_up_is_enough_to_stop_the_following(followed: _Followed) -> None:
    async def read(conversation: _Conversation) -> dict[str, _Watched]:
        await conversation.phone.swipes(-_SMALL_SWIPE_PX)
        await conversation.watched([], every=0)
        return await conversation.watched_in_turn({"a new Bubble": _says(_NEXT, more=3)})

    watched = followed(read)

    assert max(watched["a new Bubble"][-1].bubbles) == _NEXT
    in_view = _in_view(watched["a new Bubble"][0])
    assert _over(_ROUNDED_PX, lambda one: _strayed_px(one, in_view), watched) == {}


def test_messages_that_come_during_a_swipe_leave_the_page_under_the_finger(followed: _Followed) -> None:
    said = [_says(_EARLY, more=1), _says(_NEXT, more=3), _says(_EARLY, more=3)]

    async def swiped(conversation: _Conversation, told: Sequence[ToPhone]) -> _Watched:
        watched, _ = await asyncio.gather(conversation.watched(told, every=0.1), conversation.phone.swipes_down())
        return watched

    async def twice(conversation: _Conversation) -> dict[str, _Watched]:
        quiet = await swiped(conversation, [])
        await conversation.phone.swipes(HIGH)
        await conversation.watched([], every=0)
        return {"quiet": quiet, "with messages": await swiped(conversation, said)}

    watched = followed(twice)

    down = {name: one[-1].bubbles[_IN_VIEW].top - one[0].bubbles[_IN_VIEW].top for name, one in watched.items()}
    assert max(watched["with messages"][-1].bubbles) == _NEXT
    assert _grew(watched["with messages"], _EARLY) == 1
    assert down["quiet"] > HIGH / 4
    assert abs(down["with messages"] - down["quiet"]) <= _ROUNDED_PX


def test_following_goes_on_once_the_reader_scrolls_back_to_the_end(followed: _Followed) -> None:
    async def goes_back(conversation: _Conversation) -> dict[str, _Watched]:
        await conversation.phone.swipes_down()
        reading = await conversation.watched([], every=0)
        assert _LAST not in _in_view(reading[-1])
        await conversation.phone.swipes(HIGH)
        return await conversation.watched_in_turn({"a new Bubble": _says(_NEXT, more=3)})

    watched = followed(goes_back)

    assert _NEXT in _in_view(watched["a new Bubble"][-1])
    assert _over(0, _hidden_px, watched) == {}
