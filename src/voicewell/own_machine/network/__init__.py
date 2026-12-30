from collections.abc import Sequence
from ipaddress import ip_network
from typing import Protocol

__all__ = ["HOME_NETWORKS", "Network"]

HOME_NETWORKS = tuple(map(ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


class Network(Protocol):
    def addresses(self) -> Sequence[str]: ...
