"""The Front desk's program: puts the Front desk together on what lies outside it, and serves it, as `uv run front-desk`."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from voicewell.front_desk.accounts import Accounts
from voicewell.front_desk.accounts.google import GoogleSignIn
from voicewell.front_desk.accounts.google.adapter import GoogleTokenInfo
from voicewell.front_desk.credits import Credits
from voicewell.front_desk.credits.stripe import Stripe
from voicewell.front_desk.credits.stripe.adapter import StripeAdapter
from voicewell.front_desk.credits.tabs import Tabs
from voicewell.front_desk.database import Database
from voicewell.front_desk.groups import Groups
from voicewell.front_desk.sessions import GivenToSessions, Sessions
from voicewell.front_desk.sessions.cloudflare import Cloudflare
from voicewell.front_desk.sessions.cloudflare.adapter import CloudflareAdapter
from voicewell.front_desk.website import Website
from voicewell.gpus import Gpus, filled_in_by_runpod, packed_code
from voicewell.gpus.runpod import RunPod
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link.desk_end import desk_end
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.home_shelf.adapter import TigrisHomeShelf
from voicewell.shared.settings import log_to_output, read_settings

# The Phone page's built files, where vite.config.ts builds them.
PHONE_PAGE = Path(__file__).resolve().parents[3] / "phone_page/dist"
# The disk fly.toml mounts, which outlives deploys and restarts.
DISK = Path("/data")
# Where Stripe tells the Front desk of each payment, as scripts/accounts set-up registers it with Stripe.
STRIPE_PATH = "/stripe"


@dataclass(frozen=True)
class Outside:
    """All that lies outside the Front desk, and is handed to it: the systems it uses, and where and whose it is."""

    clock: Clock
    runpod: RunPod
    cloudflare: Cloudflare
    google: GoogleSignIn
    stripe: Stripe
    shelf: HomeShelf
    # Where its database is kept, and where the Phone page's built files are.
    disk: Path
    phone_page: Path
    # The Google email of the owner, who alone may buy with Stripe's test cards.
    owner_email: str
    given_to_sessions: GivenToSessions


@dataclass(frozen=True)
class FrontDesk:
    """The Front desk, put together. It works only while `running`. Beside a running one on the same disk, the owner's
    command uses the rest."""

    database: Database
    accounts: Accounts
    groups: Groups
    credits: Credits
    sessions: Sessions
    website: Website

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        """Until the block ends, does all the work no one waits for: copies, refunds and sessions."""
        async with self.database.running(), self.credits.running(), self.sessions.running():
            yield

    def web_app(self) -> Starlette:
        """All it answers over the web: Phones, sessions, with the code this program itself runs, and Stripe. Served, it is
        `running`."""

        async def told_by_stripe(request: Request) -> Response:
            # When this fails, Stripe is answered so, and tells again.
            await self.credits.told_by_stripe(await request.body(), request.headers)
            return Response()

        return Starlette(
            routes=[
                Route(STRIPE_PATH, told_by_stripe, methods=["POST"]),
                *desk_end(self.sessions, packed_code()),
                *self.website.routes,
            ],
            lifespan=lambda _app: self.running(),
        )


def assembled(outside: Outside) -> FrontDesk:
    """The Front desk on `outside`, the one way it is ever put together."""
    database = Database(outside.disk, outside.shelf, outside.clock)
    accounts = Accounts(database, outside.google)
    groups = Groups(database)
    tabs = Tabs(database, outside.clock)
    credits = Credits(database, outside.clock, outside.stripe, tabs)
    gpus = Gpus(outside.runpod, outside.clock)
    sessions = Sessions(database, groups, tabs, gpus, outside.cloudflare, outside.clock, outside.given_to_sessions)
    website = Website(database, accounts, groups, credits, sessions, outside.owner_email, outside.phone_page)
    return FrontDesk(database, accounts, groups, credits, sessions, website)


@dataclass(frozen=True)
class FrontDeskSettings:
    """The Front desk's settings, each read from the variable of its name in capitals, such as OWNER_EMAIL."""

    # The RunPod account's API key, which rents and ends every session's GPU.
    runpod_api_key: str
    # Voicewell's Google sign-in client, which Phones sign in with.
    google_client_id: str
    owner_email: str
    # Where a session's GPU reaches this Front desk, such as https://voicewell.stream. Each session's own Session
    # address is made under its domain.
    front_desk_address: str
    # Stripe's secret key, a test key until buying opens to every Account, and the secret Stripe signs what it tells
    # the Front desk with.
    stripe_secret_key: str
    stripe_webhook_secret: str
    # The Cloudflare token that may edit only tunnels and that domain's DNS, with which each session's address is made.
    cloudflare_api_token: str
    # The Home shelf's bucket and the key to all of it, with which the Front desk keeps a copy of its database there.
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
    # The names of the RunPod secrets a session's GPU reads the Anthropic key and the Hugging Face token from, so no key
    # travels in a rental request.
    anthropic_key_runpod_secret: str
    huggingface_token_runpod_secret: str


def real_outside() -> Outside:
    """The real systems outside the deployed Front desk, stopping the program with each missing or wrong setting named."""
    settings = read_settings(os.environ, FrontDeskSettings)
    domain = urlparse(settings.front_desk_address).hostname
    assert domain is not None, "the Front desk's address names its domain"
    return Outside(
        clock=SystemClock(),
        runpod=RunPodAdapter(settings.runpod_api_key),
        cloudflare=CloudflareAdapter(settings.cloudflare_api_token, domain),
        google=GoogleTokenInfo(settings.google_client_id),
        stripe=StripeAdapter(settings.stripe_secret_key, settings.stripe_webhook_secret, settings.front_desk_address),
        shelf=TigrisHomeShelf(
            settings.tigris_home_bucket, "", settings.tigris_home_key_id, settings.tigris_home_secret
        ),
        disk=DISK,
        phone_page=PHONE_PAGE,
        owner_email=settings.owner_email,
        given_to_sessions=GivenToSessions(
            settings.front_desk_address,
            filled_in_by_runpod(settings.anthropic_key_runpod_secret),
            filled_in_by_runpod(settings.huggingface_token_runpod_secret),
        ),
    )


def main() -> None:
    """Serves the Front desk on port 8080, with the Phone page as built into PHONE_PAGE."""
    log_to_output()
    uvicorn.run(assembled(real_outside()).web_app(), host="0.0.0.0", port=8080)  # every interface of its host
