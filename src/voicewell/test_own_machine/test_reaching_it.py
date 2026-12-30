import asyncio
import socket
import ssl
import stat
from datetime import timedelta
from pathlib import Path

import pytest
from cryptography import x509
from starlette.applications import Starlette

from voicewell.own_machine.network.fake import FakeNetwork
from voicewell.own_machine.reached import OnTheWifi
from voicewell.shared.clock import Clock
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.serving import listens, port_of, serving

_HOME, _MOVED = "192.168.1.5", "10.0.0.7"
_IN_ANY_YEAR = 0x200000
_ONLY_ITS_OWNER_READS, _ONLY_ITS_OWNER_OPENS = 0o600, 0o700


def _reached(folder: Path, network: FakeNetwork, clock: Clock | None = None) -> OnTheWifi:
    return OnTheWifi(folder / "certificates", network, clock or SteppedClock(), port=8443)


def _shown_to(reached: OnTheWifi, address: str) -> bytes:
    trusting = ssl.create_default_context(cadata=ssl.DER_cert_to_PEM_cert(reached.authority))
    trusting.verify_flags = ssl.VerifyFlags(trusting.verify_flags | _IN_ANY_YEAR)

    def shakes_hands(port: int) -> bytes:
        with (
            socket.create_connection(("127.0.0.1", port)) as plain,
            trusting.wrap_socket(plain, server_hostname=address) as safe,
        ):
            return safe.getpeercert(binary_form=True) or b""

    async def served() -> bytes:
        listening = listens(0)
        async with serving(Starlette(), listening, tls=reached.tls):
            return await asyncio.to_thread(shakes_hands, port_of(listening))

    return asyncio.run(served())


def test_a_phone_that_trusts_the_authority_trusts_this_machine_at_its_wifi_address(tmp_path: Path) -> None:
    reached = _reached(tmp_path, FakeNetwork(_HOME))

    assert reached.address == "https://192.168.1.5:8443"
    assert _shown_to(reached, _HOME)
    with pytest.raises(ssl.SSLCertVerificationError):
        _shown_to(reached, _MOVED)


def test_the_authority_can_vouch_for_no_website_and_no_other_authority(tmp_path: Path) -> None:
    authority = x509.load_der_x509_certificate(_reached(tmp_path, FakeNetwork(_HOME)).authority)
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
    assert (again.authority, _shown_to(again, _HOME)) == (first.authority, shown)

    asyncio.run(clock.run_on(timedelta(days=370).total_seconds()), loop_factory=SettlingLoop)
    later = _reached(tmp_path, FakeNetwork(_HOME), clock)
    assert later.authority == first.authority
    assert _shown_to(later, _HOME) != shown


def test_when_the_wifi_gives_another_address_the_certificate_and_the_link_follow(tmp_path: Path) -> None:
    network = FakeNetwork(_HOME)
    reached = _reached(tmp_path, network)
    network.now = ()
    assert not reached.has_moved()
    network.now = (_MOVED, _HOME)
    assert reached.has_moved()

    assert reached.address == "https://10.0.0.7:8443"
    assert not reached.has_moved()
    assert _shown_to(reached, _MOVED)
    assert _shown_to(reached, _HOME)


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
    with pytest.raises(SystemExit, match="Connect it to your Wi-Fi"):
        _reached(tmp_path, FakeNetwork())
