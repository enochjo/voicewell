import json
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from dataclasses import asdict, replace

import httpx2
import pytest

from voicewell.front_desk.faked import Line, money_in
from voicewell.front_desk.website import asks
from voicewell.hosting import page_asks
from voicewell.hosting.page_asks import BuyOffer
from voicewell.shared.desk_link import (
    HAIKU,
    HaikuUse,
    VoiceForgotten,
)
from voicewell.test_front_desk.evening import (
    ANN,
    BOB,
    FIRST,
    SECOND,
    Voicewell,
    a_receipt,
    amounts,
    at,
    buys,
    on_an_evening,
    voices_kept,
)


@on_an_evening
async def test_haikus_last_minute_may_take_credits_below_nothing_which_the_next_purchase_covers(v: Voicewell) -> None:
    host = await v.host(gift="0.20")
    await host.starts(FIRST)
    await v.until(1, seconds=55)
    v.sessions[0].haiku = HaikuUse(HAIKU, 1_000_000, 300_000)
    await v.until(3)
    assert v.sessions[0].told_to_end_at == at(2)
    assert money_in(await host.account()).credits == "-$0.07"

    await v.told_by_stripe(v.stripe.pay(await host.opens_checkout(1), fee_cents=59))
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$8.40", "$8.40")


@on_an_evening
async def test_buying_adds_what_is_left_after_stripes_real_fee_and_the_cut_once_per_payment(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    assert money_in(await page.account()).buy_offers == (
        BuyOffer("$5", "$4.10"),
        BuyOffer("$10", "$8.47"),
        BuyOffer("$20", "$17.21"),
        BuyOffer("$50", "$43.43"),
    )
    address = await page.opens_checkout(1)
    assert [cents for _account, cents in v.stripe.checkouts.values()] == [1000]
    for no_offer in (4, -1):
        assert await page.opens_checkout(no_offer) == asks.NOT_FOR_SALE
    assert len(v.stripe.checkouts) == 1

    called = v.stripe.pay(address, fee_cents=74)
    await v.told_by_stripe(replace(called, headers=dict.fromkeys(called.headers, "made up")))
    assert money_in(await page.account()).credits == "$0.00"
    assert [await v.told_by_stripe(called) for _ in range(2)] == [200, 200]
    account = await page.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$8.33", "$8.33")


@on_an_evening
async def test_while_stripe_takes_test_cards_only_the_owner_may_buy(v: Voicewell) -> None:
    v.stripe.test_mode = True
    stranger, owner = await v.signed_in("Sam"), await v.signed_in("Owner")

    assert money_in(await stranger.account()).buy_offers == ()
    assert await stranger.opens_checkout(1) == asks.NOT_FOR_SALE
    assert v.stripe.checkouts == {}
    assert [offer.pays for offer in money_in(await owner.account()).buy_offers] == ["$5", "$10", "$20", "$50"]
    assert await owner.opens_checkout(1) in v.stripe.checkouts


@on_an_evening
async def test_the_tab_opened_to_buy_says_when_they_are_signed_out_or_stripe_cant_be_reached(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    v.stripe.goes_out_of_reach()
    assert await page.opens_checkout(1) == asks.STRIPE_UNREACHED
    v.stripe.answers_again()
    assert await page.opens_checkout(1) in v.stripe.checkouts

    await page.ask(page_asks.SIGN_OUT, page_asks.SignOut(page.sign_in))
    assert await page.opens_checkout(1) == asks.SIGNED_OUT


@on_an_evening
async def test_a_refund_returns_the_unspent_bought_credits_newest_purchase_first_and_no_gift(v: Voicewell) -> None:
    host = await v.host(gift="0.20")
    await buys(v, host, 1, fee_cents=59)
    await buys(v, host, 0, fee_cents=45)
    await host.starts(FIRST)
    await v.until(20)
    assert await host.refunds("$12.57") == asks.EndSessionFirst()
    assert await host.deletes_the_account() == asks.EndSessionFirst()
    await v.until(30)
    v.sessions[0].ends()
    await v.passes(minutes=1)
    assert v.stripe.refunds == {}
    v.owner_runs("gift", "enoch@voicewell.test", "1", "another")

    assert money_in(await host.account()).refundable == "$12.47"
    refunded = await host.refunds("$12.47")
    await v.passes(minutes=1)
    assert v.stripe.refunds == {"pi_2": [410], "pi_1": [837]}
    assert isinstance(refunded, page_asks.AccountShown)
    assert (money_in(refunded).credits, money_in(refunded).refundable, money_in(refunded).refunded) == (
        "$1.00",
        None,
        "$12.47",
    )
    assert await host.refunds("$12.47") == asks.RefundableChanged(refunded)
    await v.passes(minutes=61)
    assert v.stripe.refunds == {"pi_2": [410], "pi_1": [837]}


@on_an_evening
@pytest.mark.parametrize("changed_by", ["a payment", "a session's cost"])
async def test_a_refund_is_of_the_amount_confirmed_or_of_nothing(v: Voicewell, changed_by: str) -> None:
    host = await v.host(gift="0.20")
    await buys(v, host, 1, fee_cents=59)
    confirmed = money_in(await host.account()).refundable
    assert confirmed == "$8.47"
    if changed_by == "a payment":
        await buys(v, host, 0, fee_cents=45)
    else:
        await host.starts(FIRST)
        await v.until(30)
        v.sessions[0].ends()
        await v.passes(minutes=1)

    answer = await host.refunds(confirmed)
    await v.passes(minutes=61)
    assert v.stripe.refunds == {}
    assert answer == asks.RefundableChanged(await host.account())
    now = money_in(answer.account).refundable
    assert now == ("$12.57" if changed_by == "a payment" else "$8.37")

    assert isinstance(await host.refunds(now), page_asks.AccountShown)
    await v.passes(minutes=1)
    assert v.stripe.refunds == ({"pi_2": [410], "pi_1": [847]} if changed_by == "a payment" else {"pi_1": [837]})


@on_an_evening
async def test_a_page_opened_before_a_refund_named_its_amount_has_nothing_refunded(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1, fee_cents=59)

    without_it = json.dumps({"kind": "refund", "sign_in": page.sign_in})
    answer = await Line(v).asks("POST", path=asks.REFUND.path, body=without_it, headers={})
    assert answer.status_code == httpx2.codes.BAD_REQUEST
    await v.passes(minutes=61)
    assert v.stripe.refunds == {}


@on_an_evening
async def test_a_refund_is_shown_until_it_has_had_time_to_reach_the_card(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1, fee_cents=59)
    await page.refunds("$8.47")
    await buys(v, page, 0, fee_cents=45)
    money = money_in(await page.account())
    assert (money.refundable, money.refunded, money.refund_days) == ("$4.10", "$8.47", 10)

    await v.passes(minutes=9 * 24 * 60)
    assert money_in(await page.account()).refunded == "$8.47"
    await v.passes(minutes=24 * 60)
    assert money_in(await page.account()).refunded is None


@on_an_evening
async def test_a_refund_stripe_makes_late_is_shown_until_it_too_has_had_time_to_reach_the_card(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1, fee_cents=59)
    v.stripe.goes_out_of_reach()
    await page.refunds("$8.47")
    await v.passes(minutes=11 * 24 * 60)
    assert money_in(await page.account()).refunded == "$8.47"

    v.stripe.answers_again()
    await v.passes(minutes=9 * 24 * 60)
    assert v.stripe.refunds == {"pi_1": [847]}
    assert money_in(await page.account()).refunded == "$8.47"
    await v.passes(minutes=24 * 60 + 61)
    assert money_in(await page.account()).refunded is None


@on_an_evening
async def test_what_the_tokens_cost_adds_up_to_the_translation(v: Voicewell) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5)
    v.sessions[0].haiku = HaikuUse(HAIKU, 240_000, 22_000)
    v.sessions[0].ends()
    await v.until(6)

    (receipt,) = money_in(await host.account()).receipts
    assert (receipt.input_cost, receipt.output_cost, receipt.translation_cost) == ("$0.02", "$0.02", "$0.04")


@pytest.mark.parametrize(
    ("added_later", "models"),
    [
        ({}, None),
        ({"speech_models": None}, None),
        ({"speech_models": {"kind": "speech_models", "ctc": "7B", "llm": "3B"}}, {"ctc": "7B", "llm": "3B"}),
        ({"speech_models": None, "input_cost": "", "output_cost": ""}, None),
    ],
    ids=["before the Sizes", "with no Sizes", "with Sizes", "with token costs left empty"],
)
@on_an_evening
async def test_a_receipt_an_older_front_desk_saved_still_shows_the_same(
    v: Voicewell, added_later: Mapping[str, object], models: Mapping[str, str] | None
) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(5)
    v.sessions[0].ends()
    await v.until(6)
    saved = {
        "kind": "receipt",
        "group": "Book club",
        "started_at": "2026-01-01T00:00:00.000+00:00",
        "ended_at": "2026-01-01T01:11:30.000+00:00",
        "graphics_card": "RTX A5000",
        "hourly_price": "$0.58",
        "start_up_minutes": 2,
        "start_up_cost": "$0.02",
        "session_minutes": 70,
        "session_cost": "$0.68",
        "translator": "Haiku 5.5",
        "input_tokens": 240_000,
        "input_price": "$0.10",
        "output_tokens": 22_000,
        "output_price": "$0.50",
        "translation_cost": "$0.04",
        "total": "$0.74",
        "credits_before": "$0.70",
        "credits_after": "-$0.04",
        "out_of_credits": True,
    }
    with closing(sqlite3.connect(v.outside.disk / "front_desk.sqlite3", isolation_level=None)) as disk:
        disk.execute("UPDATE tabs SET kept = ?", (json.dumps({**saved, **added_later}),))

    receipt = a_receipt(
        at(71, seconds=30),
        hourly_price="$0.58",
        start_up_minutes=2,
        start_up_cost="$0.02",
        session_minutes=70,
        session_cost="$0.68",
        input_tokens=240_000,
        output_tokens=22_000,
        input_cost="$0.02",
        output_cost="$0.02",
        translation_cost="$0.04",
        total="$0.74",
        credits_before="$0.70",
        credits_after="-$0.04",
        out_of_credits=True,
        speech_models=models,
    )
    assert await host.receipt(FIRST) == receipt
    assert [asdict(each) for each in money_in(await host.account()).receipts] == [receipt]


@on_an_evening
async def test_what_a_session_gives_back_goes_to_bought_credits_first_then_gifts(v: Voicewell) -> None:
    host = await v.host(gift="0.20")
    await buys(v, host, 1, fee_cents=59)
    await host.starts(FIRST)
    await v.until(18, seconds=25)
    v.sessions[0].line.cut = True
    await v.until(18, seconds=30)
    v.sessions[0].ends()
    await v.until(21, seconds=30)
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$8.45", "$8.45")
    v.sessions[0].line.cut = False
    await v.until(21, seconds=35)
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$8.48", "$8.47")
    assert amounts(v.owner_runs("accounts")) == ["$8.48", "$0.01"]


@pytest.mark.parametrize("failing", ["never reached", "made, but its answer lost"])
@pytest.mark.parametrize("asked", ["a refund", "a deletion"])
@on_an_evening
async def test_money_asked_back_is_refunded_exactly_once_though_stripe_fails(
    v: Voicewell, failing: str, asked: str
) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1, fee_cents=59)
    if failing == "never reached":
        v.stripe.goes_out_of_reach()
    else:
        v.stripe.loses_its_answers()
    if asked == "a refund":
        account = await page.refunds("$8.47")
        assert isinstance(account, page_asks.AccountShown)
        assert (money_in(account).credits, money_in(account).refunded) == ("$0.00", "$8.47")
    else:
        assert await page.deletes_the_account() == page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))
    await v.passes(seconds=1)
    whose, waits = v.owner_runs("accounts").splitlines()
    assert ("sam@voicewell.test" in whose) == (asked == "a refund")
    assert amounts(waits) == ["$8.47"]
    assert "pi_1" in waits

    await v.closes()
    await v.opens()
    await v.passes(minutes=61)
    v.stripe.answers_again()
    await v.passes(minutes=61)
    assert v.stripe.refunds == {"pi_1": [847]}
    assert v.owner_runs("accounts").splitlines() == [whose]


@on_an_evening
async def test_deleting_an_account_refunds_it_and_what_was_still_being_paid(v: Voicewell) -> None:
    host = await v.host()
    await buys(v, host, 1, fee_cents=59)
    paid_late = await host.opens_checkout(0)

    assert await host.deletes_the_account() == page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))
    await v.told_by_stripe(v.stripe.pay(paid_late, fee_cents=45))
    await v.passes(minutes=1)
    assert v.stripe.refunds == {"pi_1": [847], "pi_2": [410]}


@on_an_evening
async def test_deleting_an_account_leaves_nothing_of_it_to_whoever_signs_in_next(v: Voicewell) -> None:
    guest, host = await v.signed_in("Ann"), await v.host("Enoch")
    shared, alone = host.group, await host.makes("Family")
    invite = (await host.starts(FIRST)).guest_key
    await v.until(2)
    assert await guest.joins(invite) == asks.BecameAMember(shared)
    await v.sessions[0].front_desk.keep_voice(BOB)
    v.sessions[0].ends()
    await v.until(4)
    host.group = alone
    await host.starts(SECOND)
    await v.until(6)
    await v.sessions[1].front_desk.keep_voice(ANN)
    v.sessions[1].ends()
    await v.passes(seconds=1)

    assert await host.deletes_the_account() == page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))
    assert await host.ask(page_asks.SEE_ACCOUNT, page_asks.SeeAccount(host.sign_in)) == page_asks.SignedOut(
        page_asks.ByGoogle("voicewell-client")
    )
    assert await v.sessions[1].front_desk.keep_voice(replace(ANN, name="Anna")) == VoiceForgotten()
    assert (await guest.account()).groups == (shared,)

    for name in ("Sam", "Enoch"):
        newcomer = await v.signed_in(name)
        account = await newcomer.account()
        assert (
            account.groups,
            money_in(account).credits,
            money_in(account).refundable,
            money_in(account).receipts,
        ) == ((), "$0.00", None, ())
        await newcomer.makes("Family")
    assert voices_kept(v) == {1: ["Bob"], 3: [], 4: []}
    assert "enoch" not in v.owner_runs("accounts").splitlines()[-1]
    assert amounts(v.owner_runs("accounts").splitlines()[-1]) == ["$4.96", "$4.96"]


@on_an_evening
async def test_the_owner_gives_gifts_and_takes_back_what_is_unspent(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    await v.signed_in("Enoch")
    assert amounts(v.owner_runs("gift", "sam@voicewell.test", "$5", "for testing")) == ["$5.00", "$5.00"]
    v.owner_runs("gift", "sam@voicewell.test", "0.25", "a", "little", "more")
    assert [amounts(line) for line in v.owner_runs("accounts").splitlines()] == [["$5.25"] * 2, ["$0.00"] * 2]
    assert money_in(await page.account()).credits == "$5.25"
    assert money_in(await page.account()).refundable is None

    assert amounts(v.owner_runs("take-back", "sam@voicewell.test", "2", "too much")) == ["$2.00", "$3.25"]
    assert amounts(v.owner_runs("take-back", "sam@voicewell.test", "8", "by mistake")) == ["$3.25", "$0.00"]
    for amount in ("-1", "0.001", "nan"):
        with pytest.raises(SystemExit):
            v.owner_runs("gift", "sam@voicewell.test", amount, "no such amount")
    assert money_in(await page.account()).credits == "$0.00"
