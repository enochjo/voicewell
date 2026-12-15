"""The Session GPUs port's adapter: each session's GPU rented on RunPod from its template, installing the Front desk's
own code as it boots, and reached through the one tunnel at the Session address."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import httpx2

from voicewell.renting.card import Card
from voicewell.renting.front_desk_asks import FrontDeskAsk
from voicewell.renting.runpod import SESSION, RunPod
from voicewell.renting.session_gpus import CODE_PATH, SessionGpuSettings
from voicewell.settings import as_environment

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

START_UP = (Path(__file__).parent / "start.sh").read_text()


@dataclass(frozen=True)
class RunPodSecrets:
    """The names of the RunPod secrets a session's GPU reads its keys from: the Anthropic key, the Session key's id and
    secret, and the tunnel's token."""

    anthropic_key: str
    session_key_id: str
    session_key_secret: str
    tunnel_token: str


class RunPodSessionGpus:
    """Keeps the Session GPUs port's promises on `runpod`, each GPU reached at `session_address`. A GPU fetches its code
    from the Front desk at `front_desk_address`, and keeps its Group's voices in the Home shelf's `home_shelf_bucket`.
    Its keys reach it only as the RunPod secrets `secrets` names, so no key is in a rental request."""

    def __init__(
        self,
        runpod: RunPod,
        session_address: str,
        front_desk_address: str,
        home_shelf_bucket: str,
        secrets: RunPodSecrets,
    ) -> None:
        self._runpod = runpod
        self.session_address = session_address
        self._code_address = front_desk_address.rstrip("/") + CODE_PATH
        self._home_shelf_bucket = home_shelf_bucket
        self._secrets = secrets

    async def start(self, card: Card, group: str, shared_secret: str, stop_at: datetime) -> str | None:
        settings = SessionGpuSettings(
            group,
            shared_secret,
            _secret(self._secrets.anthropic_key),
            self._home_shelf_bucket,
            _secret(self._secrets.session_key_id),
            _secret(self._secrets.session_key_secret),
            stop_at,
        )
        # The start-up's own: where it fetches the code, and the tunnel's token.
        start_up = {"CODE_ADDRESS": self._code_address, "TUNNEL_TOKEN": _secret(self._secrets.tunnel_token)}
        return await self._runpod.rent_to_run(
            card, SESSION, START_UP, as_environment(settings) | start_up, stop_at, lambda _request: None
        )

    async def ask[Answer: DataclassInstance](
        self, front_desk_ask: FrontDeskAsk[Answer], shared_secret: str
    ) -> Answer | None:
        # A connection of its own per ask, so no ask depends on another.
        return await front_desk_ask.make(self.session_address, shared_secret, httpx2.AsyncHTTPTransport())


def _secret(name: str) -> str:
    """What RunPod fills in, as the GPU starts, with the value of its secret named `name`."""
    # docs.runpod.io/pods/templates/secrets
    return f"{{{{ RUNPOD_SECRET_{name} }}}}"
