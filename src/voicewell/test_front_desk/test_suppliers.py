import asyncio
import hashlib
import hmac
import json
import traceback
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import TypedDict
from urllib.parse import parse_qsl

import httpx2
import pytest

from voicewell.front_desk.faked import ADDRESS, Line
from voicewell.front_desk.main import real_outside
from voicewell.front_desk.sessions import OnItsWay, Ready, StartFailed
from voicewell.front_desk.website import asks
from voicewell.shared.clock.stepped import SettlingLoop
from voicewell.shared.desk_link import (
    HaikuUse,
    SessionNow,
    SessionOrder,
)
from voicewell.shared.desk_link.adapter import FrontDeskOverTheWeb
from voicewell.shared.settings import read_settings
from voicewell.test_front_desk.test_accounts import FIRST, HAIKU, Page, Voicewell, at

COSTS: dict[str, object] = {"cost": 0.57, "disk": 50, "createdAt": "2026-01-01T00:00:00Z"}
CATALOG = [
    {"id": name, "manufacturer": "NVIDIA", "memory": memory, "secure": secure, "price": {"secure": price}}
    for name, memory, price, secure in (
        ("NVIDIA RTX A5000", 24, 0.57, True),
        ("NVIDIA RTX A4000", 16, 0.25, True),
        ("NVIDIA RTX 3090", 24, 0.22, False),
        ("NVIDIA L40", 48, 0.995, True),
    )
]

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
        self.rents: dict[str, Answered] = {}
        self.gpus: list[dict[str, object]] = [
            {"id": "other", "name": "the owner's own", "status": "ERROR", "gpu": {"id": "NVIDIA A40"}} | COSTS,
            {"id": "cpu", "name": "no GPU at all", "status": "RUNNING"} | COSTS,
        ]
        self.tunnels: dict[str, Tunnel] = {}
        self.records: dict[str, dict[str, object]] = {}
        self.refunds: list[dict[str, object]] = []
        self.loses_the_next_refunds_answer = False
        self.google_fails = False
        self.session_serves = False

    @property
    def rentals(self) -> list[Rental]:
        return [json.loads(asked.content) for asked in self.asked if asked.url == "https://api.runpod.io/v2/pods"]

    async def answer(self, request: httpx2.Request) -> httpx2.Response:
        await request.aread()
        if request.method != "GET":
            self.asked.append(request)
        status, answered = self._answered(request)
        return httpx2.Response(status, json=answered, request=request)

    def _answered(self, request: httpx2.Request) -> Answered:
        ask = f"{request.method} {request.url.path}"
        match request.url.host:
            case "oauth2.googleapis.com" if ask == "GET /tokeninfo":
                return self._google(request)
            case "api.runpod.io":
                return self._runpod(ask, request)
            case "api.cloudflare.com":
                ask = ask.replace("/client/v4", "", 1)
                return self._tunnel(ask, request) if "/cfd_tunnel" in ask else self._zone(ask, request)
            case "api.stripe.com":
                return self._stripe(ask, request)
            case host if ask == "GET /" and host.endswith(".voicewell.test"):
                return self._through_the_tunnel(host), {}
            case _:
                return nothing_at(ask)

    def _google(self, request: httpx2.Request) -> Answered:
        if self.google_fails:
            return 503, {}
        said = {"iss": "https://accounts.google.com", "sub": "1", "email": "sam@voicewell.test"}
        return 200, said | {"aud": request.url.params["id_token"], "email_verified": "true", "name": "Sam"}

    def _runpod(self, ask: str, request: httpx2.Request) -> Answered:
        match ask:
            case "GET /v2/catalog/gpus":
                return 200, {"gpus": CATALOG}
            case "POST /v2/pods":
                rental: Rental = json.loads(request.content)
                status, answered = self.rents[rental["gpu"]["id"]]
                if status != 400:
                    gpu = {"id": "pod-1", "name": rental["name"], "status": "RUNNING", "gpu": rental["gpu"]}
                    self.gpus.append(gpu | COSTS)
                return status, answered
            case "GET /v2/pods":
                return 200, {"pods": self.gpus}
            case _ if ask.startswith("DELETE /v2/pods/"):
                self.gpus = [gpu for gpu in self.gpus if gpu["id"] != ask.removeprefix("DELETE /v2/pods/")]
                return 200, {}
            case _:
                return nothing_at(ask)

    def _tunnel(self, ask: str, request: httpx2.Request) -> Answered:
        match ask.replace("/accounts/account/cfd_tunnel", "", 1):
            case "POST ":
                name = json.loads(request.content)["name"]
                self.tunnels["tunnel-1"] = {"id": "tunnel-1", "name": name, "connected": True, "ingress": []}
                return 200, {"result": self.tunnels["tunnel-1"]}
            case "PUT /tunnel-1/configurations":
                self.tunnels["tunnel-1"]["ingress"] = json.loads(request.content)["config"]["ingress"]
                return 200, {"result": {}}
            case "GET /tunnel-1/token":
                return 200, {"result": "the tunnel's token"}
            case "GET ":
                return 200, {"result": [*self.tunnels.values()]}
            case "DELETE /tunnel-1/connections":
                self.tunnels["tunnel-1"]["connected"] = False
                return 200, {"result": {}}
            case "DELETE /tunnel-1" if not self.tunnels["tunnel-1"]["connected"]:
                return 200, {"result": self.tunnels.pop("tunnel-1")}
            case _:
                return nothing_at(ask)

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
            case "GET /v1/payment_intents/pi_1":
                charge: object = "ch_1"
                if request.url.params.get("expand[]") == "latest_charge.balance_transaction":
                    charge = {"balance_transaction": {"fee": 59}}
                return 200, {"id": "pi_1", "amount_received": 1000, "latest_charge": charge}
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

    def _through_the_tunnel(self, host: str) -> int:
        leads_to = [record["content"] for record in self.records.values() if record["name"] == host]
        rules = self.tunnels["tunnel-1"]["ingress"] if leads_to == ["tunnel-1.cfargotunnel.com"] else []
        if {"hostname": host, "service": "http://localhost:8080"} not in rules:
            return 530
        return 200 if self.session_serves else 502


def nothing_at(ask: str) -> Answered:
    return 404, {"error": f"nothing is at {ask}"}


def form(request: httpx2.Request) -> dict[str, str]:
    return dict(parse_qsl(request.content.decode()))


def on_the_real_adapters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Voicewell, Suppliers]:
    suppliers = Suppliers()

    async def answer(_transport: httpx2.AsyncHTTPTransport, request: httpx2.Request) -> httpx2.Response:
        return await suppliers.answer(request)

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", answer)
    settings = {
        "RUNPOD_API_KEY": "runpod-key",
        "GOOGLE_CLIENT_ID": "voicewell-client",
        "OWNER_EMAIL": "owner@voicewell.test",
        "FRONT_DESK_ADDRESS": ADDRESS,
        "STRIPE_SECRET_KEY": "sk_live_1",
        "STRIPE_WEBHOOK_SECRET": "whsec_1",
        "CLOUDFLARE_API_TOKEN": "cloudflare-token",
        "TIGRIS_HOME_BUCKET": "bucket",
        "TIGRIS_HOME_KEY_ID": "key-id",
        "TIGRIS_HOME_SECRET": "secret",
        "ANTHROPIC_KEY_RUNPOD_SECRET": "anthropic",
        "HUGGINGFACE_TOKEN_RUNPOD_SECRET": "huggingface",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    v = Voicewell(tmp_path)
    v.outside = replace(real_outside(), clock=v.clock, shelf=v.shelf, disk=tmp_path, phone_page=tmp_path)
    return v, suppliers


async def signed_in_with_credits(v: Voicewell) -> Page:
    page = Page(v)
    assert isinstance(await page.ask(asks.SIGN_IN, asks.SignIn("another app's client")), asks.SignedOut)
    shown = await page.ask(asks.SIGN_IN, asks.SignIn("voicewell-client"))
    assert isinstance(shown, asks.AccountShown)
    page.sign_in = shown.sign_in
    page.group = await page.makes("Book club")
    assert await page.opens_checkout(1) == "https://checkout.stripe.com/1"
    checkout = {"payment_status": "paid", "payment_intent": "pi_1", "client_reference_id": "1"}
    body = json.dumps({"type": "checkout.session.completed", "data": {"object": checkout}}).encode()
    for secret, credits in ((b"whsec_other", "$0.00"), (b"whsec_1", "$8.47")):
        signature = hmac.new(secret, b"1767225600." + body, hashlib.sha256).hexdigest()
        await v.told_by_stripe(body, {"Stripe-Signature": f"t=1767225600,v1={signature}"})
        assert (await page.account()).credits == credits
    return page


def test_a_whole_evening_is_said_to_each_supplier_in_its_own_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    v, suppliers = on_the_real_adapters(tmp_path, monkeypatch)
    suppliers.rents = {"NVIDIA RTX A4000": NONE_FREE, "NVIDIA RTX A5000": RENTED}

    async def evening() -> None:
        await v.opens()
        host = await signed_in_with_credits(v)
        (asked,) = suppliers.asked
        checkout = form(asked)
        assert checkout["line_items[0][price_data][unit_amount]"] == "1000"
        assert checkout["line_items[0][price_data][currency]"] == "usd"
        assert (checkout["line_items[0][quantity]"], checkout["mode"]) == ("1", "payment")
        assert checkout["client_reference_id"] == "1"

        hosts = await host.starts(FIRST)
        await v.until(1)
        rentals = suppliers.rentals
        assert [sent["gpu"]["id"] for sent in rentals] == ["NVIDIA RTX A4000", "NVIDIA RTX A5000"]
        rental = rentals[1]
        name, settings = rental["name"], rental["env"]
        assert (rental["cloud"], rental["gpu"]["count"], rental["disk"]) == ("SECURE", 1, 50)
        assert datetime.fromisoformat(rental["stopAt"]) == at(120)
        assert rental["restarts"] == {"policy": "NEVER", "terminateOnExit": True}
        assert rental["cmd"][0].startswith("#!/usr/bin/env bash")
        assert settings["ANTHROPIC_API_KEY"] == "{{ RUNPOD_SECRET_anthropic }}"
        assert settings["HF_TOKEN"] == "{{ RUNPOD_SECRET_huggingface }}"
        assert settings["TUNNEL_TOKEN"] == "the tunnel's token"

        order = read_settings(settings, SessionOrder)
        session = FrontDeskOverTheWeb(order, lambda: Line(v))
        await session.call_in(SessionNow(HaikuUse(HAIKU, 0, 0), None))
        await v.passes(seconds=3)
        assert isinstance(await host.follows(FIRST), OnItsWay)
        suppliers.session_serves = True
        await v.passes(seconds=3)
        assert await host.follows(FIRST) == Ready(hosts, f"https://{name}.voicewell.test")

        await v.until(14)
        await session.call_in(SessionNow(HaikuUse(HAIKU, 0, 0), timedelta(0)))
        await v.until(15)
        receipt = await host.receipt(FIRST)
        assert receipt is not None
        assert (receipt["hourly_price"], receipt["total"]) == ("$0.58", "$0.13")
        assert [gpu["id"] for gpu in suppliers.gpus] == ["other", "cpu"]
        assert (suppliers.tunnels, suppliers.records) == ({}, {})

        suppliers.loses_the_next_refunds_answer = True
        refunded = await host.refunds()
        assert isinstance(refunded, asks.AccountShown) and refunded.refunded == "$8.34"
        await v.passes(minutes=61)
        assert [refund["amount"] for refund in suppliers.refunds] == [834]
        assert "hasn't confirmed" not in v.owner_runs("accounts")
        await v.closes()

    asyncio.run(evening(), loop_factory=SettlingLoop)


@pytest.mark.parametrize(
    ("answered", "tried"),
    [
        (NONE_FREE, ["NVIDIA RTX A4000", "NVIDIA RTX A5000"]),
        (WRONG_ASK, ["NVIDIA RTX A4000"]),
        (FAILED, ["NVIDIA RTX A4000"]),
    ],
    ids=["none free", "a wrong ask", "failed"],
)
def test_only_runpods_words_that_none_is_free_move_a_start_on_to_the_next_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answered: Answered, tried: list[str]
) -> None:
    v, suppliers = on_the_real_adapters(tmp_path, monkeypatch)
    suppliers.rents = dict.fromkeys(("NVIDIA RTX A4000", "NVIDIA RTX A5000"), answered)

    async def evening() -> None:
        await v.opens()
        host = await signed_in_with_credits(v)
        await host.starts(FIRST)
        await v.until(0, 30)
        for gpu in suppliers.gpus:
            gpu["status"] = "ERROR"
        await v.until(6)
        assert isinstance(await host.follows(FIRST), StartFailed)
        await v.closes()

    asyncio.run(evening(), loop_factory=SettlingLoop)
    assert [rental["gpu"]["id"] for rental in suppliers.rentals] == tried
    assert [gpu["id"] for gpu in suppliers.gpus] == ["other", "cpu"]


def test_a_sign_in_that_google_fails_leaves_nothing_in_the_log_to_sign_in_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    v, suppliers = on_the_real_adapters(tmp_path, monkeypatch)
    suppliers.google_fails = True
    token = "the-persons-token"

    async def evening() -> str:
        await v.opens()
        with pytest.raises(Exception) as failed:
            await Page(v).ask(asks.SIGN_IN, asks.SignIn(token))
        await v.closes()
        return "".join(traceback.format_exception(failed.value))

    logged = asyncio.run(evening(), loop_factory=SettlingLoop)
    assert "503" in logged
    assert token not in logged
