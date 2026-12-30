import errno
import socket
from collections.abc import Iterator, Sequence
from ipaddress import ip_address

import ifaddr

from voicewell.own_machine.network import HOME_NETWORKS

__all__ = ["ThisMachinesNetwork"]

_NOT_REACHED_BY_PHONES = ("br-", "bridge", "docker", "ppp", "tailscale", "tap", "tun", "utun", "veth", "virbr", "wg")
_ANYWHERE_ELSE = ("192.0.2.1", 9)


class ThisMachinesNetwork:
    def addresses(self) -> Sequence[str]:
        first = _sends_from()
        return sorted(_on_a_home_network(), key=lambda address: address != first)


def _on_a_home_network() -> Iterator[str]:
    for adapter in ifaddr.get_adapters():
        if adapter.name.startswith(_NOT_REACHED_BY_PHONES):
            continue
        for found in adapter.ips:
            if isinstance(found.ip, str) and any(ip_address(found.ip) in network for network in HOME_NETWORKS):
                yield found.ip


def _sends_from() -> str | None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sending:
        try:
            sending.connect(_ANYWHERE_ELSE)
        except OSError as error:
            if error.errno not in {errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN}:
                raise
            return None
        return str(sending.getsockname()[0])
