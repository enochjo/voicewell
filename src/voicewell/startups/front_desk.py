"""The Front desk's startup: puts the Front desk together and serves it, as `uv run front-desk`."""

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
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voicewell.front_desk.accounts import Accounts
from voicewell.front_desk.accounts.google_sign_in import GoogleSignIn
from voicewell.front_desk.accounts.google_sign_in.adapter import GoogleTokenInfo
from voicewell.front_desk.credits import Credits
from voicewell.front_desk.credits.stripe import Stripe
from voicewell.front_desk.credits.stripe.adapter import StripeAdapter
from voicewell.front_desk.database import FrontDeskDatabase
from voicewell.front_desk.renting import Renting
from voicewell.front_desk.renting.cloudflare import Cloudflare
from voicewell.front_desk.renting.cloudflare.adapter import CloudflareAdapter
from voicewell.front_desk.renting.code import packed_code
from voicewell.front_desk.renting.runpod import RunPod
from voicewell.front_desk.renting.runpod.adapter import RunPodAdapter
from voicewell.front_desk.renting.session_gpus import CODE_PATH, SessionGpus
from voicewell.front_desk.renting.session_gpus.adapter import RunPodSessionGpus
from voicewell.shared.candidates import TODAY
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.front_desk_asks import SESSION_ENDED
from voicewell.shared.home_shelf import HomeShelf
from voicewell.shared.home_shelf.adapter import VOICES_FOLDER, TigrisHomeShelf
from voicewell.shared.phone_link import NOT_LET_IN_STATUS, answering, answering_at_the_front_desk
from voicewell.shared.settings import read_settings
from voicewell.shared.voice_files import voices_relay
from voicewell.startups import log_to_output

# The checkout the Front desk runs from, and where its Phone page's built files are, as vite.config.ts builds them.
CHECKOUT = Path(__file__).resolve().parents[3]
PHONE_PAGE_FILES = CHECKOUT / "phone_page/dist"
# The Front desk's database, on the disk fly.toml mounts at /data, which outlives deploys and restarts.
DATABASE = Path("/data/voicewell.sqlite3")
# Where Stripe tells the Front desk of each payment, as scripts/set-up-accounts registers it with Stripe.
STRIPE_PATH = "/stripe"


@dataclass(frozen=True)
class FrontDeskSettings:
    """The Front desk's settings, each read from the variable of its name in capitals, such as OWNER_EMAIL."""

    # The RunPod account's API key, which rents and ends every session's GPU.
    runpod_api_key: str
    # Voicewell's Google sign-in client, which Phones sign in with.
    google_client_id: str
    # The owner's Google email, whose Account alone is offered Buy while Stripe's keys are test keys.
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
    # The Home shelf's bucket and the key to all of it, with which the Front desk keeps a copy of its database there
    # and each session's Group's Enrolled voices.
    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str
    # The names of the RunPod secrets a session's GPU reads the Anthropic key and the Hugging Face token from, so no key
    # travels in a rental request.
    anthropic_key_runpod_secret: str
    huggingface_token_runpod_secret: str


def front_desk(desk: "FrontDesk", phone_page_files: Path, code: bytes) -> Starlette:
    """The Phone page and its asks, through `desk`'s Renting and Accounts; Stripe's word of payments, for its Credits;
    and only with a session's Shared secret, `code`, its Group's voice files and the report that it has ended."""
    renting, accounts, credits, voices = desk.renting, desk.accounts, desk.credits, desk.voices

    async def told_by_stripe(request: Request) -> Response:
        await credits.delivered_by_stripe(await request.body(), request.headers)
        return Response()

    async def hand_out_the_code(request: Request) -> Response:
        if renting.group_carrying(request.headers) is None:
            return Response(status_code=NOT_LET_IN_STATUS)
        return Response(code, media_type="application/gzip")

    @asynccontextmanager
    async def watching_sessions(_app: Starlette) -> AsyncIterator[None]:
        async with renting.watching(), credits.refunding():
            yield

    return Starlette(
        lifespan=watching_sessions,
        routes=[
            *answering_at_the_front_desk(renting, accounts),
            Route(CODE_PATH, hand_out_the_code),
            *answering((SESSION_ENDED,), renting, lambda request: renting.group_carrying(request.headers) is not None),
            Route(STRIPE_PATH, told_by_stripe, methods=["POST"]),
            *voices_relay(voices, renting.group_carrying),
            Mount("/", StaticFiles(directory=phone_page_files, html=True)),
        ],
    )


def main() -> None:
    """Serves the Front desk on port 8080, first stopping with each missing or wrong setting named. The Phone page must
    be built first, into PHONE_PAGE_FILES."""
    log_to_output()
    settings = read_settings(os.environ, FrontDeskSettings)
    # The code this Front desk was deployed with, so every session runs the newest merge.
    app = front_desk(put_together(settings), PHONE_PAGE_FILES, packed_code(CHECKOUT))
    uvicorn.run(app, host="0.0.0.0", port=8080)  # the Front desk answers on every interface of its host


def put_together(settings: FrontDeskSettings) -> "FrontDesk":
    """The Front desk's modules on its database, with `settings`. The owner's commands, run beside the Front desk on its
    machine, put them together the same way."""
    clock = SystemClock()
    runpod = RunPodAdapter(settings.runpod_api_key)
    domain = urlparse(settings.front_desk_address).hostname
    assert domain is not None, "the Front desk's address names its domain"
    return assembled(
        runpod,
        RunPodSessionGpus(
            runpod,
            settings.front_desk_address,
            settings.anthropic_key_runpod_secret,
            settings.huggingface_token_runpod_secret,
        ),
        CloudflareAdapter(settings.cloudflare_api_token, domain),
        clock,
        DATABASE,
        TigrisHomeShelf(settings.tigris_home_bucket, "", settings.tigris_home_key_id, settings.tigris_home_secret),
        TigrisHomeShelf(
            settings.tigris_home_bucket, VOICES_FOLDER, settings.tigris_home_key_id, settings.tigris_home_secret
        ),
        StripeAdapter(settings.stripe_secret_key, settings.stripe_webhook_secret, settings.front_desk_address),
        GoogleTokenInfo(settings.google_client_id),
        settings.owner_email,
        # A session hears as today's build.
        TODAY.memory_gb,
    )


@dataclass(frozen=True)
class FrontDesk:
    """The Front desk's modules, put together on its one database: Renting, the Accounts, their Credits, and the shelf
    of Groups' Enrolled voices."""

    renting: Renting
    accounts: Accounts
    credits: Credits
    voices: HomeShelf


def assembled(
    runpod: RunPod,
    gpus: SessionGpus,
    cloudflare: Cloudflare,
    clock: Clock,
    database: Path,
    shelf: HomeShelf,
    voices: HomeShelf,
    stripe: Stripe,
    google: GoogleSignIn,
    owner_email: str,
    memory_gb: int,
) -> FrontDesk:
    """The Front desk's modules on its outside systems, its database in the file `database`, copied to `shelf`, owned by
    the Account whose Google email is `owner_email`, its sessions needing `memory_gb` GB of GPU memory."""
    kept = FrontDeskDatabase(database, shelf)
    credits = Credits(kept, clock, stripe)
    accounts = Accounts(kept, google, owner_email, credits, voices)
    renting = Renting(runpod, clock, gpus, cloudflare, memory_gb, kept, accounts, credits)
    return FrontDesk(renting, accounts, credits, voices)
