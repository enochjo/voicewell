import hashlib
import hmac
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import httpx2

from voicewell.front_desk.credits.cents import Cents
from voicewell.front_desk.credits.stripe import Payment, PaymentId, RefundKey
from voicewell.hosting.groups import AccountId
from voicewell.shared.wire import read_others

_API = "https://api.stripe.com/v1"
_CHECKOUT_PAGES = "https://checkout.stripe.com"
_STRIPE_ANSWERS_WITHIN_SECONDS = 30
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
    payment_intent: str | None
    client_reference_id: str


@dataclass(frozen=True)
class _About:
    object: _Checkout


@dataclass(frozen=True)
class _CheckoutEnded:
    data: _About


@dataclass(frozen=True)
class _BalanceTransaction:
    fee: int


@dataclass(frozen=True)
class _Charge:
    balance_transaction: _BalanceTransaction


@dataclass(frozen=True)
class _PaymentMade:
    id: PaymentId
    amount_received: int
    latest_charge: _Charge


@dataclass(frozen=True)
class _Metadata:
    key: str | None


@dataclass(frozen=True)
class _RefundMade:
    metadata: _Metadata


@dataclass(frozen=True)
class _RefundsMade:
    data: tuple[_RefundMade, ...]


class StripeAdapter:
    def __init__(
        self,
        secret_key: str,
        made: Callable[[], httpx2.AsyncBaseTransport],
        *,
        webhook_secret: str,
        paid_address: str,
        not_paid_address: str,
    ) -> None:
        self.test_mode = "_test_" in secret_key
        self.checkout_pages = _CHECKOUT_PAGES
        self._headers = {"Authorization": f"Bearer {secret_key}"}
        self._made = made
        self._webhook_secret = webhook_secret.encode()
        self._paid_address = paid_address
        self._not_paid_address = not_paid_address

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            base_url=_API, headers=self._headers, transport=self._made(), timeout=_STRIPE_ANSWERS_WITHIN_SECONDS
        )

    async def checkout(self, account: AccountId, amount: Cents) -> str:
        async with self._client() as client:
            response = await client.post(
                "/checkout/sessions",
                data={
                    "mode": "payment",
                    "payment_method_types[0]": "card",
                    "line_items[0][quantity]": "1",
                    "line_items[0][price_data][currency]": "usd",
                    "line_items[0][price_data][unit_amount]": str(amount.count),
                    "line_items[0][price_data][product_data][name]": "Voicewell Credits",
                    "client_reference_id": str(account),
                    "success_url": self._paid_address,
                    "cancel_url": self._not_paid_address,
                },
            )
        return read_others(response.raise_for_status().text, _CheckoutPage).url

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None:
        if not self._signed_by_stripe(body, headers.get("Stripe-Signature", "")):
            return None
        if read_others(body, _Event).type != _PAID_AT_CHECKOUT:
            return None
        checkout = read_others(body, _CheckoutEnded).data.object
        if checkout.payment_status != "paid":
            return None
        async with self._client() as client:
            response = await client.get(
                f"/payment_intents/{checkout.payment_intent}",
                params={"expand[]": "latest_charge.balance_transaction"},
            )
        payment = read_others(response.raise_for_status().text, _PaymentMade)
        return Payment(
            payment.id,
            AccountId(int(checkout.client_reference_id)),
            paid=Cents(payment.amount_received),
            fee=Cents(payment.latest_charge.balance_transaction.fee),
        )

    async def refund(self, payment: PaymentId, amount: Cents, *, key: RefundKey) -> None:
        async with self._client() as client:
            listed = await client.get("/refunds", params={"payment_intent": payment, "limit": _MOST_LISTED})
            refunds = read_others(listed.raise_for_status().text, _RefundsMade).data
            if any(made.metadata.key == key for made in refunds):
                return
            response = await client.post(
                "/refunds",
                data={"payment_intent": payment, "amount": str(amount.count), "metadata[key]": key},
                headers={"Idempotency-Key": key},
            )
        response.raise_for_status()

    def _signed_by_stripe(self, body: bytes, signature: str) -> bool:
        parts = [part.partition("=") for part in signature.split(",")]
        moments = [value for name, _, value in parts if name == "t"]
        if len(moments) != 1:
            return False
        expected = hmac.new(self._webhook_secret, f"{moments[0]}.".encode() + body, hashlib.sha256).hexdigest()
        return any(hmac.compare_digest(value, expected) for name, _, value in parts if name == "v1")
