import hashlib
import hmac
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta

import httpx2

from voicewell.front_desk.credits.refund_life import Refund
from voicewell.front_desk.credits.stripe import Payment
from voicewell.front_desk.database import AccountId
from voicewell.shared.keys import Key
from voicewell.shared.web import Form, Site, key_header
from voicewell.shared.wire import read_answer

_API = "https://api.stripe.com/v1"
_STRIPE_ANSWERS_WITHIN = timedelta(seconds=30)
_MOST_LISTED = 100
_PAID_AT_CHECKOUT = "checkout.session.completed"


@dataclass(frozen=True)
class _CheckoutPage:
    url: str


@dataclass(frozen=True)
class _Event:
    type: str


@dataclass(frozen=True)
class _Checkout:
    payment_status: str
    payment_intent: str
    client_reference_id: str


@dataclass(frozen=True)
class _HoldsCheckout:
    object: _Checkout


@dataclass(frozen=True)
class _CheckoutEvent:
    data: _HoldsCheckout


@dataclass(frozen=True)
class _BalanceTransaction:
    fee: int


@dataclass(frozen=True)
class _Charge:
    balance_transaction: _BalanceTransaction


@dataclass(frozen=True)
class _PaidIntent:
    id: str
    amount_received: int
    latest_charge: _Charge


@dataclass(frozen=True)
class _RefundsNames:
    key: str | None


@dataclass(frozen=True)
class _RefundMade:
    metadata: _RefundsNames


@dataclass(frozen=True)
class _Refunds:
    data: tuple[_RefundMade, ...]


class StripeAdapter:
    def __init__(
        self,
        secret_key: Key,
        made: Callable[[], httpx2.AsyncBaseTransport],
        *,
        webhook_secret: Key,
        phone_page_address: str,
    ) -> None:
        self.test_mode = "_test_" in secret_key.in_the_clear
        self._stripe = Site(_API, made, key_header(secret_key), _STRIPE_ANSWERS_WITHIN)
        self._webhook_secret = webhook_secret.in_the_clear.encode()
        self._phone_page_address = phone_page_address

    async def checkout(self, account: AccountId, cents: int) -> str:
        opened = await self._stripe.post(
            "/checkout/sessions",
            Form(
                {
                    "mode": "payment",
                    "payment_method_types[0]": "card",
                    "line_items[0][quantity]": "1",
                    "line_items[0][price_data][currency]": "usd",
                    "line_items[0][price_data][unit_amount]": str(cents),
                    "line_items[0][price_data][product_data][name]": "Voicewell Credits",
                    "client_reference_id": str(account),
                    "success_url": self._phone_page_address,
                    "cancel_url": self._phone_page_address,
                }
            ),
        )
        return read_answer(opened, _CheckoutPage).url

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None:
        signature = headers.get("Stripe-Signature")
        if signature is None or not self._signed_by_stripe(body, signature):
            return None
        if read_answer(body, _Event).type != _PAID_AT_CHECKOUT:
            return None
        checkout = read_answer(body, _CheckoutEvent).data.object
        if checkout.payment_status != "paid":
            return None
        paid = read_answer(
            await self._stripe.get(
                f"/payment_intents/{checkout.payment_intent}", {"expand[]": "latest_charge.balance_transaction"}
            ),
            _PaidIntent,
        )
        account = AccountId(int(checkout.client_reference_id))
        return Payment(paid.id, account, paid.amount_received, fee_cents=paid.latest_charge.balance_transaction.fee)

    async def refund(self, taken: Refund) -> None:
        listed = await self._stripe.get("/refunds", {"payment_intent": taken.payment, "limit": _MOST_LISTED})
        if any(made.metadata.key == taken.key for made in read_answer(listed, _Refunds).data):
            return
        await self._stripe.saying({"Idempotency-Key": str(taken.key)}).post(
            "/refunds",
            Form({"payment_intent": taken.payment, "amount": str(taken.cents), "metadata[key]": str(taken.key)}),
        )

    def _signed_by_stripe(self, body: bytes, signature: str) -> bool:
        parts = [part.partition("=") for part in signature.split(",")]
        moments = [value for name, _, value in parts if name == "t"]
        if len(moments) != 1:
            return False
        expected = hmac.new(self._webhook_secret, f"{moments[0]}.".encode() + body, hashlib.sha256).hexdigest()
        return any(hmac.compare_digest(value, expected) for name, _, value in parts if name == "v1")
