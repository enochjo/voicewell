import asyncio
import contextlib
import socket
import ssl
import stat
from collections.abc import Sequence
from datetime import timedelta
from ipaddress import IPv4Interface
from pathlib import Path

import pytest
from cryptography import x509
from starlette.applications import Starlette
from starlette.routing import WebSocketRoute
from starlette.websockets import WebSocket

from voicewell.own_machine.network import Link
from voicewell.own_machine.network.fake import FakeNetwork
from voicewell.own_machine.reached import OnTheWifi, listens_for
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.serving import listens, port_of, serving

_HOME, _MOVED = "192.168.1.5", "10.0.0.7"
_IN_ANY_YEAR = 0x200000
_SOON_SECONDS = 5
_OPENS_A_WEBSOCKET = (
    b"GET / HTTP/1.1\r\nHost: voicewell\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
    b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n\r\n"
)
_SAYS_GOODBYE = b"\x88\x82\x00\x00\x00\x00\x03\xe8"
_ONLY_ITS_OWNER_READS, _ONLY_ITS_OWNER_OPENS = 0o600, 0o700


def _reached(folder: Path, network: FakeNetwork, clock: Clock | None = None) -> OnTheWifi:
    return OnTheWifi(folder / "certificates", network, clock or SteppedClock(), port=8443)


@pytest.mark.parametrize("own_address", [None, "https://home.example.com"])
def test_it_listens_on_the_next_port_while_another_program_holds_one(own_address: str | None) -> None:
    ports = []
    with contextlib.ExitStack() as held:
        for _ in range(2):
            listening = listens_for(own_address)
            for each in listening:
                held.enter_context(each)
            ports.append(port_of(listening))

    assert ports[0] < ports[1]


def _shown_to(reached: OnTheWifi, address: str) -> bytes:
    trusting = ssl.create_default_context(cadata=ssl.DER_cert_to_PEM_cert(reached.certificates.authority))
    trusting.verify_flags = ssl.VerifyFlags(trusting.verify_flags | _IN_ANY_YEAR)

    def shakes_hands(port: int) -> bytes:
        with (
            socket.create_connection(("127.0.0.1", port)) as plain,
            trusting.wrap_socket(plain, server_hostname=address) as safe,
        ):
            return safe.getpeercert(binary_form=True) or b""

    async def served() -> bytes:
        listening = listens(0)
        async with serving(Starlette(), listening, tls=reached.certificates.serves):
            return await asyncio.to_thread(shakes_hands, port_of(listening))

    return asyncio.run(served())


def test_a_phone_that_trusts_the_authority_trusts_this_machine_at_its_wifi_address(tmp_path: Path) -> None:
    reached = _reached(tmp_path, FakeNetwork(_HOME))

    assert reached.addresses == ["https://192.168.1.5:8443"]
    assert _shown_to(reached, _HOME)
    with pytest.raises(ssl.SSLCertVerificationError):
        _shown_to(reached, _MOVED)


@pytest.mark.parametrize("sends", [(), (_OPENS_A_WEBSOCKET, _SAYS_GOODBYE)], ids=["the page is open", "it is leaving"])
def test_the_program_stops_soon_and_quietly_though_a_phone_is_still_connected(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, sends: Sequence[bytes]
) -> None:
    reached = _reached(tmp_path, FakeNetwork(_HOME))
    trusts_anyone = ssl.create_default_context()
    trusts_anyone.check_hostname, trusts_anyone.verify_mode = False, ssl.CERT_NONE

    async def lets_in(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.receive()

    def connected(line: socket.socket) -> ssl.SSLSocket:
        phone = trusts_anyone.wrap_socket(line)
        for sent in sends:
            phone.sendall(sent)
            assert phone.recv(1024)
        return phone

    async def stopped_after() -> float:
        listening = listens(0)
        app = Starlette(routes=[WebSocketRoute("/", lets_in)])
        with socket.create_connection(("127.0.0.1", port_of(listening))) as line:
            async with serving(app, listening, tls=reached.certificates.serves):
                phone = await asyncio.to_thread(connected, line)
                began = SystemClock().machine_seconds()
            took = SystemClock().machine_seconds() - began
            phone.close()
            return took

    assert asyncio.run(stopped_after()) < _SOON_SECONDS
    assert caplog.messages == []


def test_the_authority_can_vouch_for_no_website_and_no_other_authority(tmp_path: Path) -> None:
    authority = x509.load_der_x509_certificate(_reached(tmp_path, FakeNetwork(_HOME)).certificates.authority)
    limits = authority.extensions.get_extension_for_class(x509.NameConstraints)

    assert limits.critical
    assert limits.value.permitted_subtrees is not None
    assert [str(tree.value) for tree in limits.value.permitted_subtrees] == [
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "invalid",
    ]
    assert authority.extensions.get_extension_for_class(x509.BasicConstraints).value.path_length == 0


def test_another_run_keeps_the_authority_and_the_certificate_until_it_nears_its_end(tmp_path: Path) -> None:
    clock = SteppedClock()
    first = _reached(tmp_path, FakeNetwork(_HOME), clock)
    shown = _shown_to(first, _HOME)
    again = _reached(tmp_path, FakeNetwork(_HOME), clock)
    assert (again.certificates.authority, _shown_to(again, _HOME)) == (first.certificates.authority, shown)

    asyncio.run(clock.run_on(timedelta(days=370).total_seconds()), loop_factory=SettlingLoop)
    later = _reached(tmp_path, FakeNetwork(_HOME), clock)
    assert later.certificates.authority == first.certificates.authority
    assert _shown_to(later, _HOME) != shown


def test_a_program_that_runs_for_a_year_shows_phones_a_new_certificate_in_time(tmp_path: Path) -> None:
    clock = SteppedClock()
    reached = _reached(tmp_path, FakeNetwork(_HOME), clock)
    shown = _shown_to(reached, _HOME)

    asyncio.run(clock.run_on(timedelta(days=370).total_seconds()), loop_factory=SettlingLoop)
    assert not reached.has_moved()

    assert _shown_to(reached, _HOME) != shown


def test_when_the_wifi_gives_another_address_the_certificate_and_the_link_follow(tmp_path: Path) -> None:
    network = FakeNetwork(_HOME)
    reached = _reached(tmp_path, network)
    network.gives()
    assert not reached.has_moved()
    network.gives(_MOVED, _HOME)
    assert reached.has_moved()

    assert reached.addresses == ["https://10.0.0.7:8443", "https://192.168.1.5:8443"]
    assert not reached.has_moved()
    assert _shown_to(reached, _MOVED)
    assert _shown_to(reached, _HOME)


def test_phones_are_sent_where_they_can_reach_this_machine_and_never_into_a_vpn_or_a_virtual_machine(
    tmp_path: Path,
) -> None:
    network = FakeNetwork()
    network.now = [
        Link(IPv4Interface("127.0.0.1/8"), "virtual", None),
        Link(IPv4Interface("10.2.0.2/32"), "tunnel", 50),
        Link(IPv4Interface("10.5.0.2/16"), "tunnel", None),
        Link(IPv4Interface("172.16.77.1/24"), "virtual", None),
        Link(IPv4Interface("10.9.0.1/32"), "physical", None),
        Link(IPv4Interface("192.168.9.4/24"), "physical", None),
        Link(IPv4Interface("203.0.113.9/24"), "physical", 100),
        Link(IPv4Interface("192.168.1.5/24"), "virtual", 600),
    ]

    assert _reached(tmp_path, network).addresses == ["https://192.168.1.5:8443", "https://192.168.9.4:8443"]


def test_its_keys_can_be_read_by_nobody_else(tmp_path: Path) -> None:
    _reached(tmp_path, FakeNetwork(_HOME))

    folder = tmp_path / "certificates"
    assert stat.S_IMODE(folder.stat().st_mode) == _ONLY_ITS_OWNER_OPENS
    assert {file.name: stat.S_IMODE(file.stat().st_mode) for file in folder.iterdir()} == {
        "authority-key.pem": _ONLY_ITS_OWNER_READS,
        "authority.pem": _ONLY_ITS_OWNER_READS,
        "this-machine.pem": _ONLY_ITS_OWNER_READS,
    }


def test_a_machine_on_no_network_is_told_what_to_do(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="Wi-Fi"):
        _reached(tmp_path, FakeNetwork())
