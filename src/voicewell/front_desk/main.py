import logging
import os
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

import httpx2
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp

from voicewell.front_desk.accounts import Accounts
from voicewell.front_desk.accounts.google import GoogleSignIn
from voicewell.front_desk.accounts.google.adapter import GoogleAdapter
from voicewell.front_desk.credits import Credits, Tabs
from voicewell.front_desk.credits.stripe import Stripe
from voicewell.front_desk.credits.stripe.adapter import StripeAdapter
from voicewell.front_desk.gpu_starts import GpuStarts
from voicewell.front_desk.guarded import guarded_beside_google
from voicewell.front_desk.kept_copy import KeptCopy, opened
from voicewell.front_desk.sessions import Rentals, Sessions
from voicewell.front_desk.sessions.cloudflare import Cloudflare
from voicewell.front_desk.sessions.cloudflare.adapter import CloudflareAdapter
from voicewell.front_desk.website import Website
from voicewell.front_desk.website.asks import NOT_PAID, PAID
from voicewell.gpus import Gpus, packed_code
from voicewell.gpus.runpod import RunPod
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.hosting.groups import Groups
from voicewell.hosting.phone_page import MOST_BYTES_ASKED, PHONE_PAGE
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import DeskEnd
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.home_shelf.adapter import TigrisHomeShelf
from voicewell.shared.settings import log_to_output, read_settings

_DISK = Path("/data")
_DOMAIN = "voicewell.stream"
_ADDRESS = f"https://{_DOMAIN}"
STRIPE_PATH = "/stripe"


@dataclass(frozen=True)
class Outside:
    clock: Clock
    runpod: RunPod
    cloudflare: Cloudflare
    google: GoogleSignIn
    stripe: Stripe
    shelf: HomeShelf
    disk: Path
    phone_page: Path
    owner_email: str
    address: str


@dataclass(frozen=True)
class FrontDesk:
    copy: KeptCopy
    accounts: Accounts
    groups: Groups
    credits: Credits
    sessions: Sessions
    gpu_starts: GpuStarts
    website: Website
    phone_page: Path
    any_session_address: str
    checkout_pages: str

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        async with self.copy.running(), self.credits.running(), self.sessions.running(), self.gpu_starts.running():
            yield

    def web_app(self) -> ASGIApp:

        async def told_by_stripe(request: Request) -> Response:
            await self.credits.told_by_stripe(await request.body(), request.headers)
            return Response()

        app = Starlette(
            routes=[
                Route(STRIPE_PATH, told_by_stripe, methods=["POST"]),
                *DeskEnd(self.sessions.calling_in, packed_code()).routes,
                *self.website.routes,
                Mount("/", StaticFiles(directory=self.phone_page, html=True)),
            ],
            lifespan=lambda _app: self.running(),
            max_body_size=MOST_BYTES_ASKED,
        )
        return guarded_beside_google(app, self.any_session_address, checkout_pages=self.checkout_pages)


def assembled(outside: Outside) -> FrontDesk:
    database = opened(outside.disk, outside.shelf)
    copy = KeptCopy(database, outside.shelf, outside.clock)
    accounts = Accounts(database, outside.google, outside.owner_email, clock=outside.clock)
    groups = Groups(database)
    tabs = Tabs(database, outside.clock)
    hosts_credits = Credits(database, outside.clock, outside.stripe, tabs=tabs)
    gpus = Gpus(outside.runpod, outside.clock)
    rentals = Rentals(gpus, outside.cloudflare, outside.clock, address=outside.address)
    sessions = Sessions(database, groups, tabs, rentals=rentals, clock=outside.clock)
    website = Website(database, accounts, groups, hosts_credits=hosts_credits, sessions=sessions)
    any_session_address = outside.cloudflare.address("*")
    return FrontDesk(
        copy,
        accounts,
        groups,
        hosts_credits,
        sessions,
        GpuStarts(database, outside.runpod, outside.clock),
        website,
        outside.phone_page,
        any_session_address,
        outside.stripe.checkout_pages,
    )


@dataclass(frozen=True)
class _FrontDeskSettings:
    runpod_api_key: str
    google_client_id: str
    owner_email: str
    stripe_secret_key: str
    stripe_webhook_secret: str
    cloudflare_api_token: str
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str


def real_outside(made: Callable[[], httpx2.AsyncBaseTransport]) -> Outside:
    settings = read_settings(os.environ, _FrontDeskSettings)
    clock = SystemClock()
    return Outside(
        clock=clock,
        runpod=RunPodAdapter(settings.runpod_api_key, made),
        cloudflare=CloudflareAdapter(settings.cloudflare_api_token, made, domain=_DOMAIN),
        google=GoogleAdapter(settings.google_client_id, clock, made),
        stripe=StripeAdapter(
            settings.stripe_secret_key,
            made,
            webhook_secret=settings.stripe_webhook_secret,
            paid_address=_ADDRESS + PAID,
            not_paid_address=_ADDRESS + NOT_PAID,
        ),
        shelf=TigrisHomeShelf(
            settings.tigris_home_bucket,
            key_id=settings.tigris_home_key_id,
            secret=settings.tigris_home_secret,
        ),
        disk=_DISK,
        phone_page=PHONE_PAGE,
        owner_email=settings.owner_email,
        address=_ADDRESS,
    )


def main() -> None:
    log_to_output(logging.INFO)
    uvicorn.run(assembled(real_outside(httpx2.AsyncHTTPTransport)).web_app(), host="0.0.0.0", port=8080)
