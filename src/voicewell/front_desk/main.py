import logging
import os
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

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
from voicewell.front_desk.credits import Credits
from voicewell.front_desk.credits.stripe import Stripe
from voicewell.front_desk.credits.stripe.adapter import StripeAdapter
from voicewell.front_desk.credits.tabs import Tabs
from voicewell.front_desk.database import Database
from voicewell.front_desk.groups import Groups
from voicewell.front_desk.guarded import guarded
from voicewell.front_desk.home_shelf import HomeShelf
from voicewell.front_desk.home_shelf.adapter import TigrisHomeShelf
from voicewell.front_desk.sessions import GivenToSessions, Rentals, Sessions
from voicewell.front_desk.sessions.cloudflare import Cloudflare
from voicewell.front_desk.sessions.cloudflare.adapter import CloudflareAdapter
from voicewell.front_desk.website import Website
from voicewell.gpus import Gpus, filled_in_by_runpod, packed_code
from voicewell.gpus.runpod import RunPod
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link.desk_end import DeskEnd
from voicewell.shared.settings import log_to_output, read_settings

PHONE_PAGE = Path(__file__).resolve().parents[3] / "phone_page/dist"
_DISK = Path("/data")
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
    given_to_sessions: GivenToSessions


@dataclass(frozen=True)
class FrontDesk:
    database: Database
    accounts: Accounts
    groups: Groups
    credits: Credits
    sessions: Sessions
    website: Website
    phone_page: Path
    any_session_address: str

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None, None]:
        async with self.database.running(), self.credits.running(), self.sessions.running():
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
        )
        return guarded(app, self.any_session_address)


def assembled(outside: Outside) -> FrontDesk:
    database = Database(outside.disk, outside.shelf, outside.clock)
    accounts = Accounts(database, outside.google, outside.owner_email, clock=outside.clock)
    groups = Groups(database)
    tabs = Tabs(database, outside.clock)
    hosts_credits = Credits(database, outside.clock, outside.stripe, tabs=tabs)
    gpus = Gpus(outside.runpod, outside.clock)
    rentals = Rentals(gpus, outside.cloudflare, outside.clock, given=outside.given_to_sessions)
    sessions = Sessions(database, groups, tabs, rentals=rentals, clock=outside.clock)
    website = Website(database, accounts, groups, hosts_credits=hosts_credits, sessions=sessions)
    any_session_address = outside.cloudflare.address("*")
    return FrontDesk(
        database, accounts, groups, hosts_credits, sessions, website, outside.phone_page, any_session_address
    )


@dataclass(frozen=True)
class FrontDeskSettings:
    runpod_api_key: str
    google_client_id: str
    owner_email: str
    front_desk_address: str
    stripe_secret_key: str
    stripe_webhook_secret: str
    cloudflare_api_token: str
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
    anthropic_key_runpod_secret: str
    huggingface_token_runpod_secret: str


def real_outside(made: Callable[[], httpx2.AsyncBaseTransport]) -> Outside:
    settings = read_settings(os.environ, FrontDeskSettings)
    domain = urlparse(settings.front_desk_address).hostname
    assert domain is not None, "the Front desk's address names its domain"
    clock = SystemClock()
    return Outside(
        clock=clock,
        runpod=RunPodAdapter(settings.runpod_api_key, made),
        cloudflare=CloudflareAdapter(settings.cloudflare_api_token, made, domain=domain),
        google=GoogleAdapter(settings.google_client_id, clock, made),
        stripe=StripeAdapter(
            settings.stripe_secret_key,
            made,
            webhook_secret=settings.stripe_webhook_secret,
            phone_page_address=settings.front_desk_address,
        ),
        shelf=TigrisHomeShelf(
            settings.tigris_home_bucket,
            folder="",
            key_id=settings.tigris_home_key_id,
            secret=settings.tigris_home_secret,
        ),
        disk=_DISK,
        phone_page=PHONE_PAGE,
        owner_email=settings.owner_email,
        given_to_sessions=GivenToSessions(
            settings.front_desk_address,
            filled_in_by_runpod(settings.anthropic_key_runpod_secret),
            filled_in_by_runpod(settings.huggingface_token_runpod_secret),
        ),
    )


def main() -> None:
    log_to_output(logging.INFO)
    uvicorn.run(assembled(real_outside(httpx2.AsyncHTTPTransport)).web_app(), host="0.0.0.0", port=8080)
