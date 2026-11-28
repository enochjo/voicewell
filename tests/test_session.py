"""A session, from the outside: the Front desk asks, made as the Front desk makes them, and a Phone connection,
as a Phone makes it."""

import asyncio

import httpx2
import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from voicewell.phone_link import ArrivalWithHostPass, ArrivalWithInvite, Close, GuestsPhone, HostsPhone, as_sent
from voicewell.renting import HOST_PASS_ASK, HostPassAnswer
from voicewell.startups.session_gpu import session_gpu

SHARED_SECRET = "shared-secret-1"


def ask_host_pass(session: Starlette, shared_secret: str) -> HostPassAnswer | None:
    """The Host pass ask, carrying `shared_secret`, made of `session` once, as the Front desk makes it."""
    return asyncio.run(
        HOST_PASS_ASK.make("https://session.voicewell.test", shared_secret, httpx2.ASGITransport(app=session))
    )


def a_host_pass(session: Starlette) -> str:
    """A Host pass from `session`, asked for with its Shared secret, as the Front desk asks."""
    answer = ask_host_pass(session, SHARED_SECRET)
    assert answer is not None
    return answer.host_pass


class TestJoining:
    def test_the_hosts_phone_is_told_the_invite_and_a_guests_phone_that_arrives_with_it_is_let_in(self) -> None:
        session = session_gpu(SHARED_SECRET)
        phones = TestClient(session)
        with phones.websocket_connect(ArrivalWithHostPass(a_host_pass(session)).path) as hosts_phone:
            told = hosts_phone.receive_json()
            invite = told["invite"]
            assert told == as_sent(HostsPhone(invite))

            with phones.websocket_connect(ArrivalWithInvite(invite).path) as guests_phone:
                assert guests_phone.receive_json() == as_sent(GuestsPhone())

    def test_a_host_pass_lets_in_only_the_first_phone_that_arrives_with_it(self) -> None:
        session = session_gpu(SHARED_SECRET)
        host_pass = a_host_pass(session)
        phones = TestClient(session)
        with phones.websocket_connect(ArrivalWithHostPass(host_pass).path) as hosts_phone:
            hosts_phone.receive_json()

        with (
            phones.websocket_connect(ArrivalWithHostPass(host_pass).path) as second_phone,
            pytest.raises(WebSocketDisconnect) as closed,
        ):
            second_phone.receive_json()

        assert Close(closed.value.code) is Close.NOT_LET_IN

    def test_a_phone_that_arrives_with_another_invite_is_refused(self) -> None:
        session = session_gpu(SHARED_SECRET)

        with (
            TestClient(session).websocket_connect(ArrivalWithInvite("another-invite").path) as phone,
            pytest.raises(WebSocketDisconnect) as closed,
        ):
            phone.receive_json()

        assert Close(closed.value.code) is Close.NOT_LET_IN


class TestFrontDeskAsks:
    def test_an_ask_with_another_shared_secret_gets_no_host_pass(self) -> None:
        session = session_gpu(SHARED_SECRET)

        assert ask_host_pass(session, "another-shared-secret") is None
