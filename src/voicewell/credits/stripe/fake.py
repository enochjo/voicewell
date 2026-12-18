"""The Stripe port's one fake, for tests."""

import hashlib
import hmac
import json
import itertools
from collections.abc import Mapping

from voicewell.credits.stripe import Payment

# The header the fake signs each delivery in, as Stripe does, with a secret no test knows.
SIGNATURE_HEADER = "Stripe-Signature"
_SECRET = b"the fake Stripe's signing secret"


class FakeStripe:
    """Stripe for tests, holding test keys when `test_mode`. Its Checkout pages are at
    https://checkout.stripe.test/1, /2 and so on, in the order made."""

    def __init__(self, *, test_mode: bool) -> None:
        self.test_mode = test_mode
        self._numbers = itertools.count(1)
        # Every Checkout page made, by its address: the Account it is for and the cents it asks.
        self.checkouts: dict[str, tuple[str, int]] = {}
        # Every partial refund made, in cents, in the order made, by the id of the payment it is of.
        self.refunds: dict[str, list[int]] = {}
        # What each payment made paid, in cents, by its id, and the key of every refund asked.
        self._paid: dict[str, int] = {}
        self._keys: set[str] = set()

    async def checkout(self, account: str, cents: int) -> str:
        address = f"https://checkout.stripe.test/{next(self._numbers)}"
        self.checkouts[address] = (account, cents)
        return address

    def pay(self, checkout: str, fee_cents: int) -> tuple[bytes, dict[str, str]]:
        """Pays at the Checkout page at `checkout`, Stripe taking `fee_cents`: answers the body and headers of the
        delivery Stripe then makes to the Front desk."""
        account, cents = self.checkouts[checkout]
        payment = f"pi_{checkout.rsplit('/', 1)[1]}"
        self._paid[payment] = cents
        body = json.dumps({"payment": payment, "account": account, "paid": cents, "fee": fee_cents}).encode()
        return body, {SIGNATURE_HEADER: _signed(body)}

    async def paid(self, body: bytes, headers: Mapping[str, str]) -> Payment | None:
        if not hmac.compare_digest(headers.get(SIGNATURE_HEADER, ""), _signed(body)):
            return None
        said = json.loads(body)
        return Payment(said["payment"], said["account"], said["paid"], said["fee"])

    async def refund(self, payment: str, cents: int, key: str) -> None:
        if key in self._keys:
            return
        made = self.refunds.setdefault(payment, [])
        # As Stripe refuses: a refund of nothing, or of more than is left of the payment.
        assert 0 < cents <= self._paid[payment] - sum(made), "Stripe refunds no more than is left of a payment"
        self._keys.add(key)
        made.append(cents)


def _signed(body: bytes) -> str:
    return hmac.new(_SECRET, body, hashlib.sha256).hexdigest()
