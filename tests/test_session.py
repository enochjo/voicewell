"""A session, from the outside: the Front desk ask and a Phone connection, as the Front desk and a Phone make them."""

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from voicewell.phone_link import Arrival, Close, SessionReady, as_sent
from voicewell.renting import HOST_PASS_ASK
from voicewell.startups.session_gpu import session_gpu

SHARED_SECRET = "shared-secret-1"


def ask_host_pass(session: TestClient) -> str:
    response = session.request(HOST_PASS_ASK.method, HOST_PASS_ASK.path, headers=HOST_PASS_ASK.headers(SHARED_SECRET))
    return HOST_PASS_ASK.read(response.raise_for_status().json()).host_pass


class TestJoining:
    def test_a_phone_that_joins_is_told_the_session_is_ready(self) -> None:
        session = TestClient(session_gpu(SHARED_SECRET))
        host_pass = ask_host_pass(session)

        with session.websocket_connect(Arrival(host_pass).path) as phone:
            assert phone.receive_json() == as_sent(SessionReady())

    def test_a_host_pass_lets_in_only_the_first_phone_that_arrives_with_it(self) -> None:
        session = TestClient(session_gpu(SHARED_SECRET))
        host_pass = ask_host_pass(session)
        with session.websocket_connect(Arrival(host_pass).path) as hosts_phone:
            hosts_phone.receive_json()

        with (
            session.websocket_connect(Arrival(host_pass).path) as second_phone,
            pytest.raises(WebSocketDisconnect) as closed,
        ):
            second_phone.receive_json()

        assert Close(closed.value.code) is Close.NOT_LET_IN


class TestFrontDeskAsks:
    def test_an_ask_without_the_sessions_shared_secret_gets_no_host_pass(self) -> None:
        session = TestClient(session_gpu(SHARED_SECRET))

        response = session.request(HOST_PASS_ASK.method, HOST_PASS_ASK.path, headers=HOST_PASS_ASK.headers("guessed"))

        assert not response.is_success
