"""The Session app: the app a session runs in, on the GPU started for that session (ADR 26).

It offers its jobs to the program's startup, which hands them on: giving a Host pass to GPU startup's GPU end
(ADR 42), and answering each caller to the Phone link (ADR 40). It knows neither the Front desk asks nor the
Shared secret.
"""

import secrets

from voicewell.phone_link import (
    Admission,
    Arrival,
    ArrivalWithHostPass,
    ArrivalWithInvite,
    GuestsPhone,
    HostsPhone,
    Phone,
)

__all__ = ["SessionApp"]


class SessionApp:
    """One session, from its start until its GPU is ended."""

    def __init__(self) -> None:
        self._unused_host_passes: set[str] = set()
        # One invite for the whole session, so every Phone the Host shares it with gets in (ADR 49).
        self._invite = secrets.token_urlsafe(16)

    async def give_host_pass(self) -> str:
        """A fresh Host pass, which lets the one Phone that first arrives with it into the session as the Host's Phone."""
        host_pass = secrets.token_urlsafe(16)
        self._unused_host_passes.add(host_pass)
        return host_pass

    async def admit(self, arrival: Arrival, phone: Phone) -> Admission:
        """Keeps the Admitting promise: a Phone arriving with an unused Host pass is the Host's Phone, and is told so
        with the session's invite; one arriving with the session's invite is a Guest's Phone, and is told so; any other
        is refused.
        """
        match arrival:
            case ArrivalWithHostPass(host_pass) if host_pass in self._unused_host_passes:
                self._unused_host_passes.remove(host_pass)
                await phone.tell(HostsPhone(self._invite))
                return Admission.HOSTS_PHONE
            case ArrivalWithInvite(invite) if invite == self._invite:
                await phone.tell(GuestsPhone())
                return Admission.GUESTS_PHONE
            case _:
                return Admission.REFUSED
