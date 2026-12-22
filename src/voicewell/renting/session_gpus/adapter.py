"""The Session GPUs port's adapter: each session's GPU rented on RunPod from its template, installing the Front desk's
own code as it boots, and reached through its own tunnel at its Session address."""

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


class RunPodSessionGpus:
    """Keeps the Session GPUs port's promises on `runpod`. A GPU fetches its code from, and reaches its Group's voices
    through, the Front desk at `front_desk_address`. The Anthropic key and the Hugging Face token reach it only as the
    RunPod secrets named `anthropic_key_secret` and `huggingface_token_secret`, so a rental request holds no
    account-wide key, only its own tunnel's token."""

    def __init__(
        self, runpod: RunPod, front_desk_address: str, anthropic_key_secret: str, huggingface_token_secret: str
    ) -> None:
        self._runpod = runpod
        self._front_desk_address = front_desk_address
        self._code_address = front_desk_address.rstrip("/") + CODE_PATH
        self._anthropic_key_secret = anthropic_key_secret
        self._huggingface_token_secret = huggingface_token_secret

    async def start(
        self, card: Card, shared_secret: str, tunnel_token: str, stop_at: datetime, group_name: str
    ) -> str | None:
        settings = SessionGpuSettings(
            shared_secret,
            self._front_desk_address,
            _secret(self._anthropic_key_secret),
            _secret(self._huggingface_token_secret),
            stop_at,
            group_name,
        )
        # The start-up's own: where it fetches the code, and the tunnel's token.
        start_up = {"CODE_ADDRESS": self._code_address, "TUNNEL_TOKEN": tunnel_token}
        return await self._runpod.rent_to_run(
            card, SESSION, START_UP, as_environment(settings) | start_up, stop_at, lambda _request: None
        )

    async def ask[Answer: DataclassInstance](
        self, front_desk_ask: FrontDeskAsk[Answer], session_address: str, shared_secret: str
    ) -> Answer | None:
        # A connection of its own per ask, so no ask depends on another.
        return await front_desk_ask.make(session_address, shared_secret, httpx2.AsyncHTTPTransport())


def _secret(name: str) -> str:
    """What RunPod fills in, as the GPU starts, with the value of its secret named `name`."""
    # docs.runpod.io/pods/templates/secrets
    return f"{{{{ RUNPOD_SECRET_{name} }}}}"
