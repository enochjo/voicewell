import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from voicewell.front_desk.faked import money_in
from voicewell.gpus.runpod import Machine
from voicewell.hosting import page_asks
from voicewell.hosting.groups import Group, GroupId
from voicewell.hosting.page_asks import Ready, SessionOver, SignInMark
from voicewell.shared.desk_link import GuestKey, SessionOrder, SessionSecret
from voicewell.shared.settings import as_environment
from voicewell.test_front_desk.evening import (
    A5000,
    FIRST,
    SECOND,
    Page,
    Voicewell,
    amounts,
    at,
    buys,
    on_an_evening,
    voices_kept,
)

_SAVED = Path(__file__).with_name("saved_before_sessions_were_erased.sql").read_text()
_SIGN_INS = (
    SignInMark("d23f0824128b2f330c5c7fd0a6a3a4506513270e269e0d37f2a74de452e6b438"),
    SignInMark("36f675cc81e74ef5e8e25d940ed904759531985d5d9dc9f81818e811892f902b"),
    SignInMark("8d116ece1738f7d93d9c172411e20b8f6b0d549b6f03675a1600a35a099950d8"),
)


@dataclass(frozen=True)
class _UnderWay:
    name: str
    secret: SessionSecret
    guest_key: GuestKey


def _under_way() -> list[_UnderWay]:
    with closing(sqlite3.connect(":memory:")) as saved:
        saved.executescript(_SAVED)
        rows = saved.execute("SELECT name, secret, guest_key FROM sessions WHERE number > 2").fetchall()
    return [_UnderWay(*row) for row in rows]


async def _is_rented(v: Voicewell, session: _UnderWay) -> None:
    order = SessionOrder(
        session.secret, v.outside.address, FIRST, session.guest_key, at(140), anthropic_api_key="made up"
    )
    settings = {**as_environment(order), "STAYS_SECONDS_AFTER_FAILING": "90"}
    await v.runpod.rent(session.name, Machine(A5000, 50), start_script="", settings=settings, stop_at=at(145))


def _still_signed_in(v: Voicewell) -> list[Page]:
    pages = []
    for number, sign_in in enumerate(_SIGN_INS, 1):
        page = Page(v)
        page.sign_in, page.group = sign_in, Group(GroupId(number), "Book club")
        pages.append(page)
    return pages


async def _deployed_over_what_is_saved(v: Voicewell, folder: Path, *, disk_is_lost: bool = False) -> None:
    await v.closes()
    await v.until(26)
    saved = folder / "front_desk.sqlite3"
    with closing(sqlite3.connect(saved)) as disk:
        disk.executescript(_SAVED)
    if disk_is_lost:
        v.shelf.files = {"front-desk/front_desk.sqlite3": saved.read_bytes()}
        saved.unlink()
    v.outside = replace(v.outside, disk=folder)
    await v.opens()


@pytest.mark.parametrize("disk_is_lost", [False, True], ids=["on its disk", "on the Home shelf alone"])
@on_an_evening
async def test_the_sessions_an_older_front_desk_saved_go_once_and_all_else_stays(
    v: Voicewell, tmp_path_factory: pytest.TempPathFactory, *, disk_is_lost: bool
) -> None:
    await _deployed_over_what_is_saved(v, tmp_path_factory.mktemp("saved"), disk_is_lost=disk_is_lost)
    pages = _still_signed_in(v)
    enoch = pages[0]
    accounts = [await page.account() for page in pages]
    assert [money_in(account).credits for account in accounts] == ["$13.16", "$0.88", "$1.00"]
    assert [money_in(account).refundable for account in accounts] == ["$8.47", None, None]
    assert [money_in(account).receipts for account in accounts] == [(), (), ()]
    assert [account.groups for account in accounts] == [(page.group,) for page in pages]
    assert voices_kept(v) == {1: ["Bob"], 2: [], 3: []}
    assert amounts(v.owner_runs("accounts")) == ["$13.16", "$4.69", "$0.88", "$0.88", "$1.00", "$1.00"]
    assert re.findall(r"\d+", v.owner_runs("sessions")) == ["4"]

    await enoch.starts(FIRST)
    await v.until(30)
    v.sessions[0].ends()
    await v.until(33)
    receipt = await enoch.receipt(FIRST)
    assert receipt is not None
    assert (receipt["total"], receipt["credits_before"], receipt["credits_after"]) == ("$0.04", "$13.16", "$13.12")

    await enoch.starts(SECOND)
    await v.until(36)
    await v.closes()
    await v.opens()
    await v.until(37)
    assert isinstance(await enoch.follows(SECOND), Ready)
    assert await enoch.receipt(FIRST) == receipt


@on_an_evening
async def test_a_front_desk_that_saved_purchases_at_older_prices_sells_at_the_new_ones_and_still_refunds_those(
    v: Voicewell, tmp_path_factory: pytest.TempPathFactory
) -> None:
    await _deployed_over_what_is_saved(v, tmp_path_factory.mktemp("saved"))
    enoch, sam, _ = _still_signed_in(v)
    await sam.opens_checkout(0)
    await buys(v, sam, 1)
    assert money_in(await sam.account()).refundable == "$10.00"
    assert isinstance(await enoch.refunds("$8.47"), page_asks.AccountShown)


@on_an_evening
async def test_a_session_under_way_as_its_record_is_erased_leaves_nothing_rented_and_keeps_no_one_waiting(
    v: Voicewell, tmp_path_factory: pytest.TempPathFactory
) -> None:
    live, setting_up, still_being_rented = _under_way()
    for session in (live, setting_up, still_being_rented):
        await v.cloudflare.make_tunnel(session.name)
    await v.until(24)
    await _is_rented(v, live)
    await v.until(25, seconds=55)
    await _is_rented(v, setting_up)
    await _deployed_over_what_is_saved(v, tmp_path_factory.mktemp("saved"))
    await v.until(26, seconds=20)
    assert (v.runpod.still_rented, v.cloudflare.tunnels) == ([], {})
    await _is_rented(v, still_being_rented)
    await v.until(29)
    assert v.runpod.still_rented == []

    enoch, sam, ann = _still_signed_in(v)
    assert await enoch.follows(live.guest_key) == SessionOver(was_live=False)
    assert [money_in(await page.account()).credits for page in (enoch, sam, ann)] == ["$13.16", "$0.88", "$1.00"]
    assert isinstance(await enoch.refunds("$8.47"), page_asks.AccountShown)
    await ann.starts(FIRST)
    await v.until(31)
    assert isinstance(await ann.follows(FIRST), Ready)
