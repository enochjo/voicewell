"""The Front desk's end of the Front desk asks (ADR 42): it makes them over the web."""

import hashlib
import hmac
import logging

import httpx2

from voicewell.renting.gpu_startup import HOST_PASS_ASK, WayIn

log = logging.getLogger(__name__)


class FrontDeskEnd:
    """Keeps the SessionGpus promises by asking each session's GPU at `session_address`.

    Each GPU's Shared secret is derived from its name and `shared_secret_key`, so a restarted Front desk
    still holds every one (ADRs 28, 42).
    """

    def __init__(self, session_address: str, shared_secret_key: str) -> None:
        self._session_address = session_address
        self._shared_secret_key = shared_secret_key.encode()

    def shared_secret(self, gpu: str) -> str:
        """The Shared secret of the GPU named `gpu`: the one its session must hold to answer this end's asks."""
        return hmac.new(self._shared_secret_key, gpu.encode(), hashlib.sha256).hexdigest()

    async def ask_host_pass(self, gpu: str) -> WayIn | None:
        shared_secret = self.shared_secret(gpu)
        try:
            async with httpx2.AsyncClient(base_url=self._session_address, timeout=10) as client:
                response = await client.request(
                    HOST_PASS_ASK.method, HOST_PASS_ASK.path, headers=HOST_PASS_ASK.headers(shared_secret)
                )
        except httpx2.TransportError:
            # A GPU that is still starting can't be reached yet.
            return None
        try:
            answer = HOST_PASS_ASK.read(response.raise_for_status().json())
        except (httpx2.HTTPStatusError, ValueError) as unreadable:
            # An answer that can't be read as its definition is recorded and counts as no answer (ADR 42).
            log.warning("GPU %s gave no Host pass: %s", gpu, unreadable)
            return None
        return WayIn(self._session_address, answer.host_pass)
