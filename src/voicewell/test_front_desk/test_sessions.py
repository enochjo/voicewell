import math
from dataclasses import asdict, replace
from typing import Literal, get_args, override

import httpx2
import pytest

from voicewell.front_desk.faked import Line, money_in
from voicewell.gpus import GpuState
from voicewell.gpus.runpod.fake import Trouble
from voicewell.hosting.page_asks import Hosting, OnItsWay, Ready, SessionOver, StartFailed
from voicewell.shared.desk_link import (
    HAIKU,
    EnrolledVoice,
    HaikuUse,
    Orders,
    SessionNow,
    VoiceForgotten,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.test_front_desk.evening import (
    ANN,
    BOB,
    FIRST,
    NEVER,
    SECOND,
    Page,
    Voicewell,
    a_key,
    a_receipt,
    amounts,
    at,
    on_an_evening,
    voices_kept,
)


@on_an_evening
async def test_a_smaller_count_of_haikus_work_said_later_gives_no_credits_back(v: Voicewell) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5)
    v.sessions[0].haiku = HaikuUse(HAIKU, 1_000_000, 200_000)
    await v.until(7, seconds=5)
    assert money_in(await host.account()).credits == "$4.72"

    await v.sessions[0].front_desk.call_in(SessionNow(HaikuUse(HAIKU, 10, 10), None))
    assert money_in(await host.account()).credits == "$4.72"


@on_an_evening
async def test_a_host_pays_for_each_minute_begun_and_all_of_haiku_once_until_the_end(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = 210
    await host.starts(FIRST)
    await v.until(5)
    (session,) = v.sessions
    session.haiku = HaikuUse(HAIKU, 1_000_000, 200_000)
    await v.until(11, seconds=52)
    session.line.cut = True
    await v.until(11, seconds=55)
    session.haiku = HaikuUse(HAIKU, 3_000_000, 600_000)
    session.ends()
    await v.until(13, seconds=5)
    assert money_in(await host.account()).credits == "$4.67"
    assert await host.receipt(FIRST) is None
    session.line.cut, session.line.answers_to_lose = False, 1
    await v.until(13, seconds=10)

    receipt = a_receipt(
        at(11, seconds=55),
        start_up_minutes=4,
        start_up_cost="$0.04",
        session_minutes=8,
        session_cost="$0.08",
        input_tokens=3_000_000,
        output_tokens=600_000,
        input_cost="$0.30",
        output_cost="$0.30",
        translation_cost="$0.60",
        total="$0.72",
        credits_before="$5.00",
        credits_after="$4.28",
    )
    assert await host.receipt(FIRST) == receipt
    await v.until(30)
    account = await host.account()
    assert (money_in(account).credits, [asdict(shown) for shown in money_in(account).receipts]) == ("$4.28", [receipt])
    assert (v.runpod.still_rented, v.cloudflare.tunnels) == ([], {})
    owners = v.owner_runs("receipts", "enoch@voicewell.test")
    assert amounts(owners) == [
        "$0.60",
        "$0.04",
        "$0.08",
        "$0.10",
        "$0.30",
        "$0.50",
        "$0.30",
        "$0.60",
        "$0.72",
        "$5.00",
        "$4.28",
    ]
    assert all(tokens in owners for tokens in ("3,000,000", "600,000"))


@on_an_evening
async def test_a_tapped_end_stops_the_bill_at_once_and_leaves_time_to_save_voices_across_a_restart(
    v: Voicewell,
) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5, seconds=4)
    (session,) = v.sessions
    session.last_voice, session.hangs = ANN, True

    await host.ends(FIRST)
    assert await host.follows(FIRST) == SessionOver(was_live=True)
    await v.closes()
    await v.until(8, seconds=5)
    await v.opens()
    await v.until(8, seconds=15)
    assert isinstance(await host.starts(SECOND), Hosting)
    await v.until(8, seconds=35)

    assert session.told_to_end_at == at(8, seconds=10)
    assert voices_kept(v) == {1: ["Ann"]}
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [FIRST, SECOND]
    receipt = a_receipt(
        at(5, seconds=4),
        start_up_minutes=2,
        start_up_cost="$0.02",
        session_minutes=4,
        session_cost="$0.04",
        total="$0.06",
        credits_before="$5.00",
        credits_after="$4.94",
    )
    assert await host.receipt(FIRST) == receipt
    await v.until(8, seconds=41)
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [SECOND]
    assert [*v.cloudflare.tunnels] == [v.runpod.gpus[1].name]
    await v.until(12)
    assert isinstance(await host.follows(SECOND), Ready)
    assert await host.receipt(FIRST) == receipt


@pytest.mark.parametrize("ended_by", ["its Host", "the owner"])
@on_an_evening
async def test_a_session_that_never_says_it_ended_is_paid_for_until_it_was_asked_to(
    v: Voicewell, ended_by: str
) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5, seconds=5)
    v.sessions[0].line.cut = True
    await v.until(5, seconds=30)
    if ended_by == "its Host":
        await host.ends(FIRST)
    else:
        v.owner_runs("end", "1")
    await v.until(6, seconds=15)
    assert len(v.runpod.still_rented) == 1
    await v.until(7)

    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["ended_at"], receipt["total"], receipt["credits_after"]) == (at(5, seconds=30), "$0.06", "$4.94")
    assert v.runpod.still_rented == []


@pytest.mark.parametrize("noticed_by", ["the Front desk", "its Host"])
@on_an_evening
async def test_a_session_whose_gpu_went_is_paid_for_until_last_seen(v: Voicewell, noticed_by: str) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5, seconds=5)
    v.runpod.exits(v.runpod.gpus[0])
    if noticed_by == "its Host":
        await v.until(6, seconds=30)
        await host.ends(FIRST)
    await v.until(9)

    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["ended_at"], receipt["total"], receipt["credits_after"]) == (at(5), "$0.05", "$4.95")
    assert money_in(await host.account()).credits == "$4.95"
    await v.until(12)
    assert v.cloudflare.tunnels == {}
    assert isinstance(await host.starts(SECOND), Hosting)


@on_an_evening
async def test_a_gpu_runpod_stopped_at_2_hours_still_bills_so_it_is_ended(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = 85
    await host.starts(FIRST)
    await v.until(120, seconds=30)
    assert len(v.runpod.still_rented) == 1
    await v.until(125)

    assert v.runpod.still_rented == []
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert receipt["total"] == "$1.20"


@on_an_evening
async def test_no_live_session_is_ended_for_what_runpod_or_a_lost_call_makes_it_seem(v: Voicewell) -> None:
    host = await v.host()
    hosts = await host.starts(FIRST)
    await v.until(2)
    v.runpod.shows(lambda _gpu: None)
    await v.until(6)
    v.sessions[0].line.cut = True
    v.runpod.shows(lambda gpu: replace(gpu, state=GpuState.STOPPED))
    await v.until(8, seconds=30)
    v.runpod.shows(lambda gpu: gpu)
    await v.until(10)
    v.sessions[0].line.cut = False
    v.runpod.meets(lambda _ask: Trouble.NOT_REACHED)
    await v.until(19, seconds=30)

    assert await host.follows(FIRST) == Ready(hosts, f"https://{v.runpod.gpus[0].name}.voicewell.test")
    assert v.sessions[0].told_to_end_at is None
    assert len(v.runpod.still_rented) == len(v.runpod.gpus) == 1
    assert money_in(await host.account()).credits == "$4.80"


@on_an_evening
async def test_a_silent_session_is_over_once_runpod_has_left_its_gpu_out_for_2_minutes(v: Voicewell) -> None:
    host = await hosts_one_out_of_sight_from_5_minutes(v)

    await v.until(7, seconds=55)
    assert isinstance(await host.follows(FIRST), Ready)
    await v.until(8, seconds=5)
    assert await host.follows(FIRST) == SessionOver(was_live=True)
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert receipt["ended_at"] == at(5)


@on_an_evening
async def test_a_start_fails_once_runpod_has_left_its_gpu_out_for_2_minutes(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST)
    await v.until(0, seconds=15)
    v.runpod.shows(lambda _gpu: None)

    await v.until(3, seconds=5)
    assert isinstance(await host.follows(FIRST), OnItsWay)
    await v.until(3, seconds=15)
    assert isinstance(await host.follows(FIRST), StartFailed)


type _SeenBy = Literal["RunPod's list", "a call-in", "a call-in while RunPod is asked"]


@pytest.mark.parametrize("seen_by", get_args(_SeenBy.__value__))
@on_an_evening
async def test_a_gpu_seen_again_has_2_whole_minutes_more_to_be_left_out(v: Voicewell, seen_by: _SeenBy) -> None:
    host = await hosts_one_out_of_sight_from_5_minutes(v)
    await v.until(7, seconds=45)
    match seen_by:
        case "RunPod's list":
            v.runpod.shows(lambda gpu: gpu)
            await v.passes(seconds=20)
            v.runpod.shows(lambda _gpu: None)
        case "a call-in":
            await calls_in_once(v)
        case "a call-in while RunPod is asked":
            v.runpod.takes(lambda _ask: 20)
            await v.passes(seconds=20)
            await calls_in_once(v)
            v.runpod.takes(lambda _ask: 0)

    await v.until(10, seconds=45)
    assert isinstance(await host.follows(FIRST), Ready)
    await v.until(11, seconds=15)
    assert await host.follows(FIRST) == SessionOver(was_live=True)


@on_an_evening
async def test_time_a_gpu_was_left_out_before_the_front_desk_restarted_does_not_count(v: Voicewell) -> None:
    host = await hosts_one_out_of_sight_from_5_minutes(v)
    await v.until(7, seconds=30)
    await v.closes()
    await v.until(7, seconds=40)
    await v.opens()

    await v.until(9, seconds=35)
    assert isinstance(await host.follows(FIRST), Ready)
    await v.until(9, seconds=45)
    assert await host.follows(FIRST) == SessionOver(was_live=True)


async def hosts_one_out_of_sight_from_5_minutes(v: Voicewell) -> Page:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5, seconds=5)
    v.sessions[0].line.cut = True
    v.runpod.shows(lambda _gpu: None)
    return host


async def calls_in_once(v: Voicewell) -> None:
    v.sessions[0].line.cut = False
    await v.passes(seconds=10)
    v.sessions[0].line.cut = True


@on_an_evening
async def test_two_groups_sessions_run_side_by_side_and_on_across_a_restart_each_paid_by_its_host(v: Voicewell) -> None:
    enoch, sam = await v.host("Enoch"), await v.host("Sam")
    await enoch.starts(FIRST)
    await v.until(2)
    await sam.starts(SECOND)
    await v.until(5, seconds=5)
    await v.closes()
    await v.until(6, seconds=5)
    await v.opens()
    await v.until(7, seconds=5)

    ways_in = [await enoch.follows(FIRST), await sam.follows(SECOND)]
    assert [isinstance(way, Ready) and way.address for way in ways_in] == [
        f"https://{gpu.name}.voicewell.test" for gpu in v.runpod.gpus
    ]
    v.sessions[1].ends()
    await v.until(9, seconds=5)
    assert [money_in(await page.account()).credits for page in (enoch, sam)] == ["$4.90", "$4.94"]
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [FIRST]


@on_an_evening
async def test_a_host_running_out_of_credits_is_warned_may_add_some_and_is_ended_with_none_left(v: Voicewell) -> None:
    host = await v.host(gift="0.20")
    await host.starts(FIRST)
    lows = []
    await v.until(13, seconds=59)
    (session,) = v.sessions
    lows.append(session.orders)
    await v.until(14, seconds=5)
    lows.append(session.orders)
    v.owner_runs("gift", "enoch@voicewell.test", "0.05", "to carry on")
    for minutes, seconds in (14, 15), (18, 59), (19, 5):
        await v.until(minutes, seconds=seconds)
        lows.append(session.orders)
    await v.until(23, seconds=59)
    assert session.told_to_end_at is None
    await v.until(24, seconds=5)

    assert lows == [Orders(credits_low=low, end=False) for low in (False, True, False, False, True)]
    assert session.told_to_end_at == at(24)
    assert await host.receipt(FIRST) == a_receipt(
        at(24),
        start_up_minutes=2,
        start_up_cost="$0.02",
        session_minutes=22,
        session_cost="$0.22",
        total="$0.24",
        credits_before="$0.20",
        credits_after="$0.01",
        out_of_credits=True,
    )


@on_an_evening
async def test_a_groups_voices_reach_its_own_sessions_alone_and_are_kept_until_the_last_moment(v: Voicewell) -> None:
    enoch, sam = await v.host("Enoch"), await v.host("Sam")
    await enoch.starts(FIRST)
    await sam.starts(SECOND)
    await v.until(2)
    ours, theirs = v.sessions
    assert await ours.front_desk.voices() == ()
    assert await ours.front_desk.keep_voice(BOB) == BOB
    assert await theirs.front_desk.voices() == ()
    assert await theirs.front_desk.forget_voice(BOB.id) == VoiceForgotten()
    ours.last_voice = ANN
    ours.ends()
    await v.until(5)
    assert await ours.front_desk.voices() is None
    assert await ours.front_desk.keep_voice(replace(BOB, name="Rob")) is None
    third = a_key("third")
    await enoch.starts(third)
    await v.until(7)

    assert await v.sessions[2].front_desk.voices() == (ANN, BOB)
    assert voices_kept(v) == {1: ["Ann", "Bob"], 2: []}


@on_an_evening
async def test_the_newest_change_to_a_voice_stands_whoever_made_it(v: Voicewell) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(2)
    session = v.sessions[0].front_desk
    await session.keep_voice(ANN)
    v.sessions[0].line.answers_to_lose = 1
    assert await session.keep_voice(BOB) is None
    elsewhere = FrontDeskOverTheWeb(v.sessions[0].order, lambda: Line(v))
    await elsewhere.voices()
    assert await session.keep_voice(BOB) == BOB

    v.sessions[0].line.answers_to_lose = 1
    assert await session.keep_voice(replace(ANN, name="Anna")) is None
    assert await session.keep_voice(replace(ANN, name="Annie")) == replace(ANN, name="Annie")
    assert await elsewhere.forget_voice(ANN.id) == replace(ANN, name="Annie")
    rob = replace(BOB, name="Rob")
    assert await elsewhere.keep_voice(rob) == rob
    assert await session.keep_voice(replace(BOB, name="Bobby")) == rob
    v.owner_runs("forget", "1", "Annie")
    assert await session.keep_voice(replace(ANN, name="Anne")) == VoiceForgotten()
    assert await session.voices() == (rob,)


class _HoldsARequestUp(httpx2.AsyncBaseTransport):
    def __init__(self, line: Line) -> None:
        self.line = line
        self._held: httpx2.Request | None = None
        self.lets_through_first = math.inf

    @override
    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        if self.lets_through_first == 0:
            self._held, self.lets_through_first = request, math.inf
            raise httpx2.ReadTimeout("no answer came in time")
        self.lets_through_first -= 1
        return await self.line.handle_async_request(request)

    async def lets_it_through(self) -> None:
        assert self._held is not None, "no request is held up"
        await self.line.handle_async_request(self._held)


async def _that_kept_ann(v: Voicewell, way: _HoldsARequestUp) -> FrontDeskOverTheWeb:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(2)
    session = FrontDeskOverTheWeb(v.sessions[0].order, lambda: way)
    await session.keep_voice(ANN)
    return session


@pytest.mark.parametrize("last", [ANN, replace(ANN, name="Annie"), None], ids=["named back", "renamed", "forgotten"])
@on_an_evening
async def test_a_change_held_up_on_its_way_undoes_no_later_one(v: Voicewell, last: EnrolledVoice | None) -> None:
    way = _HoldsARequestUp(Line(v))
    session = await _that_kept_ann(v, way)
    way.lets_through_first = 0
    assert await session.keep_voice(replace(ANN, name="Anna")) is None

    stands = await (session.forget_voice(ANN.id) if last is None else session.keep_voice(last))
    await way.lets_it_through()

    assert stands == (last or VoiceForgotten())
    assert await session.voices() == (() if last is None else (last,))


@on_an_evening
async def test_a_name_given_back_after_two_changes_went_unanswered_is_the_one_kept(v: Voicewell) -> None:
    way = _HoldsARequestUp(Line(v))
    session = await _that_kept_ann(v, way)
    anna = replace(ANN, name="Anna")
    way.line.answers_to_lose = 1
    assert await session.keep_voice(anna) is None
    way.lets_through_first = 1
    assert await session.keep_voice(replace(ANN, name="Annie")) is None

    assert await session.keep_voice(anna) == anna
    await way.lets_it_through()

    assert await session.voices() == (anna,)


@on_an_evening
async def test_a_voice_is_forgotten_though_a_change_to_it_was_kept_unanswered(v: Voicewell) -> None:
    way = _HoldsARequestUp(Line(v))
    session = await _that_kept_ann(v, way)
    way.line.answers_to_lose = 1
    assert await session.keep_voice(replace(ANN, name="Anna")) is None

    assert await session.forget_voice(ANN.id) == VoiceForgotten()
    assert await session.voices() == ()
