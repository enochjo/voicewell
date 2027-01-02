import asyncio
import hashlib
import hmac
import json
import traceback
from base64 import urlsafe_b64encode
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import TypedDict
from urllib.parse import parse_qsl

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from jwt.algorithms import RSAAlgorithm

from voicewell.front_desk.accounts.google.adapter import GoogleAdapter
from voicewell.front_desk.credits.stripe.fake import StripesCall
from voicewell.front_desk.faked import ADDRESS, Line, money_in
from voicewell.front_desk.main import STRIPE_PATH, assembled, real_outside
from voicewell.front_desk.website import asks
from voicewell.gpus.runpod import RunPodFailed
from voicewell.hosting import page_asks
from voicewell.hosting.page_asks import OnItsWay, Ready, StartFailed
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import (
    NO_HAIKU,
    SessionNow,
    SessionOrder,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import read_settings
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.wire import written
from voicewell.test_front_desk.evening import (
    FIRST,
    Page,
    Voicewell,
    amounts,
    at,
    on_an_evening,
    speech_models_offered_to,
)


def in_the_catalog(name: str, memory: int, price: float, *, secure: bool) -> dict[str, object]:
    return {"id": name, "manufacturer": "NVIDIA", "memory": memory, "secure": secure, "price": {"secure": price}}


CATALOG = tuple(
    in_the_catalog(name, memory, price, secure=secure)
    for name, memory, price, secure in (
        ("NVIDIA RTX A5000", 24, 0.57, True),
        ("NVIDIA RTX A4000", 16, 0.25, True),
        ("NVIDIA RTX 3090", 24, 0.22, False),
        ("NVIDIA L40", 48, 0.995, True),
    )
)

OLD_KEY, NEW_KEY, STRANGERS_KEY = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(3))

type Answered = tuple[int, object]

NONE_FREE: Answered = (
    400,
    {"error": "There are no longer any instances available with the requested specifications."},
)
WRONG_ASK: Answered = (400, {"error": "stopAt must be in the future."})
RENTED: Answered = (201, {"id": "pod-1"})
FAILED: Answered = (500, {"error": "Internal error"})


class GpuRented(TypedDict):
    id: str
    count: int


class Rental(TypedDict):
    name: str
    cloud: str
    gpu: GpuRented
    disk: int
    stopAt: str
    cmd: list[str]
    env: dict[str, str]
    restarts: dict[str, object]


class Tunnel(TypedDict):
    id: str
    name: str
    connected: bool
    ingress: list[dict[str, str]]


class Suppliers:
    def __init__(self) -> None:
        self.asked: list[httpx2.Request] = []
        self.catalog = [*CATALOG]
        self.rents: dict[str, Answered] = {}
        self.gpus: list[dict[str, object]] = [
            a_pod(id="other", name="the owner's own", status="ERROR", gpu={"id": "NVIDIA A40"}),
            a_pod(id="cpu", name="no GPU at all", status="RUNNING"),
        ]
        self.tunnels: dict[str, Tunnel] = {}
        self.records: dict[str, dict[str, object]] = {}
        self.refunds: list[dict[str, object]] = []
        self.loses_the_next_refunds_answer = False
        self.google_fails = False
        self.google_asked = 0
        self.google_keys = {"old": OLD_KEY}
        self.session_serves = False

    @property
    def rentals(self) -> list[Rental]:
        return [json.loads(asked.content) for asked in self.asked if asked.url == "https://api.runpod.io/v2/pods"]

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self._answer)

    async def _answer(self, request: httpx2.Request) -> httpx2.Response:
        await request.aread()
        if request.method != "GET" and request.url.path != "/graphql":
            self.asked.append(request)
        status, answered = self._answered(request)
        return httpx2.Response(status, json=answered, request=request)

    def _answered(self, request: httpx2.Request) -> Answered:
        suppliers = {
            "www.googleapis.com": self._google,
            "api.runpod.io": self._runpod,
            "api.cloudflare.com": self._cloudflare,
            "api.stripe.com": self._stripe,
        }
        supplier = suppliers.get(request.url.host, self._through_the_tunnel)
        return supplier(f"{request.method} {request.url.path}", request)

    def _google(self, ask: str, _request: httpx2.Request) -> Answered:
        if ask != "GET /oauth2/v3/certs":
            return nothing_at(ask)
        self.google_asked += 1
        if self.google_fails:
            return 503, {}
        return 200, {
            "keys": [
                RSAAlgorithm.to_jwk(key.public_key(), as_dict=True) | {"kid": key_id, "alg": "RS256", "use": "sig"}
                for key_id, key in self.google_keys.items()
            ]
        }

    def _runpod(self, ask: str, request: httpx2.Request) -> Answered:
        match ask:
            case "GET /v2/catalog/gpus":
                return 200, {"gpus": self.catalog}
            case "POST /v2/pods":
                rental: Rental = json.loads(request.content)
                status, answered = self.rents[rental["gpu"]["id"]]
                if status != httpx2.codes.BAD_REQUEST:
                    self.gpus.append(a_pod(id="pod-1", name=rental["name"], status="RUNNING", gpu=rental["gpu"]))
                return status, answered
            case "GET /v2/pods":
                return 200, {"pods": self.gpus}
            case _ if ask.startswith("DELETE /v2/pods/"):
                self.gpus = [gpu for gpu in self.gpus if gpu["id"] != ask.removeprefix("DELETE /v2/pods/")]
                return 200, {}
            case _:
                return nothing_at(ask)

    def _cloudflare(self, ask: str, request: httpx2.Request) -> Answered:
        ask = ask.replace("/client/v4", "", 1)
        return self._tunnel(ask, request) if "/cfd_tunnel" in ask else self._zone(ask, request)

    def _tunnel(self, ask: str, request: httpx2.Request) -> Answered:
        result: object = {}
        match ask.replace("/accounts/account/cfd_tunnel", "", 1):
            case "POST ":
                name = json.loads(request.content)["name"]
                self.tunnels["tunnel-1"] = {"id": "tunnel-1", "name": name, "connected": True, "ingress": []}
                result = self.tunnels["tunnel-1"]
            case "PUT /tunnel-1/configurations":
                self.tunnels["tunnel-1"]["ingress"] = json.loads(request.content)["config"]["ingress"]
            case "GET /tunnel-1/token":
                result = "the tunnel's token"
            case "GET ":
                result = [*self.tunnels.values()]
            case "DELETE /tunnel-1/connections":
                self.tunnels["tunnel-1"]["connected"] = False
            case "DELETE /tunnel-1" if not self.tunnels["tunnel-1"]["connected"]:
                result = self.tunnels.pop("tunnel-1")
            case _:
                return nothing_at(ask)
        return 200, {"result": result}

    def _zone(self, ask: str, request: httpx2.Request) -> Answered:
        match ask:
            case "GET /zones":
                return 200, {"result": [{"id": "zone", "account": {"id": "account"}}]}
            case "POST /zones/zone/dns_records":
                self.records["record-1"] = {"id": "record-1"} | json.loads(request.content)
                return 200, {"result": self.records["record-1"]}
            case "GET /zones/zone/dns_records":
                return 200, {"result": [*self.records.values()]}
            case "DELETE /zones/zone/dns_records/record-1":
                return 200, {"result": self.records.pop("record-1")}
            case _:
                return nothing_at(ask)

    def _stripe(self, ask: str, request: httpx2.Request) -> Answered:
        match ask:
            case "POST /v1/checkout/sessions":
                return 200, {"url": "https://checkout.stripe.com/1"}
            case "GET /v1/refunds" if request.url.params["payment_intent"] == "pi_1":
                return 200, {"data": self.refunds}
            case "POST /v1/refunds":
                sent = form(request)
                self.refunds.insert(0, {"amount": int(sent["amount"]), "metadata": {"key": sent["metadata[key]"]}})
                if self.loses_the_next_refunds_answer:
                    self.loses_the_next_refunds_answer = False
                    raise httpx2.ReadTimeout("Stripe's answer was lost")
                return 200, {}
            case _:
                return nothing_at(ask)

    def _through_the_tunnel(self, ask: str, request: httpx2.Request) -> Answered:
        host = request.url.host
        if ask != "GET /" or not host.endswith(".voicewell.stream"):
            return nothing_at(ask)
        leads_to = [record["content"] for record in self.records.values() if record["name"] == host]
        rules = self.tunnels["tunnel-1"]["ingress"] if leads_to == ["tunnel-1.cfargotunnel.com"] else []
        if {"hostname": host, "service": "http://localhost:8080"} not in rules:
            return 530, {}
        return 200 if self.session_serves else 502, {}


def a_pod(**said: object) -> dict[str, object]:
    return {"cost": 0.57, "disk": 50, "createdAt": "2026-01-01T00:00:00Z"} | said


def nothing_at(ask: str) -> Answered:
    return 404, {"error": f"nothing is at {ask}"}


def form(request: httpx2.Request) -> dict[str, str]:
    return dict(parse_qsl(request.content.decode()))


def says_google(**changed: object) -> dict[str, object]:
    return {
        "iss": "https://accounts.google.com",
        "aud": "voicewell-client",
        "sub": "1",
        "email": "sam@voicewell.test",
        "email_verified": True,
        "name": "Sam",
        "exp": SystemClock().now() + timedelta(hours=1),
    } | changed


def signed(said: Mapping[str, object], key: rsa.RSAPrivateKey = OLD_KEY, key_id: str = "old") -> str:
    return jwt.encode(dict(said), key, algorithm="RS256", headers={"kid": key_id})


def signed_with_the_public_key() -> str:
    said = says_google(exp=4102444800)
    parts = ({"alg": "HS256", "kid": "old"}, said)
    body = ".".join(urlsafe_b64encode(json.dumps(part).encode()).decode().rstrip("=") for part in parts)
    public = OLD_KEY.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    signature = hmac.new(public, body.encode(), hashlib.sha256).digest()
    return f"{body}.{urlsafe_b64encode(signature).decode().rstrip('=')}"


@pytest.fixture
def suppliers(v: Voicewell, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Suppliers:
    asked = Suppliers()
    settings = {
        "RUNPOD_API_KEY": "runpod-key",
        "GOOGLE_CLIENT_ID": "voicewell-client",
        "OWNER_EMAIL": "owner@voicewell.test",
        "STRIPE_SECRET_KEY": "sk_live_1",
        "STRIPE_WEBHOOK_SECRET": "whsec_1",
        "CLOUDFLARE_API_TOKEN": "cloudflare-token",
        "TIGRIS_HOME_BUCKET": "bucket",
        "TIGRIS_HOME_KEY_ID": "key-id",
        "TIGRIS_HOME_SECRET": "secret",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    v.outside = replace(real_outside(asked.transport), clock=v.clock, shelf=v.shelf, disk=tmp_path, phone_page=tmp_path)
    return asked


async def signed_in_with_credits(v: Voicewell, suppliers: Suppliers, *, pays_cents: int = 1200) -> Page:
    page = Page(v)
    assert isinstance(await page.ask(asks.SIGN_IN, asks.SignIn("made up")), page_asks.SignedOut)
    shown = await page.ask(asks.SIGN_IN, asks.SignIn(signed(says_google())))
    assert isinstance(shown, page_asks.AccountShown)
    page.sign_in = shown.sign_in
    page.group = await page.makes("Book club")
    assert await page.opens_checkout(1) == "https://checkout.stripe.com/1"
    opened = form(suppliers.asked[-1])
    checkout = {
        "payment_status": "paid",
        "payment_intent": "pi_1",
        "amount_total": pays_cents,
        "client_reference_id": opened["client_reference_id"],
        "metadata": {"credits_cents": opened["metadata[credits_cents]"]},
    }
    body = json.dumps({"type": "checkout.session.completed", "data": {"object": checkout}}).encode()
    for secret, brings_credits_to in ((b"whsec_other", "$0.00"), (b"whsec_1", "$10.00")):
        signature = hmac.new(secret, b"1767225600." + body, hashlib.sha256).hexdigest()
        await v.told_by_stripe(StripesCall(body, {"Stripe-Signature": f"t=1767225600,v1={signature}"}))
        assert money_in(await page.account()).credits == brings_credits_to
    return page


@on_an_evening
async def test_a_checkout_opened_before_the_fee_changed_still_gives_the_credits_it_showed(
    v: Voicewell, suppliers: Suppliers
) -> None:
    page = await signed_in_with_credits(v, suppliers, pays_cents=1100)
    assert money_in(await page.account()).refundable == "$10.00"


@on_an_evening
async def test_a_purchase_is_asked_of_stripe_in_its_own_words(v: Voicewell, suppliers: Suppliers) -> None:
    await signed_in_with_credits(v, suppliers)
    (asked,) = suppliers.asked
    checkout = form(asked)
    assert checkout["line_items[0][price_data][unit_amount]"] == "1200"
    assert checkout["line_items[0][price_data][currency]"] == "usd"
    assert (checkout["line_items[0][quantity]"], checkout["mode"]) == ("1", "payment")
    assert checkout["client_reference_id"] == "1"
    assert (checkout["success_url"], checkout["cancel_url"]) == (
        "https://voicewell.stream/buying/#paid",
        "https://voicewell.stream/buying/#not-paid",
    )


@on_an_evening
async def test_a_gpu_is_asked_of_runpod_in_its_own_words(v: Voicewell, suppliers: Suppliers) -> None:
    suppliers.rents = {"NVIDIA RTX A4000": NONE_FREE, "NVIDIA RTX A5000": RENTED}
    await (await signed_in_with_credits(v, suppliers)).starts(FIRST)
    await v.until(1)
    rentals = suppliers.rentals
    assert [sent["gpu"]["id"] for sent in rentals] == ["NVIDIA RTX A4000", "NVIDIA RTX A5000"]
    rental = rentals[1]
    settings = rental["env"]
    assert (rental["cloud"], rental["gpu"]["count"], rental["disk"]) == ("SECURE", 1, 39)
    assert datetime.fromisoformat(rental["stopAt"]) == at(120)
    assert rental["restarts"] == {"policy": "NEVER", "terminateOnExit": True}
    assert rental["cmd"][0].startswith("#!/usr/bin/env bash")
    assert settings["ANTHROPIC_API_KEY"] == "{{ RUNPOD_SECRET_anthropic_api_key }}"
    assert settings["HF_TOKEN"] == "{{ RUNPOD_SECRET_huggingface_token }}"
    assert settings["TUNNEL_TOKEN"] == "the tunnel's token"
    assert {"bucket", "key-id", "secret"}.isdisjoint(settings.values())


@on_an_evening
async def test_bigger_models_are_asked_of_runpod_with_a_disk_that_holds_them_which_is_in_their_price(
    v: Voicewell, suppliers: Suppliers
) -> None:
    suppliers.catalog.append(in_the_catalog("NVIDIA A40", 48, 0.59, secure=True))
    suppliers.rents = {"NVIDIA A40": RENTED}
    host = await signed_in_with_credits(v, suppliers)
    biggest = SpeechModels("7B", "7B")
    offered = await speech_models_offered_to(host)
    prices = {pair.speech_models: pair.cards[0].hourly_price for pair in offered.pairs}
    assert (prices[SpeechModels()], prices[biggest]) == ("$0.26", "$0.60")
    await host.starts(FIRST, biggest)
    await v.until(1)
    (rental,) = suppliers.rentals
    assert (rental["gpu"]["id"], rental["disk"]) == ("NVIDIA A40", 57)


@on_an_evening
async def test_a_session_is_reached_through_cloudflare_and_leaves_no_supplier_anything(
    v: Voicewell, suppliers: Suppliers
) -> None:
    suppliers.rents = {"NVIDIA RTX A4000": NONE_FREE, "NVIDIA RTX A5000": RENTED}
    host = await signed_in_with_credits(v, suppliers)
    hosts = await host.starts(FIRST)
    await v.until(1)
    rental = suppliers.rentals[-1]
    session = FrontDeskOverTheWeb(read_settings(rental["env"], SessionOrder), lambda: Line(v))
    await session.call_in(SessionNow(NO_HAIKU, None))
    await v.passes(seconds=3)
    assert isinstance(await host.follows(FIRST), OnItsWay)
    suppliers.session_serves = True
    await v.passes(seconds=3)
    assert await host.follows(FIRST) == Ready(hosts, f"https://{rental['name']}.voicewell.stream")

    await v.until(14)
    await session.call_in(SessionNow(NO_HAIKU, timedelta(0)))
    await v.until(15)
    receipt = await host.receipt(FIRST)
    assert receipt is not None
    assert (receipt["hourly_price"], receipt["total"]) == ("$0.58", "$0.13")
    assert [gpu["id"] for gpu in suppliers.gpus] == ["other", "cpu"]
    assert (suppliers.tunnels, suppliers.records) == ({}, {})


@on_an_evening
async def test_a_refund_whose_answer_from_stripe_is_lost_isnt_made_twice(v: Voicewell, suppliers: Suppliers) -> None:
    host = await signed_in_with_credits(v, suppliers)
    suppliers.loses_the_next_refunds_answer = True
    refunded = await host.refunds("$10.00")
    assert isinstance(refunded, page_asks.AccountShown)
    assert money_in(refunded).refunded == "$10.00"
    assert amounts(v.owner_runs("accounts")) == ["$0.00", "$0.00", "$10.00"]
    await v.passes(minutes=61)
    assert [refund["amount"] for refund in suppliers.refunds] == [1000]
    assert amounts(v.owner_runs("accounts")) == ["$0.00", "$0.00"]


@pytest.mark.parametrize(
    ("answered", "tried"),
    [
        (NONE_FREE, ["NVIDIA RTX A4000", "NVIDIA RTX A5000"]),
        (WRONG_ASK, ["NVIDIA RTX A4000"]),
        (FAILED, ["NVIDIA RTX A4000"]),
    ],
    ids=["none free", "a wrong ask", "failed"],
)
@on_an_evening
async def test_only_runpods_words_that_none_is_free_move_a_start_on_to_the_next_card(
    v: Voicewell, suppliers: Suppliers, *, answered: Answered, tried: Sequence[str]
) -> None:
    suppliers.rents = dict.fromkeys(("NVIDIA RTX A4000", "NVIDIA RTX A5000"), answered)
    host = await signed_in_with_credits(v, suppliers)
    await host.starts(FIRST)
    await v.until(0, seconds=30)
    for gpu in suppliers.gpus:
        gpu["status"] = "ERROR"
    await v.until(6)
    assert isinstance(await host.follows(FIRST), StartFailed)
    assert [rental["gpu"]["id"] for rental in suppliers.rentals] == tried
    assert [gpu["id"] for gpu in suppliers.gpus] == ["other", "cpu"]


@on_an_evening
async def test_a_gpu_whose_disk_runpod_leaves_out_isnt_priced_without_it(v: Voicewell, suppliers: Suppliers) -> None:
    whole = a_pod(id="pod-1", name="a GPU", status="RUNNING", gpu={"id": "NVIDIA A40"})
    suppliers.gpus = [whole]
    (rented,) = await v.outside.runpod.rented()
    assert rented.dollars_per_hour > Decimal("0.57")
    suppliers.gpus = [{name: said for name, said in whole.items() if name != "disk"}]
    with pytest.raises(RunPodFailed):
        await v.outside.runpod.rented()


@pytest.mark.parametrize(
    "forged",
    [
        lambda: signed(says_google(exp=SystemClock().now() - timedelta(minutes=5))),
        lambda: signed({name: said for name, said in says_google().items() if name != "exp"}),
        lambda: signed(says_google(aud="another-app")),
        lambda: signed(says_google(iss="https://accounts.google.com.voicewell.test")),
        lambda: signed(says_google(email_verified=False)),
        lambda: signed(says_google(), STRANGERS_KEY),
        lambda: signed(says_google(), STRANGERS_KEY, "strangers"),
        lambda: jwt.encode(says_google(), "", algorithm="none", headers={"kid": "old"}),
        signed_with_the_public_key,
    ],
    ids=[
        "expired",
        "never expires",
        "for another app",
        "another issuer",
        "email not verified",
        "another key under Google's name",
        "another key",
        "unsigned",
        "signed with Google's public key as a secret",
    ],
)
@pytest.mark.usefixtures("suppliers")
@on_an_evening
async def test_only_googles_own_word_for_voicewell_signs_someone_in(v: Voicewell, forged: Callable[[], str]) -> None:
    page = Page(v)
    assert isinstance(await page.ask(asks.SIGN_IN, asks.SignIn(signed(says_google()))), page_asks.AccountShown)
    assert isinstance(await page.ask(asks.SIGN_IN, asks.SignIn(forged())), page_asks.SignedOut)


async def has_google_on_its_clock(v: Voicewell, suppliers: Suppliers) -> None:
    await v.closes()
    v.outside = replace(v.outside, google=GoogleAdapter("voicewell-client", v.clock, suppliers.transport))
    await v.opens()


@on_an_evening
async def test_google_may_change_its_keys_or_be_out_of_reach_for_a_while(v: Voicewell, suppliers: Suppliers) -> None:
    await has_google_on_its_clock(v, suppliers)
    old, new = signed(says_google()), signed(says_google(), NEW_KEY, "new")

    async def is_let_in(token: str) -> bool:
        return isinstance(await Page(v).ask(asks.SIGN_IN, asks.SignIn(token)), page_asks.AccountShown)

    assert await is_let_in(old)
    suppliers.google_fails = True
    assert await is_let_in(old)
    suppliers.google_fails = False
    suppliers.google_keys = {"new": NEW_KEY}
    await v.passes(minutes=1)
    assert await is_let_in(new)
    suppliers.google_keys = {"newer": STRANGERS_KEY}
    await v.passes(minutes=61)
    assert not await is_let_in(new)


@on_an_evening
async def test_made_up_sign_ins_have_google_asked_for_its_keys_once_a_minute_at_most(
    v: Voicewell, suppliers: Suppliers
) -> None:
    await has_google_on_its_clock(v, suppliers)
    made_up = [asks.SignIn(signed(says_google(), STRANGERS_KEY, f"made up {one}")) for one in range(5)]

    async def asked_once_all_are_refused() -> int:
        answers = await asyncio.gather(*(Page(v).ask(asks.SIGN_IN, sign_in) for sign_in in made_up))
        assert all(isinstance(answer, page_asks.SignedOut) for answer in answers)
        return suppliers.google_asked

    asked = [await asked_once_all_are_refused(), await asked_once_all_are_refused()]
    await v.passes(minutes=1)
    asked.append(await asked_once_all_are_refused())
    assert asked == [1, 1, 2]


@on_an_evening
async def test_a_sign_in_that_google_fails_leaves_nothing_in_the_log_to_sign_in_with(
    v: Voicewell, suppliers: Suppliers
) -> None:
    suppliers.google_fails = True
    token = signed(says_google())
    with pytest.raises(httpx2.HTTPStatusError) as failed:
        await Page(v).ask(asks.SIGN_IN, asks.SignIn(token))
    logged = "".join(traceback.format_exception(failed.value))
    assert "503" in logged
    assert token not in logged


@pytest.mark.parametrize("path", [page_asks.SEE_ACCOUNT.path, STRIPE_PATH])
@on_an_evening
async def test_more_than_anyone_needs_to_send_is_refused(v: Voicewell, *, path: str) -> None:
    answer = await Line(v).asks("POST", path=path, body=b"a" * 2_000_000, headers={})
    assert answer.status_code == httpx2.codes.REQUEST_ENTITY_TOO_LARGE


def test_every_answer_tells_the_browser_what_the_page_may_reach_and_that_no_site_may_frame_it(
    v: Voicewell, suppliers: Suppliers, tmp_path: Path
) -> None:
    suppliers.google_fails = True
    (tmp_path / "index.html").write_text("the Phone page")
    failing = asks.SignIn(signed(says_google()))
    transport = httpx2.ASGITransport(assembled(v.outside).web_app(), raise_app_exceptions=False)

    async def answers() -> list[httpx2.Response]:
        async with httpx2.AsyncClient(transport=transport, base_url=ADDRESS) as phone:
            return [
                await phone.get("/"),
                await phone.post(page_asks.SEE_ACCOUNT.path, content=written(page_asks.SeeAccount(None))),
                await phone.post(page_asks.SEE_ACCOUNT.path, content="unreadable"),
                await phone.get("/nothing-here"),
                await phone.post(asks.SIGN_IN.path, content=written(failing)),
            ]

    answered = asyncio.run(answers())
    assert [answer.status_code for answer in answered] == [200, 200, 400, 404, 500]
    for answer in answered:
        policy = dict(rule.split(" ", 1) for rule in answer.headers["Content-Security-Policy"].split("; "))
        assert policy["default-src"] == policy["frame-ancestors"] == "'none'"
        assert "wss://*.voicewell.stream" in policy["connect-src"].split()
        assert "https://accounts.google.com/gsi/client" in policy["script-src"].split()
        assert policy["form-action"] == "'self' https://checkout.stripe.com"
        assert answer.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert answer.headers["X-Frame-Options"] == "DENY"
