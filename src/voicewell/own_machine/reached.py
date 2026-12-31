import sys
from collections.abc import Sequence
from itertools import count
from pathlib import Path
from typing import Protocol

from voicewell.own_machine.certificates import Certificates
from voicewell.own_machine.network import HOME_NETWORKS, Link, Network
from voicewell.shared.clock import Clock
from voicewell.shared.serving import Listening, PortTaken, listens, listens_to_phones

__all__ = ["AtOwnAddress", "OnTheWifi", "Reached", "free_port", "listens_for"]

_JOINS_ONLY_TWO = 31


class Reached(Protocol):
    @property
    def addresses(self) -> Sequence[str]: ...

    @property
    def certificates(self) -> Certificates | None: ...

    @property
    def may_be_overheard(self) -> bool: ...

    def has_moved(self) -> bool: ...


class AtOwnAddress:
    certificates = None
    may_be_overheard = True

    def __init__(self, address: str) -> None:
        self.addresses = (address,)

    def has_moved(self) -> bool:
        return False


class OnTheWifi:
    may_be_overheard = False

    def __init__(self, folder: Path, network: Network, clock: Clock, *, port: int) -> None:
        self._network = network
        self._port = port
        self.certificates = Certificates(folder, clock)
        self._found = _reached_by_phones(network.links())
        if not self._found:
            sys.exit(
                "This machine has no address on a home network, so phones can't reach it. Connect it to your Wi-Fi, or "
                "give it an HTTPS address of its own with scripts/run-at-home --ask."
            )
        self.certificates.serve(self._found)

    @property
    def addresses(self) -> Sequence[str]:
        return [f"https://{found}:{self._port}" for found in self._found]

    def has_moved(self) -> bool:
        was = self._found
        self._found = _reached_by_phones(self._network.links()) or was
        self.certificates.serve(self._found)
        return self._found[0] != was[0]


def listens_for(own_address: str | None, port: int) -> Listening:
    opened = _opened(own_address, port)
    if isinstance(opened, PortTaken):
        sys.exit(f"{opened} Or have Voicewell take another port with scripts/run-at-home --ask.")
    return opened


def free_port(usual: int, own_address: str | None) -> int:
    return next(port for port in count(usual) if _is_free(port, own_address))


def _is_free(port: int, own_address: str | None) -> bool:
    opened = _opened(own_address, port)
    if isinstance(opened, PortTaken):
        return False
    for each in opened:
        each.close()
    return True


def _opened(own_address: str | None, port: int) -> Listening | PortTaken:
    try:
        return listens_to_phones(port) if own_address is None else listens(port)
    except PortTaken as taken:
        return taken


def _reached_by_phones(links: Sequence[Link]) -> Sequence[str]:
    reached = filter(_may_reach_phones, links)
    main_first = sorted(reached, key=lambda link: (link.default_route is None, link.default_route or 0))
    return [str(link.address.ip) for link in main_first]


def _may_reach_phones(link: Link) -> bool:
    return (
        _joins_a_network(link)
        and link.address.network.prefixlen < _JOINS_ONLY_TWO
        and any(link.address.ip in network for network in HOME_NETWORKS)
    )


def _joins_a_network(link: Link) -> bool:
    match link.kind:
        case "physical":
            return True
        case "virtual":
            return link.default_route is not None
        case "tunnel":
            return False
