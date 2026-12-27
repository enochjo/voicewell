from datetime import datetime, timedelta

from botocore.exceptions import EndpointConnectionError

from voicewell.shared.clock import Clock

_READS = "https://shelf.fake/reads/"
_WRITES = "https://shelf.fake/writes/"


class FakeHomeShelf:
    def __init__(self, clock: Clock) -> None:
        self.files: dict[str, bytes] = {}
        self.unreachable = False
        self._clock = clock
        self._kept_at: dict[str, datetime] = {}
        self._links_end: dict[str, datetime] = {}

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

    def link_to_read(self, name: str, lasts: timedelta) -> str:
        return self._link(_READS + name, lasts)

    def link_to_write(self, name: str, lasts: timedelta) -> str:
        return self._link(_WRITES + name, lasts)

    def read_through(self, link: str) -> bytes:
        return self.get(self._followed(link, way=_READS))

    def write_through(self, link: str, content: bytes) -> None:
        self.put(self._followed(link, way=_WRITES), content)

    def _link(self, link: str, lasts: timedelta) -> str:
        self._links_end[link] = self._clock.now() + lasts
        return link

    def _followed(self, link: str, *, way: str) -> str:
        assert link.startswith(way), f"{link} doesn't open that way"
        assert self._clock.now() < self._links_end[link], f"{link} has ended"
        return link.removeprefix(way)

    def _reached(self) -> None:
        if self.unreachable:
            raise EndpointConnectionError(endpoint_url="https://shelf.fake/")
