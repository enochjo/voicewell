"""The Stripe port's adapter: Stripe's API (docs.stripe.com/api), with Checkout for paying and a webhook signed with
its own secret for learning a payment was made (docs.stripe.com/webhooks#verify-manually)."""

import hashlib
import hmac
import json
from collections.abc import Mapping

import httpx2

from voicewell.front_desk.credits.stripe import Payment
from voicewell.front_desk.database import AccountId

API = "https://api.stripe.com/v1"
# How long Stripe is given to answer, in seconds; unmeasured.
WAIT_SECONDS = 30
# The most refunds Stripe lists in one answer.
MOST_LISTED = 100
# What Stripe names the one event a Checkout page that took a card payment sends.
PAID_AT_CHECKOUT = "checkout.session.completed"


class StripeAdapter:
    """Keeps the Stripe port's promises with Stripe's API using `secret_key`, trusting only deliveries signed with
    `webhook_secret`; each Checkout page returns to the Phone page at `phone_page_address`."""

    def __init__(self, secret_key: str, webhook_secret: str, phone_page_address: str) -> None:
        # Stripe's test keys, secret or restricted, are named with test in them: sk_test_... or rk_test_...
        self.test_mode = "_test_" in secret_key
        self._headers = {"Authorization": f"Bearer {secret_key}"}
        self._webhook_secret = webhook_secret.encode()
        self._phone_page_address = phone_page_address

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(base_url=API, headers=self._headers, timeout=WAIT_SECONDS)

    async def checkout(self, account: AccountId, cents: int) -> str:
        async with self._client() as client:
            response = await client.post(
                "/checkout/sessions",
                data={
                    "mode": "payment",
                    # Cards alone, so every payment is confirmed as its Checkout page completes.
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
        # A delivery replayed adds no Credits, as each payment adds them once, so its age isn't checked.
        if not self._signed_by_stripe(body, headers.get("Stripe-Signature", "")):
            return None
        event = json.loads(body)
        checkout = event["data"]["object"]
        if event["type"] != PAID_AT_CHECKOUT or checkout["payment_status"] != "paid":
            return None
        async with self._client() as client:
            response = await client.get(
                f"/payment_intents/{checkout['payment_intent']}",
                params={"expand[]": "latest_charge.balance_transaction"},
            )
        payment = response.raise_for_status().json()
        fee = payment["latest_charge"]["balance_transaction"]["fee"]
        return Payment(payment["id"], AccountId(int(checkout["client_reference_id"])), payment["amount_received"], fee)

    async def refund(self, payment: str, cents: int, key: str) -> None:
        async with self._client() as client:
            # Stripe may forget an Idempotency-Key after 24 hours and refund again (docs.stripe.com/api/idempotent_requests).
            # So each refund also carries its key, and one Stripe already lists is not asked for again.
            listed = await client.get("/refunds", params={"payment_intent": payment, "limit": MOST_LISTED})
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
