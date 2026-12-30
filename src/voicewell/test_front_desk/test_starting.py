import asyncio
import io
import os
import sqlite3
import subprocess
import tarfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from voicewell.front_desk.sessions import OnItsWay, Ready, SessionOver, StartFailed, YourSession
from voicewell.front_desk.website import asks
from voicewell.gpus import Card
from voicewell.gpus.runpod.fake import FakeGpu, Trouble
from voicewell.shared.desk_link import HostKey
from voicewell.shared.keys import Key
from voicewell.shared.names import MadeName
from voicewell.test_front_desk.evening import (
    A5000,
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
)


@on_an_evening
async def test_a_session_gets_the_cheapest_card_of_nvidias_that_is_big_enough_and_free(v: Voicewell) -> None:
    cheapest = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
    v.runpod.offers(
        A5000,
        Card("NVIDIA RTX 2000 Ada", Decimal("0.24"), 16, "NVIDIA"),
        cheapest,
        Card("NVIDIA RTX A2000", Decimal("0.12"), 12, "NVIDIA"),
        Card("AMD Radeon PRO W7800", Decimal("0.20"), 32, "another"),
    )
    v.runpod.has_free(lambda card: card.name != "NVIDIA RTX 2000 Ada")
    await (await v.host()).starts(FIRST)
    await v.passes(seconds=1)

    assert [gpu.card for gpu in v.runpod.gpus] == [cheapest]


@on_an_evening
async def test_a_start_is_followed_until_the_session_answers_at_its_address(v: Voicewell) -> None:
    host, guest = await v.host(), Page(v)
    hosts = await host.starts(FIRST)
    guests = replace(hosts, hosting=False)
    v.cloudflare.serves(lambda _name: False)

    assert hosts == YourSession(hosting=True, guest_key=hosts.guest_key, group_name=MadeName("Book club"))
    await v.until(0, seconds=5)
    assert await host.follows(FIRST) == OnItsWay(hosts, "renting", elapsed_seconds=5, expected_seconds=180)
    await v.until(1, seconds=40)
    assert await host.follows(FIRST) == OnItsWay(hosts, "setting_up", elapsed_seconds=100, expected_seconds=180)
    assert await guest.follows(hosts.guest_key) == OnItsWay(guests, "setting_up", 100, 180)
    v.cloudflare.serves(v.is_served)
    await v.until(1, seconds=42)
    (gpu,) = v.runpod.gpus
    address = f"https://{gpu.name}.voicewell.test"
    assert await host.follows(FIRST) == Ready(hosts, address)
    assert await guest.follows(hosts.guest_key) == Ready(guests, address)
    order = v.sessions[0].order
    assert (order.host_key, order.guest_key) == (FIRST, hosts.guest_key)
    assert gpu.settings["TUNNEL_TOKEN"] == v.cloudflare.tunnels[gpu.name].in_the_clear
    assert gpu.stop_at == at(120)
    assert at(110) < order.end_by < at(119)


@on_an_evening
async def test_a_start_is_expected_to_take_as_long_as_the_last_one_took(v: Voicewell) -> None:
    v.ready_in = 120
    await (await v.host("Enoch")).starts(FIRST)
    await v.until(3)

    sam = await v.host("Sam")
    sams = await sam.starts(SECOND)
    assert await sam.follows(SECOND) == OnItsWay(sams, "renting", elapsed_seconds=0, expected_seconds=120)


@on_an_evening
async def test_however_often_start_is_tapped_one_gpu_is_rented(v: Voicewell) -> None:
    host = await v.host()
    first, again, elsewhere = await asyncio.gather(host.starts(FIRST), host.starts(FIRST), host.starts(SECOND))
    assert first == again == YourSession(hosting=True, guest_key=first.guest_key, group_name=MadeName("Book club"))
    assert elsewhere == replace(first, hosting=False)
    by_invite = asks.StartSession(host.sign_in, host.group.id, HostKey(first.guest_key))
    assert await host.is_refused(asks.START_SESSION, by_invite)

    await v.passes(minutes=2)
    await host.ends(FIRST)
    await v.passes(minutes=2)
    assert await host.starts(FIRST) == first
    await v.passes(minutes=2)
    assert len(v.runpod.gpus) == 1
    assert v.runpod.still_rented == []


@pytest.mark.parametrize("lost_to", ["the network", "a restart"])
@on_an_evening
async def test_a_start_goes_on_though_runpods_answer_to_the_rental_is_lost(v: Voicewell, lost_to: str) -> None:
    host = await v.host()
    v.runpod.takes(lambda ask: 20 if ask == "rent" else 0)
    if lost_to == "the network":
        v.runpod.meets(lambda ask: Trouble.ANSWER_LOST if ask == "rent" else None)
    hosts = await host.starts(FIRST)
    await v.until(0, seconds=15)
    if lost_to == "a restart":
        await v.closes()
        await v.opens()
    await v.until(3)

    assert await host.follows(FIRST) == Ready(hosts, f"https://{v.runpod.gpus[0].name}.voicewell.test")
    v.sessions[0].ends()
    await v.until(6)
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["started_at"], receipt["total"]) == (at(0, seconds=10), "$0.03")
    assert len(v.runpod.gpus) == 1
    assert v.runpod.still_rented == []


@on_an_evening
async def test_a_start_goes_on_though_the_front_desk_restarts_before_it_asks_for_a_gpu(v: Voicewell) -> None:
    host = await v.host()
    hosts = await host.starts(FIRST)
    await v.closes()
    assert v.runpod.gpus == []
    await v.opens()
    await v.until(3)

    assert await host.follows(FIRST) == Ready(hosts, f"https://{v.runpod.gpus[0].name}.voicewell.test")
    assert len(v.runpod.gpus) == 1


@on_an_evening
async def test_a_session_that_ends_before_its_gpu_is_listed_costs_nothing_past_its_end(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = 20
    v.runpod.meets(lambda ask: Trouble.ANSWER_LOST if ask == "rent" else None)
    v.runpod.shows(lambda gpu: gpu if v.clock.now() >= at(1, seconds=35) else None)
    await host.starts(FIRST)
    await v.until(1, seconds=30)
    v.sessions[0].ends()
    await v.until(6)

    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["ended_at"], receipt["total"]) == (at(1, seconds=30), "$0.02")
    assert v.runpod.still_rented == []


TOO_DEAR = Card("NVIDIA RTX PRO 5000 Blackwell", Decimal("1.0001"), 48, "NVIDIA")


@pytest.mark.parametrize(
    "goes_wrong",
    [
        lambda v: v.runpod.has_free(lambda card: card == TOO_DEAR),
        lambda v: v.runpod.meets(lambda ask: Trouble.REFUSED if ask == "rent" else None),
        lambda v: v.runpod.meets(lambda _ask: Trouble.NOT_REACHED),
        lambda v: v.cloudflare.fails(lambda: True),
    ],
    ids=["none free", "refused", "RunPod out of reach", "no tunnel"],
)
@on_an_evening
async def test_a_start_that_gets_no_gpu_fails_costs_nothing_and_leaves_nothing(
    v: Voicewell, goes_wrong: Callable[[Voicewell], None]
) -> None:
    v.runpod.offers(TOO_DEAR, A5000)
    host = await v.host()
    goes_wrong(v)
    hosts = await host.starts(FIRST)
    await v.until(3)
    v.runpod.meets(lambda _ask: None)
    v.cloudflare.fails(lambda: False)

    assert isinstance(await host.follows(FIRST), StartFailed)
    assert isinstance(await Page(v).follows(hosts.guest_key), StartFailed)
    assert await host.receipt(FIRST) is None
    refunded = await host.refunds()
    assert isinstance(refunded, asks.AccountShown)
    assert (refunded.credits, refunded.receipts) == ("$5.00", ())
    await v.until(65)
    assert v.runpod.gpus == []
    assert v.cloudflare.tunnels == {}


@on_an_evening
async def test_a_start_needs_credits_for_10_minutes_on_the_cheapest_card_with_a_gpu_free(v: Voicewell) -> None:
    ada = Card("NVIDIA RTX 2000 Ada", Decimal("0.24"), 16, "NVIDIA")
    a4000 = Card("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
    v.runpod.offers(A5000, a4000, ada)
    v.runpod.has_free(lambda card: card != ada)
    host = await v.host(gift="0.14")
    hosts = await host.starts(FIRST)
    await v.passes(seconds=1)

    refused = await host.follows(FIRST)
    assert isinstance(refused, StartFailed)
    assert amounts(refused.why) == ["$0.15", "$0.14"]
    guests = await Page(v).follows(hosts.guest_key)
    assert isinstance(guests, StartFailed)
    assert amounts(guests.why) == []
    await v.passes(minutes=3)
    assert (v.runpod.gpus, v.cloudflare.tunnels) == ([], {})

    v.owner_runs("gift", "enoch@voicewell.test", "0.01", "the cent short")
    await host.starts(SECOND)
    await v.passes(seconds=1)
    assert [gpu.card for gpu in v.runpod.gpus] == [a4000]


@on_an_evening
async def test_a_host_who_can_afford_no_session_keeps_no_one_else_out(v: Voicewell) -> None:
    payer, broke = await v.host("Enoch"), await v.host("Sam", gift="0.10")
    v.owner_runs("cap", "1")
    v.cloudflare.takes(lambda: 5)
    refused = await broke.starts(FIRST)
    assert (await payer.starts(SECOND)).hosting
    third = a_key("third")
    await broke.starts(third)
    for key in (FIRST, third):
        told = await broke.follows(key)
        assert isinstance(told, StartFailed)
        assert amounts(told.why) == ["$0.10"]
    assert await broke.starts(FIRST) == refused
    await v.passes(seconds=30)

    assert [gpu.settings["HOST_KEY"] for gpu in v.runpod.gpus] == [SECOND]
    assert [*v.cloudflare.tunnels] == [v.runpod.gpus[0].name]
    account = await broke.account()
    assert (account.credits, account.receipts) == ("$0.10", ())


@on_an_evening
async def test_a_start_not_ready_in_10_minutes_fails_is_paid_for_and_loses_its_gpu(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST)
    await v.until(4)
    await v.closes()
    await v.until(5, seconds=10)
    await v.opens()

    await v.until(9, seconds=59)
    assert isinstance(await host.follows(FIRST), OnItsWay)
    await v.until(10, seconds=15)
    assert isinstance(await host.follows(FIRST), StartFailed)
    assert await host.receipt(FIRST) == a_receipt(
        at(10),
        start_up_minutes=10,
        start_up_cost="$0.10",
        session_minutes=0,
        session_cost="$0.00",
        total="$0.10",
        credits_before="$5.00",
        credits_after="$4.90",
    )
    assert v.runpod.still_rented == []
    assert v.cloudflare.tunnels == {}


@on_an_evening
async def test_a_session_that_got_ready_while_the_front_desk_was_down_is_not_cut_off_at_10_minutes(
    v: Voicewell,
) -> None:
    host = await v.host()
    v.ready_in = 180
    hosts = await host.starts(FIRST)
    await v.until(1)
    await v.closes()
    await v.until(10, seconds=30)
    await v.opens()
    await v.until(10, seconds=45)

    assert await host.follows(FIRST) == Ready(hosts, f"https://{v.runpod.gpus[0].name}.voicewell.test")
    await v.until(20)
    assert v.sessions[0].told_to_end_at is None
    assert len(v.runpod.still_rented) == 1


@pytest.mark.parametrize("answer", ["comes late", "is lost, and the GPU isn't listed yet"])
@on_an_evening
async def test_a_start_cancelled_while_its_gpu_is_still_being_rented_costs_nothing_and_ends_it(
    v: Voicewell, answer: str
) -> None:
    host = await v.host()
    if answer == "comes late":
        v.runpod.takes(lambda ask: 20 if ask == "rent" else 0)
    else:
        v.runpod.meets(lambda ask: Trouble.ANSWER_LOST if ask == "rent" else None)
        v.runpod.shows(lambda gpu: gpu if v.clock.now() >= at(0, seconds=30) else None)
    hosts = await host.starts(FIRST)
    await v.until(0, seconds=12)
    assert await host.follows(FIRST) == OnItsWay(hosts, "renting", elapsed_seconds=12, expected_seconds=180)
    await host.ends(FIRST)
    assert await host.follows(FIRST) == SessionOver(was_live=False)

    await v.until(1)
    assert len(v.runpod.gpus) == 1
    assert v.runpod.still_rented == []
    assert v.cloudflare.tunnels == {}
    account = await host.account()
    assert (account.credits, account.receipts) == ("$5.00", ())


@on_an_evening
async def test_a_cancelled_start_costs_the_minutes_begun_though_its_gpu_takes_long_to_end(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST)
    await v.until(2, seconds=30)
    v.runpod.meets(lambda _ask: Trouble.NOT_REACHED)
    await host.ends(FIRST)
    receipt = a_receipt(
        at(2, seconds=30),
        start_up_minutes=3,
        start_up_cost="$0.03",
        session_minutes=0,
        session_cost="$0.00",
        total="$0.03",
        credits_before="$5.00",
        credits_after="$4.97",
    )
    assert await host.receipt(FIRST) == receipt

    await v.passes(minutes=5)
    await v.closes()
    await v.opens()
    await v.passes(minutes=5)
    assert len(v.runpod.still_rented) == 1
    v.runpod.meets(lambda _ask: None)
    v.runpod.shows(lambda _gpu: None)
    await v.passes(minutes=1)
    v.runpod.shows(lambda gpu: gpu)
    await v.passes(minutes=1)
    assert v.runpod.still_rented == []
    assert v.cloudflare.tunnels == {}
    assert await host.receipt(FIRST) == receipt
    assert (await host.account()).credits == "$4.97"


@on_an_evening
async def test_our_code_goes_only_to_the_gpu_of_a_session_that_is_starting(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = 180
    await host.starts(FIRST)
    await v.until(1)
    secret = v.sessions[0].order.session_secret
    given = await v.fetches_the_code(secret)
    refused = [await v.fetches_the_code(Key("made-up"))]
    await v.until(4)
    refused.append(await v.fetches_the_code(secret))
    await host.ends(FIRST)
    await v.until(8)
    refused.append(await v.fetches_the_code(secret))

    with tarfile.open(fileobj=io.BytesIO(given.content)) as code:
        assert {"pyproject.toml", "uv.lock", "src/voicewell/session/main.py"} <= {*code.getnames()}
    assert [(answer.status_code, answer.content) for answer in refused] == [(401, b"")] * 3


@pytest.mark.parametrize(
    ("fetching", "session", "stays"),
    [("true", "true", None), ("true", "false", 90), ("false", "true", 90)],
)
@on_an_evening
async def test_a_sessions_gpu_opens_its_tunnel_to_the_session_and_stays_only_after_failing(
    v: Voicewell, tmp_path: Path, *, fetching: str, session: str, stays: int | None
) -> None:
    await (await v.host()).starts(FIRST)
    await v.until(1)
    (gpu,) = v.runpod.gpus
    code = await v.fetches_the_code(Key(gpu.settings["SESSION_SECRET"]))
    (tmp_path / "code.tar.gz").write_bytes(code.content)

    assert stay_after_the_start_script(gpu, tmp_path, fetching=fetching, session=session) == stays


def stay_after_the_start_script(gpu: FakeGpu, machine: Path, *, fetching: str, session: str) -> int | None:
    for program, does in {
        "curl": f'[[ $* != *"$CODE_ADDRESS" ]] || {{ {fetching} && cat "$HOME/code.tar.gz"; }}',
        "uv": "",
        "chmod": "",
        "cloudflared": '[[ $* == tunnel*run ]] && touch "$HOME/tunnel"',
        "sleep": 'echo "$1" > "$HOME/stayed"',
        "python3": f"""case "$*" in
          *"session.main import main; main()")
            until [[ -e $HOME/tunnel ]]; do /bin/sleep 0.01; done
            [[ -e $PYTHONPATH/voicewell/session/main.py ]] && {session} ;;
        esac""",
    }.items():
        (machine / program).write_text(f"#!/bin/bash\n{does}\n")
        (machine / program).chmod(0o755)
    subprocess.run(
        ["bash", "-c", gpu.start_script],
        env={**gpu.settings, "PATH": f"{machine}:{os.environ['PATH']}", "HOME": str(machine)},
        timeout=20,
        check=False,
    )
    stayed = machine / "stayed"
    return int(stayed.read_text()) if stayed.exists() else None


@on_an_evening
async def test_a_session_saved_by_an_older_front_desk_goes_on_and_ends(v: Voicewell, tmp_path: Path) -> None:
    host = await v.host()
    hosts = await host.starts(FIRST)
    v.cloudflare.serves(lambda _name: False)
    await v.until(1, seconds=40)
    await _was_saved_as(v, tmp_path, now=b'"nearly_ready"', before=b'"setting_up"')
    assert await host.follows(FIRST) == OnItsWay(hosts, "renting", elapsed_seconds=100, expected_seconds=180)
    v.cloudflare.serves(v.is_served)
    await v.until(3)
    assert isinstance(await host.follows(FIRST), Ready)

    await host.ends(FIRST)
    await _was_saved_as(v, tmp_path, now=b'"asked_to_end"', before=b'"leaving"')
    await v.until(6)
    assert [receipt.group for receipt in (await host.account()).receipts] == ["Book club"]
    assert [gpu.ended_at is not None for gpu in v.runpod.gpus] == [True]


async def _was_saved_as(v: Voicewell, folder: Path, *, now: bytes, before: bytes) -> None:
    await v.closes()
    file = folder / "front_desk.sqlite3"
    with closing(sqlite3.connect(file, isolation_level=None)) as disk:
        disk.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    saved = file.read_bytes()
    assert now in saved
    file.write_bytes(saved.replace(now, before.ljust(len(now))))
    await v.opens()
