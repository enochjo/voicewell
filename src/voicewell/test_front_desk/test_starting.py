import asyncio
import io
import os
import subprocess
import tarfile
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pytest

from voicewell.front_desk.faked import money_in
from voicewell.gpus.runpod.fake import CardWithoutDisk, FakeGpu, Trouble
from voicewell.hosting import page_asks
from voicewell.hosting.page_asks import (
    AllRoomsBusy,
    CardOffered,
    Hosting,
    OnItsWay,
    Ready,
    SessionOver,
    StartFailed,
    Visiting,
)
from voicewell.shared.desk_link import HostKey, SessionSecret
from voicewell.shared.settings import read_settings
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.tasks import started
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
    speech_models_offered_to,
)


@on_an_evening
async def test_a_session_gets_the_cheapest_card_of_nvidias_that_is_big_enough_and_free(v: Voicewell) -> None:
    cheapest = CardWithoutDisk("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
    v.runpod.offers(
        A5000,
        CardWithoutDisk("NVIDIA RTX 2000 Ada", Decimal("0.24"), 16, "NVIDIA"),
        cheapest,
        CardWithoutDisk("NVIDIA RTX A2000", Decimal("0.12"), 12, "NVIDIA"),
        CardWithoutDisk("AMD Radeon PRO W7800", Decimal("0.20"), 32, "AMD"),
    )
    v.runpod.has_free(lambda card: card.name != "NVIDIA RTX 2000 Ada")
    await (await v.host()).starts(FIRST)
    await v.passes(seconds=1)

    assert [gpu.card.name for gpu in v.runpod.gpus] == [cheapest.name]


BIGGEST = SpeechModels("7B", "7B")


@on_an_evening
async def test_the_sizes_a_host_chose_are_loaded_on_a_card_with_room_for_them_and_named_on_the_receipt(
    v: Voicewell,
) -> None:
    a40 = CardWithoutDisk("NVIDIA A40", Decimal("0.70"), 48, "NVIDIA")
    v.runpod.offers(CardWithoutDisk("NVIDIA RTX PRO 4500", Decimal("0.65"), 32, "NVIDIA"), a40, A5000)
    host = await v.host()
    await host.starts(FIRST, BIGGEST)
    await v.until(3)

    (gpu,) = v.runpod.gpus
    assert gpu.card == a40.with_disk(57)
    assert read_settings(gpu.settings, SpeechModels) == BIGGEST
    v.sessions[0].ends()
    await v.until(4)
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert receipt["speech_models"] == {"ctc": "7B", "llm": "7B"}
    assert "CTC 7B, LLM 7B" in v.owner_runs("receipts", "enoch@voicewell.test")


@on_an_evening
async def test_each_pair_of_sizes_is_offered_with_the_cards_that_can_run_it_cheapest_first(v: Voicewell) -> None:
    host = await v.host()
    v.runpod.offers(
        CardWithoutDisk("NVIDIA A40", Decimal("0.70"), 48, "NVIDIA"),
        CardWithoutDisk("NVIDIA GeForce RTX 3090", Decimal("0.50"), 24, "NVIDIA"),
        CardWithoutDisk("NVIDIA RTX 2000 Ada Generation", Decimal("0.24"), 16, "NVIDIA"),
        CardWithoutDisk("NVIDIA RTX PRO 5000 Blackwell", Decimal("0.9951"), 48, "NVIDIA"),
        CardWithoutDisk("NVIDIA RTX A2000", Decimal("0.12"), 6, "NVIDIA"),
        CardWithoutDisk("AMD Radeon PRO W7800", Decimal("0.20"), 32, "AMD"),
    )
    offered = await speech_models_offered_to(host)
    cards = {(pair.speech_models.ctc, pair.speech_models.llm): pair.cards for pair in offered.pairs}
    ada, rtx_3090, a40 = (
        CardOffered("RTX 2000 Ada", 16, "$0.25"),
        CardOffered("RTX 3090", 24, "$0.51"),
        CardOffered("A40", 48, "$0.71"),
    )
    assert offered.usual == SpeechModels("3B", "1B")
    assert len(cards) == 4 * 4
    assert cards["3B", "1B"] == (ada, rtx_3090, a40)
    assert cards["3B", "3B"] == (rtx_3090, a40)
    assert cards["7B", "7B"] == (CardOffered("A40", 48, "$0.71"),)


@on_an_evening
async def test_cards_that_look_the_same_to_a_host_are_listed_once(v: Voicewell) -> None:
    host = await v.host()
    v.runpod.offers(
        CardWithoutDisk("NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb", Decimal("0.690"), 24, "NVIDIA"),
        CardWithoutDisk(
            "NVIDIA RTX PRO 6000 Blackwell Workstation Edition MIG 1g.24gb", Decimal("0.691"), 24, "NVIDIA"
        ),
        CardWithoutDisk("NVIDIA RTX PRO 6000 Blackwell Server Edition MIG 2g.48gb", Decimal("0.90"), 48, "NVIDIA"),
    )
    offered = await speech_models_offered_to(host)
    assert offered.pairs[0].cards == (
        CardOffered("RTX PRO 6000 MIG", 24, "$0.70"),
        CardOffered("RTX PRO 6000 MIG", 48, "$0.91"),
    )


@pytest.mark.parametrize("runpod", ["out of reach", "slow"])
@on_an_evening
async def test_sizes_can_be_chosen_and_started_though_runpod_gives_no_catalog(v: Voicewell, runpod: str) -> None:
    host = await v.host()
    if runpod == "slow":
        v.runpod.takes(lambda ask: 60 if ask == "cards" else 0)
    else:
        v.runpod.meets(lambda _ask: Trouble.NOT_REACHED)
    offering = started(speech_models_offered_to(host))
    await v.passes(seconds=6)
    assert {pair.cards for pair in offering.result().pairs} == {()}

    v.runpod.meets(lambda _ask: None)
    assert isinstance(await host.starts(FIRST, SpeechModels("300M", "300M")), Hosting)
    await v.passes(minutes=2)
    assert len(v.runpod.gpus) == 1


@on_an_evening
async def test_bigger_models_have_longer_to_download_before_a_start_fails(v: Voicewell) -> None:
    v.runpod.offers(CardWithoutDisk("NVIDIA A40", Decimal("0.70"), 48, "NVIDIA"))
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST, BIGGEST)
    await v.until(15, seconds=59)
    assert isinstance(await host.follows(FIRST), OnItsWay)
    await v.until(16, seconds=15)
    failed = await host.follows(FIRST)
    assert isinstance(failed, StartFailed)
    assert "16 minutes" in failed.why
    assert v.runpod.still_rented == []


@on_an_evening
async def test_a_start_is_followed_until_the_session_answers_at_its_address(v: Voicewell) -> None:
    host, guest = await v.host(), Page(v)
    hosts = await host.starts(FIRST)
    guests = Visiting(hosts.guest_key, "Book club")
    v.cloudflare.serves(lambda _name: False)

    assert hosts == Hosting(FIRST, hosts.guest_key, "Book club", costs_credits=True)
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
    assert gpu.settings["TUNNEL_TOKEN"] == v.cloudflare.tunnels[gpu.name]
    assert gpu.stop_at == at(120)
    assert at(110) < order.end_by < at(119)


@on_an_evening
async def test_a_start_is_expected_to_take_as_long_as_the_last_one_with_the_same_models_took(v: Voicewell) -> None:
    v.ready_in = 120
    await (await v.host("Enoch")).starts(FIRST)
    await v.until(3)

    sam = await v.host("Sam")
    sams = await sam.starts(SECOND)
    assert await sam.follows(SECOND) == OnItsWay(sams, "renting", elapsed_seconds=0, expected_seconds=120)
    third = a_key("third")
    ann = await v.host("Ann")
    anns = await ann.starts(third, SpeechModels("300M", "300M"))
    assert await ann.follows(third) == OnItsWay(anns, "renting", elapsed_seconds=0, expected_seconds=180)


@on_an_evening
async def test_the_first_start_of_bigger_models_is_expected_to_take_longer_as_they_download_more(v: Voicewell) -> None:
    v.runpod.offers(CardWithoutDisk("NVIDIA A40", Decimal("0.70"), 48, "NVIDIA"))
    host = await v.host()
    hosts = await host.starts(FIRST, BIGGEST)

    assert await host.follows(FIRST) == OnItsWay(hosts, "renting", elapsed_seconds=0, expected_seconds=481)


@on_an_evening
async def test_however_often_start_is_tapped_one_gpu_is_rented(v: Voicewell) -> None:
    host = await v.host()
    first, again, elsewhere = await asyncio.gather(host.starts(FIRST), host.starts(FIRST), host.starts(SECOND))
    assert first == again == Hosting(FIRST, first.guest_key, "Book club", costs_credits=True)
    assert elsewhere == Visiting(first.guest_key, "Book club")
    by_invite = page_asks.StartSession(host.sign_in, host.group.id, HostKey(first.guest_key), None)
    assert await host.is_refused(page_asks.START_SESSION, by_invite)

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


@pytest.mark.parametrize("why", ["none free", "refused", "RunPod out of reach", "no tunnel"])
@on_an_evening
async def test_a_start_that_gets_no_gpu_fails_costs_nothing_and_leaves_nothing(
    v: Voicewell, why: Literal["none free", "refused", "RunPod out of reach", "no tunnel"]
) -> None:
    too_dear = CardWithoutDisk("NVIDIA RTX PRO 5000 Blackwell", Decimal("0.9951"), 48, "NVIDIA")
    v.runpod.offers(too_dear, A5000)
    host = await v.host()
    match why:
        case "none free":
            v.runpod.has_free(lambda card: card.name == too_dear.name)
        case "refused":
            v.runpod.meets(lambda ask: Trouble.REFUSED if ask == "rent" else None)
        case "RunPod out of reach":
            v.runpod.meets(lambda _ask: Trouble.NOT_REACHED)
        case "no tunnel":
            v.cloudflare.fails(lambda: True)
    hosts = await host.starts(FIRST)
    await v.until(3)
    v.runpod.meets(lambda _ask: None)
    v.cloudflare.fails(lambda: False)

    assert isinstance(await host.follows(FIRST), StartFailed)
    assert isinstance(await Page(v).follows(hosts.guest_key), StartFailed)
    assert await host.receipt(FIRST) is None
    refunded = await host.refunds("$0.00")
    assert isinstance(refunded, page_asks.AccountShown)
    assert (money_in(refunded).credits, money_in(refunded).receipts) == ("$5.00", ())
    await v.until(65)
    assert v.runpod.gpus == []
    assert v.cloudflare.tunnels == {}


@on_an_evening
async def test_no_card_free_and_no_place_left_say_the_same(v: Voicewell) -> None:
    host = await v.host()

    async def told() -> str:
        await host.starts(FIRST)
        await v.passes(seconds=1)
        failed = await host.follows(FIRST)
        assert isinstance(failed, StartFailed)
        return failed.why

    v.runpod.has_free(lambda _card: False)
    none_free = await told()
    v.owner_runs("cap", "0")
    asked = page_asks.StartSession(host.sign_in, host.group.id, SECOND, None)
    no_place = await host.ask(page_asks.START_SESSION, asked)
    v.owner_runs("cap", "1")

    assert isinstance(no_place, AllRoomsBusy)
    assert no_place.why == none_free


@on_an_evening
async def test_a_start_needs_credits_for_10_minutes_on_the_cheapest_card_with_a_gpu_free(v: Voicewell) -> None:
    ada = CardWithoutDisk("NVIDIA RTX 2000 Ada", Decimal("0.24"), 16, "NVIDIA")
    a4000 = CardWithoutDisk("NVIDIA RTX A4000", Decimal("0.25"), 16, "NVIDIA")
    v.runpod.offers(A5000, a4000, ada)
    v.runpod.has_free(lambda card: card.name != ada.name)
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
    assert [gpu.card.name for gpu in v.runpod.gpus] == [a4000.name]


@on_an_evening
async def test_a_start_of_bigger_models_needs_credits_for_all_the_minutes_it_may_take(v: Voicewell) -> None:
    v.runpod.offers(CardWithoutDisk("NVIDIA A40", Decimal("0.70"), 48, "NVIDIA"))
    host, broke = await v.host(gift="0.28"), await v.host("Sam", gift="0.10")
    await host.starts(FIRST, BIGGEST)
    await broke.starts(a_key("third"), BIGGEST)
    await v.passes(seconds=1)

    refused, unaffordable = await host.follows(FIRST), await broke.follows(a_key("third"))
    assert isinstance(refused, StartFailed)
    assert isinstance(unaffordable, StartFailed)
    assert amounts(refused.why) == ["$0.29", "$0.28"]
    assert "16 minutes" in refused.why
    assert "16 minutes" in unaffordable.why
    assert v.runpod.gpus == []

    v.owner_runs("gift", "enoch@voicewell.test", "0.01", "the cent short")
    v.ready_in = NEVER
    await host.starts(SECOND, BIGGEST)
    await v.passes(minutes=17)
    failed = await host.follows(SECOND)
    assert isinstance(failed, StartFailed)
    assert "Credits" not in failed.why


@on_an_evening
async def test_a_host_who_can_afford_no_session_keeps_no_one_else_out(v: Voicewell) -> None:
    payer, broke = await v.host("Enoch"), await v.host("Sam", gift="0.10")
    v.owner_runs("cap", "1")
    v.cloudflare.takes(lambda: 5)
    refused = await broke.starts(FIRST)
    assert isinstance(await payer.starts(SECOND), Hosting)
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
    assert (money_in(account).credits, money_in(account).receipts) == ("$0.10", ())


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
    assert (money_in(account).credits, money_in(account).receipts) == ("$5.00", ())


@on_an_evening
async def test_a_start_that_comes_after_its_own_end_begins_nothing(v: Voicewell) -> None:
    host = await v.host()
    await host.ends(FIRST)
    await host.starts(FIRST)
    assert await host.follows(FIRST) == SessionOver(was_live=False)
    await v.until(1)
    assert v.runpod.gpus == []

    await host.starts(SECOND)
    await v.until(3)
    assert isinstance(await host.follows(SECOND), Ready)
    await host.starts(FIRST)
    assert await host.follows(FIRST) == SessionOver(was_live=False)
    assert len(v.runpod.gpus) == 1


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
    assert money_in(await host.account()).credits == "$4.97"


@on_an_evening
async def test_our_code_goes_only_to_the_gpu_of_a_session_that_is_starting(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = 180
    await host.starts(FIRST)
    await v.until(1)
    secret = v.sessions[0].order.session_secret
    given = await v.fetches_the_code(secret)
    refused = [await v.fetches_the_code(SessionSecret("made-up"))]
    await v.until(4)
    refused.append(await v.fetches_the_code(secret))
    await host.ends(FIRST)
    await v.until(8)
    refused.append(await v.fetches_the_code(secret))

    with tarfile.open(fileobj=io.BytesIO(given.content)) as code:
        assert {"pyproject.toml", "uv.lock", "src/voicewell/session/main.py"} <= {*code.getnames()}
    assert [(answer.status_code, answer.content) for answer in refused] == [(401, b"")] * 3


@pytest.mark.parametrize(
    ("fails", "stays"), [(None, None), ("downloading early", None), ("fetching", 90), ("session", 90)]
)
@on_an_evening
async def test_a_sessions_gpu_opens_its_tunnel_to_the_session_and_stays_only_after_failing(
    v: Voicewell, tmp_path: Path, *, fails: str | None, stays: int | None
) -> None:
    await (await v.host()).starts(FIRST)
    await v.until(1)
    (gpu,) = v.runpod.gpus
    code = await v.fetches_the_code(SessionSecret(gpu.settings["SESSION_SECRET"]))
    (tmp_path / "code.tar.gz").write_bytes(code.content)

    assert stay_after_the_start_script(gpu, tmp_path, fails=fails) == stays


def stay_after_the_start_script(gpu: FakeGpu, machine: Path, *, fails: str | None) -> int | None:
    fetching, downloading, session = (
        "false" if step == fails else "true" for step in ("fetching", "downloading early", "session")
    )
    for program, does in {
        "curl": f'[[ $* != *"$CODE_ADDRESS" ]] || {{ {fetching} && cat "$HOME/code.tar.gz"; }}',
        "uv": "",
        "chmod": "",
        "cloudflared": '[[ $* == tunnel*run ]] && touch "$HOME/tunnel"',
        "sleep": 'echo "$1" > "$HOME/stayed"',
        "python3": f"""case "$*" in
          *model_files.py) {downloading} ;;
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
