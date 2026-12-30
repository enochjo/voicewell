import sqlite3
from collections.abc import Mapping
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from voicewell.front_desk.faked import money_in
from voicewell.gpus import SESSIONS
from voicewell.gpus.runpod import Machine
from voicewell.hosting import page_asks
from voicewell.hosting.page_asks import AllRoomsBusy, Hosting, Ready, SessionOver, StartFailed
from voicewell.shared.home_shelf import HomeShelfFailed
from voicewell.test_front_desk.evening import (
    A5000,
    FIRST,
    NEVER,
    SECOND,
    Voicewell,
    at,
    buys,
    on_an_evening,
)


@on_an_evening
async def test_the_owner_sees_and_ends_sessions_and_sets_how_many_there_may_be(v: Voicewell) -> None:
    enoch, sam = await v.host("Enoch"), await v.host("Sam")
    v.owner_runs("cap", "1")
    await enoch.starts(FIRST)
    start = page_asks.StartSession(sam.sign_in, sam.group.id, SECOND, None)
    assert await sam.ask(page_asks.START_SESSION, start) == AllRoomsBusy(
        "Every computer is busy. Try again in a few minutes."
    )
    v.owner_runs("cap", "2")
    assert isinstance(await sam.starts(SECOND), Hosting)
    await v.until(3)

    cap, first, second = v.owner_runs("sessions").splitlines()
    assert "2" in cap
    assert "Session 1" in first
    assert "enoch@voicewell.test" in first
    assert "Session 2" in second
    assert "sam@voicewell.test" in second
    v.owner_runs("end", "2")
    assert v.owner_runs("sessions").splitlines() == [cap, first]
    await v.until(3, seconds=15)
    assert v.sessions[1].told_to_end_at == at(3, seconds=10)
    assert v.sessions[0].told_to_end_at is None
    assert money_in(await sam.account()).credits == "$4.97"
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
        await v.runpod.rent(name, Machine(A5000, 50), start_script="", settings={}, stop_at=at(600))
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
    with pytest.raises(HomeShelfFailed):
        await v.opens()
    v.shelf.unreachable = False
    await v.opens()
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$13.44", "$8.47")
    assert [receipt.total for receipt in money_in(account).receipts] == ["$0.03"]


@on_an_evening
async def test_a_database_that_cant_be_read_for_a_while_stops_neither_its_copies_nor_refunds_for_good(
    v: Voicewell, tmp_path: Path
) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1, fee_cents=59)
    v.stripe.goes_out_of_reach()
    await page.refunds()
    await v.passes(minutes=2)
    v.stripe.answers_again()
    copied = v.shelf.kept_at("")
    file = tmp_path / "front_desk.sqlite3"
    with closing(sqlite3.connect(file, isolation_level=None)) as disk:
        disk.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        readable = file.read_bytes()
        file.write_bytes(bytes(len(readable)))
        with pytest.raises(sqlite3.DatabaseError):
            await page.account()
        await v.passes(minutes=61)
        assert v.stripe.refunds == {}
        file.write_bytes(readable)
        disk.execute("UPDATE accounts SET name = 'Samuel'")

    await v.passes(minutes=61)
    assert v.stripe.refunds == {"pi_1": [847]}
    assert v.shelf.kept_at("") != copied


async def goes_on_from(copy: Mapping[str, bytes], v: Voicewell, *, disk: Path) -> None:
    await v.closes()
    v.shelf.files = dict(copy)
    v.outside = replace(v.outside, disk=disk)
    await v.until(7)
    await v.opens()


@on_an_evening
async def test_sessions_under_way_as_the_disk_was_lost_still_come_to_their_end(
    v: Voicewell, tmp_path_factory: pytest.TempPathFactory
) -> None:
    enoch, sam = await v.host("Enoch"), await v.host("Sam")
    await enoch.starts(FIRST)
    await v.until(5)
    last_copy = dict(v.shelf.files)
    await sam.starts(SECOND)
    await v.until(5, seconds=30)
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [FIRST, SECOND]
    await goes_on_from(last_copy, v, disk=tmp_path_factory.mktemp("new-disk"))
    await v.until(8)

    assert isinstance(await enoch.follows(FIRST), Ready)
    assert await sam.follows(SECOND) == SessionOver(was_live=False)
    assert money_in(await sam.account()).credits == "$5.00"
    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.still_rented] == [FIRST]
    assert [*v.cloudflare.tunnels] == [v.runpod.gpus[0].name]
    v.sessions[0].ends()
    await v.until(11)
    receipt = await enoch.receipt(FIRST)
    assert receipt is not None
    assert (receipt["ended_at"], receipt["total"]) == (at(8), "$0.08")
    assert (v.runpod.still_rented, v.cloudflare.tunnels) == ([], {})


@on_an_evening
async def test_a_refund_made_just_before_the_disk_was_lost_isnt_made_again(
    v: Voicewell, tmp_path_factory: pytest.TempPathFactory
) -> None:
    ann = await v.host("Ann", gift="0.01")
    await buys(v, ann, 1, fee_cents=59)
    await v.until(5)
    last_copy = dict(v.shelf.files)
    await ann.refunds()
    await v.until(5, seconds=30)
    assert v.stripe.refunds == {"pi_1": [847]}
    await goes_on_from(last_copy, v, disk=tmp_path_factory.mktemp("new-disk"))

    again = await ann.refunds()
    await v.passes(minutes=1)
    assert isinstance(again, page_asks.AccountShown)
    assert money_in(again).credits == "$0.01"
    assert v.stripe.refunds == {"pi_1": [847]}
