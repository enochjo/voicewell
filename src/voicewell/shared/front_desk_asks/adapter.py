"""The adapter of an ended session's port to the Front desk: it reports to the Front desk's own address."""

import httpx2

from voicewell.shared.front_desk_asks import SessionReport


class FrontDeskSessionReports:
    """Reports to the Front desk at `front_desk_address`, for the session whose Shared secret is `shared_secret`."""

    def __init__(self, front_desk_address: str, shared_secret: str) -> None:
        self._front_desk_address = front_desk_address
        self._shared_secret = shared_secret

    async def report(self, made: SessionReport) -> bool:
        ask = made.as_an_ask()
        return await ask.make(self._front_desk_address, self._shared_secret, httpx2.AsyncHTTPTransport()) is not None
