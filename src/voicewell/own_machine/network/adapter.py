import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from ipaddress import IPv4Interface
from pathlib import Path
from typing import Literal

import ifaddr

from voicewell.own_machine.network import Link

__all__ = ["ThisMachinesNetwork"]

type _Kind = Literal["physical", "virtual", "tunnel"]

_INTERFACES, _ROUTES = Path("/sys/class/net"), Path("/proc/net/route")
_JOINS_TWO_MACHINES = 0x10
_ANYWHERE = "00000000"
_ASKS_MACOS_FOR_ROUTES = ("netstat", "-rn", "-f", "inet")
_ONLY_FOR_ITS_OWN_INTERFACE = "I"
_VIRTUAL_ON_MACOS = ("bond", "bridge", "vlan", "vmnet", "vnic")


@dataclass(frozen=True)
class _ToldApart:
    kind_of: Callable[[str], _Kind | None]
    default_routes: Mapping[str, int]


class ThisMachinesNetwork:
    def links(self) -> Sequence[Link]:
        told = _on_macos() if sys.platform == "darwin" else _on_linux()
        return [
            Link(IPv4Interface(f"{found.ip}/{found.network_prefix}"), kind, told.default_routes.get(name))
            for adapter in ifaddr.get_adapters()
            if (kind := told.kind_of(name := adapter.name.partition(":")[0])) is not None
            for found in adapter.ips
            if isinstance(found.ip, str)
        ]


def _on_linux() -> _ToldApart:
    routes = [line.split() for line in _ROUTES.read_text(encoding="ascii").splitlines()[1:]]
    leading_out = [(int(metric), name) for name, to, _, _, _, _, metric, mask, *_ in routes if to == mask == _ANYWHERE]
    return _ToldApart(_kind_on_linux, {name: metric for metric, name in sorted(leading_out, reverse=True)})


def _kind_on_linux(name: str) -> _Kind | None:
    interface = _INTERFACES / name
    try:
        flags = int((interface / "flags").read_text(encoding="ascii"), 16)
    except FileNotFoundError:
        return None
    if flags & _JOINS_TWO_MACHINES or (interface / "tun_flags").exists():
        return "tunnel"
    return "physical" if (interface / "device").exists() else "virtual"


def _on_macos() -> _ToldApart:
    said = subprocess.run(_ASKS_MACOS_FOR_ROUTES, capture_output=True, text=True, check=True).stdout
    leading_out = [line.split() for line in said.splitlines() if line.startswith("default ")]
    main_first = sorted(leading_out, key=lambda route: _ONLY_FOR_ITS_OWN_INTERFACE in route[2])
    return _ToldApart(_kind_on_macos, {route[3]: place for place, route in reversed([*enumerate(main_first)])})


def _kind_on_macos(name: str) -> _Kind:
    if name.startswith("en"):
        return "physical"
    return "virtual" if name.startswith(_VIRTUAL_ON_MACOS) else "tunnel"
