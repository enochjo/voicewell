import hashlib
import hmac
import json
from collections.abc import Callable, Mapping

import httpx2

from voicewell.front_desk.credits.stripe import Payment, PaymentId, RefundKey
from voicewell.front_desk.database import AccountId

_API = "https://api.stripe.com/v1"
_STRIPE_ANSWERS_WITHIN_SECONDS = 30
_MOST_LISTED = 100
_PAID_AT_CHECKOUT = "checkout.session.completed"


class StripeAdapter:
    def __init__(
        self,
        secret_key: str,
        made: Callable[[], httpx2.AsyncBaseTransport],
        *,
        webhook_secret: str,
        phone_page_address: str,
    ) -> None:
        self.test_mode = "_test_" in secret_key
        self._headers = {"Authorization": f"Bearer {secret_key}"}
        self._made = made
        self._webhook_secret = webhook_secret.encode()
        self._phone_page_address = phone_page_address

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            base_url=_API, headers=self._headers, transport=self._made(), timeout=_STRIPE_ANSWERS_WITHIN_SECONDS
        )

    async def checkout(self, account: AccountId, cents: int) -> str:
        async with self._client() as client:
            response = await client.post(
                "/checkout/sessions",
                data={
                    "mode": "payment",
                    "payment_method_types[0]": "card",
                    "line_items[0][quantity]": "1",
                    "line_items[0][price_data][currency]": "usd",
                    "line_items[0][price_data][unit_amount]": str(cents),
                    "line_items[0][price_data][product_data][name]": "Voicewell Credits",
                    "client_reference_id": str(account),
                    "success_url": self._phone_page_address,
                    "cancel_url": self._phone_page_address,
                },
            )
        address = response.raise_for_status().json()["url"]
        assert isinstance(address, str), "Stripe gives every Checkout page an address"
        return address

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None:
        if not self._signed_by_stripe(body, headers.get("Stripe-Signature", "")):
            return None
        event = json.loads(body)
        checkout = event["data"]["object"]
        if event["type"] != _PAID_AT_CHECKOUT or checkout["payment_status"] != "paid":
            return None
        async with self._client() as client:
            response = await client.get(
                f"/payment_intents/{checkout['payment_intent']}",
                params={"expand[]": "latest_charge.balance_transaction"},
            )
        payment = response.raise_for_status().json()
        fee = payment["latest_charge"]["balance_transaction"]["fee"]
        return Payment(
            PaymentId(payment["id"]), AccountId(int(checkout["client_reference_id"])), payment["amount_received"], fee
        )

    async def refund(self, payment: PaymentId, cents: int, *, key: RefundKey) -> None:
        async with self._client() as client:
            listed = await client.get("/refunds", params={"payment_intent": payment, "limit": _MOST_LISTED})
            if any(made["metadata"].get("key") == key for made in listed.raise_for_status().json()["data"]):
                return
            response = await client.post(
                "/refunds",
                data={"payment_intent": payment, "amount": str(cents), "metadata[key]": key},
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
