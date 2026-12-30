from collections.abc import Sequence
from ipaddress import IPv4Interface

from voicewell.own_machine.network import Link


class FakeNetwork:
    def __init__(self, *addresses: str) -> None:
        self.now: Sequence[Link] = ()
        self.gives(*addresses)

    def gives(self, *addresses: str) -> None:
        self.now = [Link(IPv4Interface(f"{address}/24"), "physical", place) for place, address in enumerate(addresses)]

    def links(self) -> Sequence[Link]:
        return self.now
