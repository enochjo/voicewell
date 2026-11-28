"""The Session app: the app a session runs in, on the GPU started for that session (ADR 26).

It offers its jobs to the program's startup, which hands them on: giving a Host pass to GPU startup's GPU end
(ADR 42), and answering each caller to the Phone link (ADR 40). It knows neither the Front desk asks nor the
Shared secret.
"""

import secrets

from voicewell.phone_link import Admission, Arrival, Phone, SessionReady

__all__ = ["SessionApp"]


class SessionApp:
    """One session, from its start until its GPU is ended."""

    def __init__(self) -> None:
        self._unused_host_passes: set[str] = set()

    async def give_host_pass(self) -> str:
        """A fresh Host pass, which lets the one Phone that first arrives with it into the session as the Host's Phone."""
        host_pass = secrets.token_urlsafe(16)
        self._unused_host_passes.add(host_pass)
        return host_pass

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Keeps the Admitting promise: a Phone arriving with an unused Host pass is the Host's Phone, and is told the
        session is ready; any other is refused.
        """
        if arrival.host_pass not in self._unused_host_passes:
            return Admission.REFUSED
        self._unused_host_passes.remove(arrival.host_pass)
        await phone.tell(SessionReady())
        return Admission.HOSTS_PHONE
