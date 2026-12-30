from collections.abc import Sequence
from dataclasses import dataclass
from ipaddress import IPv4Interface, ip_network
from typing import Literal, Protocol

__all__ = ["HOME_NETWORKS", "Link", "Network"]

HOME_NETWORKS = tuple(map(ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


@dataclass(frozen=True)
class Link:
    address: IPv4Interface
    kind: Literal["physical", "virtual", "tunnel"]
    default_route: int | None


class Network(Protocol):
    def links(self) -> Sequence[Link]: ...
