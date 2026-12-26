import asyncio
from dataclasses import replace

import pytest

from voicewell.front_desk.sessions import AllRoomsBusy, Ready, SessionOver, StartFailed
from voicewell.front_desk.website import asks
from voicewell.gpus import SESSIONS
from voicewell.gpus.command import gpus_command
from voicewell.gpus.runpod.fake import FakeRunPod
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.test_front_desk.test_accounts import A5000, FIRST, NEVER, SECOND, Voicewell, at, on_an_evening, voicewell
from voicewell.test_front_desk.test_credits import buys

v = voicewell


@on_an_evening
async def test_the_owner_sees_and_ends_sessions_and_sets_how_many_there_may_be(v: Voicewell) -> None:
    enoch, sam = await v.host("Enoch"), await v.host("Sam")
    v.owner_runs("cap", "1")
    await enoch.starts(FIRST)
    start = asks.StartSession(sam.sign_in, sam.group.id, SECOND)
    assert await sam.ask(asks.START_SESSION, start) == AllRoomsBusy()
    v.owner_runs("cap", "2")
    assert (await sam.starts(SECOND)).hosting
    await v.until(3)

    cap, first, second = v.owner_runs("sessions").splitlines()
    assert "2" in cap
    assert "Session 1" in first and "enoch@voicewell.test" in first
    assert "Session 2" in second and "sam@voicewell.test" in second
    v.owner_runs("end", "2")
    assert v.owner_runs("sessions").splitlines() == [cap, first]
    await v.until(3, seconds=15)
    assert v.sessions[1].told_to_end_at == at(3, seconds=10)
    assert v.sessions[0].told_to_end_at is None
    assert (await sam.account()).credits == "$4.97"
    with pytest.raises(SystemExit):
        v.owner_runs("end", "2")


@on_an_evening
async def test_the_owner_can_read_why_a_start_crashed_after_runpod_deleted_its_gpu(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST)
    await v.until(1, seconds=30)
    v.runpod.exits(v.runpod.gpus[0])
    await v.until(5)
    assert isinstance(await host.follows(FIRST), StartFailed)
    v.ready_in = 90
    await host.starts(SECOND)
    await v.until(6, seconds=15)
    assert "gpu-2 is up" in v.owner_runs("log")
    await v.until(8)
    assert isinstance(await host.follows(SECOND), Ready)

    assert "gpu-1 is up" in v.owner_runs("log")
    assert "gpu-1 is up" in v.owner_runs("log", "1")
    with pytest.raises(SystemExit):
        v.owner_runs("log", "2")


@on_an_evening
async def test_what_no_session_has_is_swept_up_within_the_hour_and_nothing_else_is(v: Voicewell) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5)
    for name in (f"{SESSIONS}lost", "voicewell-benchmark-1", "the owner's own"):
        await v.runpod.rent(name, A5000, "", {}, at(600))
    await v.cloudflare.make_tunnel(f"{SESSIONS}lost")
    v.runpod.shows(lambda gpu: None if gpu.gpu == "gpu-1" else gpu)
    await v.until(61)
    session = v.runpod.gpus[0].name

    assert [gpu.name for gpu in v.runpod.still_rented] == [session, "voicewell-benchmark-1", "the owner's own"]
    assert [*v.cloudflare.tunnels] == [session]
    v.cloudflare.fails(lambda: True)
    v.sessions[0].ends()
    await v.until(70)
    assert [*v.cloudflare.tunnels] == [session]
    v.cloudflare.fails(lambda: False)
    await v.until(121)
    assert v.cloudflare.tunnels == {}


@on_an_evening
async def test_a_lost_disk_loses_at_most_a_minute_and_a_copy_that_cant_be_made_stops_nothing(
    v: Voicewell, tmp_path_factory: pytest.TempPathFactory
) -> None:
    v.shelf.unreachable = True
    host = await v.host()
    await buys(v, host, 1, fee_cents=59)
    await host.starts(FIRST)
    await v.until(3)
    v.sessions[0].ends()
    await v.until(12)
    assert v.shelf.files == {}
    v.shelf.unreachable = False
    await v.until(13)
    await v.closes()

    v.outside = replace(v.outside, disk=tmp_path_factory.mktemp("new-disk"))
    v.shelf.unreachable = True
    with pytest.raises(ConnectionError):
        await v.opens()
    v.shelf.unreachable = False
    await v.opens()
    account = await host.account()
    assert (account.credits, account.refundable) == ("$13.44", "$8.47")
    assert [receipt.total for receipt in account.receipts] == ["$0.03"]


@on_an_evening
async def test_what_was_under_way_as_the_disk_was_lost_still_comes_to_its_end(
    v: Voicewell, tmp_path_factory: pytest.TempPathFactory
) -> None:
    enoch, sam, ann = await v.host("Enoch"), await v.host("Sam"), await v.host("Ann", gift="0.01")
    await buys(v, ann, 1, fee_cents=59)
    await enoch.starts(FIRST)
    await v.until(5)
    last_copy = dict(v.shelf.files)
    await sam.starts(SECOND)
    await ann.refunds()
    await v.until(5, seconds=30)
    assert (len(v.runpod.still_rented), v.stripe.refunds) == (2, {"pi_1": [847]})
    await v.closes()
    v.shelf.files = last_copy
    v.outside = replace(v.outside, disk=tmp_path_factory.mktemp("new-disk"))
    await v.until(7)
    await v.opens()
    await v.until(8)

    assert isinstance(await enoch.follows(FIRST), Ready)
    assert await sam.follows(SECOND) == SessionOver(was_live=False)
    assert (await sam.account()).credits == "$5.00"
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [FIRST]
    assert [*v.cloudflare.tunnels] == [v.runpod.gpus[0].name]
    v.sessions[0].ends()
    await v.until(11)
    receipt = await enoch.receipt(FIRST)
    assert receipt is not None and (receipt["ended_at"], receipt["total"]) == (at(8), "$0.08")
    assert (v.runpod.still_rented, v.cloudflare.tunnels) == ([], {})
    again = await ann.refunds()
    await v.passes(minutes=1)
    assert isinstance(again, asks.AccountShown) and again.credits == "$0.01"
    assert v.stripe.refunds == {"pi_1": [847]}


def test_scripts_gpus_ends_any_gpu_but_a_live_sessions() -> None:
    clock = SteppedClock()
    runpod = FakeRunPod(clock, [A5000])

    def run(*words: str) -> str:
        return asyncio.run(gpus_command(words, runpod, clock))

    for name, stops_at in ((f"{SESSIONS}1", 120), (f"{SESSIONS}2", 60), ("voicewell-benchmark-1", 120)):
        asyncio.run(runpod.rent(name, A5000, "", {}, at(stops_at)))
    asyncio.run(clock.sleep(90 * 60))

    live, stopped, benchmark = run("list").splitlines()
    assert f"{SESSIONS}1: running" in live and "$0.60" in live and "1 h 30 min" in live
    assert "stopped" in stopped
    assert "running" in benchmark
    with pytest.raises(SystemExit):
        run("end", f"{SESSIONS}1")
    run("end", f"{SESSIONS}2")
    run("end", "voicewell-benchmark-1")
    run("end", "no-such-gpu")
    assert [gpu.name for gpu in runpod.still_rented] == [f"{SESSIONS}1"]
