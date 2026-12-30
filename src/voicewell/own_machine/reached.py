import ssl
import sys
from pathlib import Path
from typing import Protocol

from voicewell.own_machine.certificates import Certificates
from voicewell.own_machine.network import Network
from voicewell.shared.clock import Clock

__all__ = ["AtOwnAddress", "OnTheWifi", "Reached"]


class Reached(Protocol):
    @property
    def address(self) -> str: ...

    @property
    def authority(self) -> bytes | None: ...

    @property
    def tls(self) -> ssl.SSLContext | None: ...

    def has_moved(self) -> bool: ...


class AtOwnAddress:
    authority = None
    tls = None

    def __init__(self, address: str) -> None:
        self.address = address

    def has_moved(self) -> bool:
        return False


class OnTheWifi:
    def __init__(self, folder: Path, network: Network, clock: Clock, *, port: int) -> None:
        self._network = network
        self._port = port
        self._certificates = Certificates(folder, clock)
        self._addresses = network.addresses()
        if not self._addresses:
            sys.exit(
                "This machine has no address on a home network, so phones can't reach it. Connect it to your Wi-Fi, or "
                "give it an HTTPS address of its own with scripts/run-at-home --ask."
            )
        self._certificates.serve(self._addresses)

    @property
    def address(self) -> str:
        return f"https://{self._addresses[0]}:{self._port}"

    @property
    def authority(self) -> bytes:
        return self._certificates.authority

    @property
    def tls(self) -> ssl.SSLContext:
        return self._certificates.serves

    def has_moved(self) -> bool:
        was, now = self.address, self._network.addresses()
        if now and now != self._addresses:
            self._certificates.serve(now)
            self._addresses = now
        return self.address != was
