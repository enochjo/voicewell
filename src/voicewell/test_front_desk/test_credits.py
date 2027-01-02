import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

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

    await v.told_by_stripe(v.stripe.pay(await host.opens_checkout(1)))
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$9.93", "$9.93")


@on_an_evening
async def test_each_offer_gives_exactly_the_credits_it_shows_once_per_payment_for_a_fee_on_top(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    assert money_in(await page.account()).buy_offers == (
        BuyOffer("$6", "$5"),
        BuyOffer("$12", "$10"),
        BuyOffer("$24", "$20"),
        BuyOffer("$60", "$50"),
    )
    address = await page.opens_checkout(1)
    assert [opened.price_cents for opened in v.stripe.checkouts.values()] == [1200]
    for no_offer in (4, -1):
        assert await page.opens_checkout(no_offer) == asks.NOT_FOR_SALE
    assert len(v.stripe.checkouts) == 1

    called = v.stripe.pay(address)
    await v.told_by_stripe(replace(called, headers=dict.fromkeys(called.headers, "made up")))
    assert money_in(await page.account()).credits == "$0.00"
    assert [await v.told_by_stripe(called) for _ in range(2)] == [200, 200]
    for offer, brings_credits_to in ((0, "$15.00"), (2, "$35.00"), (3, "$85.00")):
        await buys(v, page, offer)
        account = await page.account()
        assert (money_in(account).credits, money_in(account).refundable) == (brings_credits_to, brings_credits_to)
    assert [opened.price_cents for opened in v.stripe.checkouts.values()] == [1200, 600, 2400, 6000]


@on_an_evening
async def test_credits_bought_at_older_prices_and_charges_for_sessions_since_erased_still_count(
    v: Voicewell, tmp_path: Path
) -> None:
    host = await v.signed_in("Enoch")
    with closing(sqlite3.connect(tmp_path / "front_desk.sqlite3")) as saved, saved:
        saved.execute("INSERT INTO payments VALUES ('pi_older', 1, 1000, 59, 94)")
        saved.execute(
            "INSERT INTO ledger VALUES "
            "(1, 1, '2026-01-01T00:00:00+00:00', 'bought', 847, 0, NULL, 'pi_older', NULL), "
            "(2, 1, '2026-01-01T00:00:00+00:00', 'gift', 100, 100, NULL, NULL, 'to try it'), "
            "(3, 1, '2026-01-01T00:00:00+00:00', 'session', -47, -47, 1, NULL, NULL)"
        )
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$9.00", "$8.47")
    await buys(v, host, 1)
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$19.00", "$18.47")


@on_an_evening
async def test_while_stripe_takes_test_cards_only_the_owner_may_buy(v: Voicewell) -> None:
    v.stripe.test_mode = True
    stranger, owner = await v.signed_in("Sam"), await v.signed_in("Owner")

    assert money_in(await stranger.account()).buy_offers == ()
    assert await stranger.opens_checkout(1) == asks.NOT_FOR_SALE
    assert v.stripe.checkouts == {}
    assert [offer.pays for offer in money_in(await owner.account()).buy_offers] == ["$6", "$12", "$24", "$60"]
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
    await buys(v, host, 1)
    await buys(v, host, 0)
    await host.starts(FIRST)
    await v.until(20)
    assert await host.refunds("$15.00") == asks.EndSessionFirst()
    assert await host.deletes_the_account("$15.00") == asks.EndSessionFirst()
    await v.until(30)
    v.sessions[0].ends()
    await v.passes(minutes=1)
    assert v.stripe.refunds == {}
    v.owner_runs("gift", "enoch@voicewell.test", "1", "another")

    assert money_in(await host.account()).refundable == "$14.90"
    refunded = await host.refunds("$14.90")
    await v.passes(minutes=1)
    assert v.stripe.refunds == {"pi_2": [500], "pi_1": [990]}
    assert isinstance(refunded, page_asks.AccountShown)
    assert (money_in(refunded).credits, money_in(refunded).refundable, money_in(refunded).refunded) == (
        "$1.00",
        None,
        "$14.90",
    )
    assert await host.refunds("$14.90") == asks.RefundableChanged(refunded)
    await v.passes(minutes=61)
    assert v.stripe.refunds == {"pi_2": [500], "pi_1": [990]}


@on_an_evening
@pytest.mark.parametrize("changed_by", ["a payment", "a session's cost"])
async def test_a_refund_is_of_the_amount_confirmed_or_of_nothing(v: Voicewell, changed_by: str) -> None:
    host = await v.host(gift="0.20")
    await buys(v, host, 1)
    confirmed = money_in(await host.account()).refundable
    assert confirmed == "$10.00"
    if changed_by == "a payment":
        await buys(v, host, 0)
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
    assert now == ("$15.00" if changed_by == "a payment" else "$9.90")

    assert isinstance(await host.refunds(now), page_asks.AccountShown)
    await v.passes(minutes=1)
    assert v.stripe.refunds == ({"pi_2": [500], "pi_1": [1000]} if changed_by == "a payment" else {"pi_1": [990]})


@on_an_evening
async def test_a_page_opened_before_a_refund_named_its_amount_has_nothing_refunded(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1)

    without_it = json.dumps({"kind": "refund", "sign_in": page.sign_in})
    answer = await Line(v).asks("POST", path=asks.REFUND.path, body=without_it, headers={})
    assert answer.status_code == httpx2.codes.BAD_REQUEST
    await v.passes(minutes=61)
    assert v.stripe.refunds == {}


@on_an_evening
async def test_a_refund_is_shown_until_it_has_had_time_to_reach_the_card(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1)
    await page.refunds("$10.00")
    await buys(v, page, 0)
    money = money_in(await page.account())
    assert (money.refundable, money.refunded, money.refund_days) == ("$5.00", "$10.00", 10)

    await v.passes(minutes=9 * 24 * 60)
    assert money_in(await page.account()).refunded == "$10.00"
    await v.passes(minutes=24 * 60)
    assert money_in(await page.account()).refunded is None


@on_an_evening
async def test_a_refund_stripe_makes_late_is_shown_until_it_too_has_had_time_to_reach_the_card(v: Voicewell) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1)
    v.stripe.goes_out_of_reach()
    await page.refunds("$10.00")
    await v.passes(minutes=11 * 24 * 60)
    assert money_in(await page.account()).refunded == "$10.00"

    v.stripe.answers_again()
    await v.passes(minutes=9 * 24 * 60)
    assert v.stripe.refunds == {"pi_1": [1000]}
    assert money_in(await page.account()).refunded == "$10.00"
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


@on_an_evening
async def test_what_a_session_gives_back_goes_to_bought_credits_first_then_gifts(v: Voicewell) -> None:
    host = await v.host(gift="0.20")
    await buys(v, host, 1)
    await host.starts(FIRST)
    await v.until(18, seconds=25)
    v.sessions[0].line.cut = True
    await v.until(18, seconds=30)
    v.sessions[0].ends()
    await v.until(21, seconds=30)
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$9.98", "$9.98")
    v.sessions[0].line.cut = False
    await v.until(21, seconds=35)
    account = await host.account()
    assert (money_in(account).credits, money_in(account).refundable) == ("$10.01", "$10.00")
    assert amounts(v.owner_runs("accounts")) == ["$10.01", "$0.01"]


@pytest.mark.parametrize("failing", ["never reached", "made, but its answer lost"])
@pytest.mark.parametrize("asked", ["a refund", "a deletion"])
@on_an_evening
async def test_money_asked_back_is_refunded_exactly_once_though_stripe_fails(
    v: Voicewell, failing: str, asked: str
) -> None:
    page = await v.signed_in("Sam")
    await buys(v, page, 1)
    if failing == "never reached":
        v.stripe.goes_out_of_reach()
    else:
        v.stripe.loses_its_answers()
    if asked == "a refund":
        account = await page.refunds("$10.00")
        assert isinstance(account, page_asks.AccountShown)
        assert (money_in(account).credits, money_in(account).refunded) == ("$0.00", "$10.00")
    else:
        assert await page.deletes_the_account("$10.00") == page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))
    await v.passes(seconds=1)
    whose, waits = v.owner_runs("accounts").splitlines()
    assert ("sam@voicewell.test" in whose) == (asked == "a refund")
    assert amounts(waits) == ["$10.00"]
    assert "pi_1" in waits

    await v.closes()
    await v.opens()
    await v.passes(minutes=61)
    v.stripe.answers_again()
    await v.passes(minutes=61)
    assert v.stripe.refunds == {"pi_1": [1000]}
    assert v.owner_runs("accounts").splitlines() == [whose]


@on_an_evening
async def test_deleting_an_account_refunds_it_and_all_of_what_is_paid_after(v: Voicewell) -> None:
    host = await v.host()
    await buys(v, host, 1)
    paid_late = await host.opens_checkout(0)

    assert await host.deletes_the_account("$10.00") == page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))
    await v.told_by_stripe(v.stripe.pay(paid_late))
    await v.passes(minutes=1)
    assert v.stripe.refunds == {"pi_1": [1000], "pi_2": [600]}


@on_an_evening
@pytest.mark.parametrize("shown", ["$10.00", None], ids=["another amount was shown", "none was shown"])
async def test_an_account_is_deleted_for_the_refund_it_was_shown_or_not_at_all(v: Voicewell, shown: str | None) -> None:
    host = await v.host()
    if shown is not None:
        await buys(v, host, 1)
    assert money_in(await host.account()).refundable == shown
    await buys(v, host, 0)
    before = await host.account()

    assert await host.deletes_the_account(shown) == asks.RefundableChanged(before)
    await v.passes(minutes=61)
    assert v.stripe.refunds == {}
    assert await host.account() == before

    now = money_in(before).refundable
    assert now == ("$5.00" if shown is None else "$15.00")
    assert await host.deletes_the_account(now) == page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))
    await v.passes(minutes=1)
    assert v.stripe.refunds == ({"pi_1": [500]} if shown is None else {"pi_2": [500], "pi_1": [1000]})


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

    assert await host.deletes_the_account(None) == page_asks.SignedOut(page_asks.ByGoogle("voicewell-client"))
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
