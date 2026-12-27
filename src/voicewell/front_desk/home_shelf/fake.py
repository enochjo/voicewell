from datetime import datetime

from botocore.exceptions import EndpointConnectionError

from voicewell.shared.clock import Clock


class FakeHomeShelf:
    def __init__(self, clock: Clock) -> None:
        self.files: dict[str, bytes] = {}
        self.unreachable = False
        self._clock = clock
        self._kept_at: dict[str, datetime] = {}

    def put(self, name: str, content: bytes) -> None:
        self._reached()
        self.files[name] = content
        self._kept_at[name] = self._clock.now()

    def names(self, folder: str) -> list[str]:
        self._reached()
        return [name for name in self.files if name.startswith(folder)]

    def get(self, name: str) -> bytes:
        self._reached()
        return self.files[name]

    def kept_at(self, folder: str) -> dict[str, datetime]:
        return {name: self._kept_at[name] for name in self.names(folder)}

    def address(self, folder: str) -> str:
        return f"https://shelf.fake/{folder}"

    def _reached(self) -> None:
        if self.unreachable:
            raise EndpointConnectionError(endpoint_url=self.address(""))
