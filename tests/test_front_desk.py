"""The Front desk, from the outside: its web interface, with RunPod, a session's GPU and the clock faked."""

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest
from httpx2 import Response
from starlette.testclient import TestClient

from voicewell.clock.stepped import SteppedClock
from voicewell.phone_link import (
    DEPLOY_GATE,
    OWNER_PASS_HEADER,
    DeployGateAnswer,
    START_SESSION,
    NoSessionLiveOrStarting,
    SessionLiveOrStarting,
    WayIn,
)
from voicewell.renting import HOST_PASS_ASK, SESSION_CARDS, Card, HostPassAnswer, Renting
from voicewell.renting.runpod.fake import FakeRunPod
from voicewell.renting.session_gpus.fake import FakeSessionGpus
from voicewell.startups.front_desk import front_desk, main

A4000 = Card("NVIDIA RTX A4000", Decimal("0.25"), 16)
RTX_2000_ADA = Card("NVIDIA RTX 2000 Ada Generation", Decimal("0.30"), 16)
A4500 = Card("NVIDIA RTX A4500", Decimal("0.20"), 20)
H100 = Card("NVIDIA H100 80GB HBM3", Decimal("0.10"), 80)
OWNER_PASS = "owner-pass-1"


def a_front_desk(runpod: FakeRunPod, phone_page_files: Path, *, host_pass: str | None = None) -> TestClient:
    """The Front desk renting from `runpod` and showing the Phone page in `phone_page_files`. Its sessions' GPUs answer
    the Host pass ask with `host_pass`, or never when it is None."""
    gpus = FakeSessionGpus(runpod, "https://session.voicewell.test")
    if host_pass is not None:
        gpus.answer(HOST_PASS_ASK, HostPassAnswer(host_pass))
    renting = Renting(runpod, gpus, runpod.clock, SESSION_CARDS)
    return TestClient(front_desk(renting, phone_page_files, OWNER_PASS))


def start_a_session(desk: TestClient, owner_pass: str | None = OWNER_PASS) -> Response:
    """The Front desk's response to starting a session, carrying `owner_pass`, or none when it is None."""
    headers = {} if owner_pass is None else {OWNER_PASS_HEADER: owner_pass}
    return desk.request(START_SESSION.method, START_SESSION.path, headers=headers)


class TestStartingASession:
    def test_starting_a_session_rents_the_first_free_card_on_the_list_and_sends_the_hosts_phone_into_it(
        self, tmp_path: Path
    ) -> None:
        # Priced so that picking by price would choose another: the H100, which isn't on the list, or the A4500.
        runpod = FakeRunPod([H100, A4500, A4000, RTX_2000_ADA], SteppedClock())
        runpod.has_free(RTX_2000_ADA, 0)
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        response = start_a_session(desk)

        assert START_SESSION.read(response.text) == WayIn("https://session.voicewell.test", "host-pass-1")
        assert list(runpod.running.values()) == [A4000]

    @pytest.mark.parametrize("owner_pass", [None, "", "owner-pass-2", OWNER_PASS + "x"])
    def test_a_start_without_the_owner_pass_is_refused_and_rents_no_gpu(
        self, tmp_path: Path, owner_pass: str | None
    ) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        response = start_a_session(desk, owner_pass)

        assert response.status_code == 401
        assert runpod.running == {}
        assert runpod.ended == {}


def ask_the_deploy_gate(desk: TestClient) -> DeployGateAnswer:
    """The Front desk's answer to the deploy gate, read as its definition reads it."""
    return DEPLOY_GATE.read(desk.request(DEPLOY_GATE.method, DEPLOY_GATE.path).text)


class TestWaitingToDeploy:
    def test_the_front_desk_says_a_session_is_live_until_its_gpu_is_ended(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        before = ask_the_deploy_gate(desk)
        start_a_session(desk)
        during = ask_the_deploy_gate(desk)
        asyncio.run(runpod.end("gpu-1"))
        after = ask_the_deploy_gate(desk)

        assert before == NoSessionLiveOrStarting()
        assert during == SessionLiveOrStarting()
        assert after == NoSessionLiveOrStarting()


class TestThePhonePage:
    def test_opening_the_front_desks_address_shows_the_phone_page(self, tmp_path: Path) -> None:
        (tmp_path / "index.html").write_text("<title>Voicewell</title>")
        desk = a_front_desk(FakeRunPod([], SteppedClock()), tmp_path)

        response = desk.get("/")

        assert response.text == "<title>Voicewell</title>"


class TestStartingUp:
    def test_a_front_desk_missing_settings_stops_naming_every_one_and_no_value(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("RUNPOD_API_KEY", raising=False)
        monkeypatch.setenv("OWNER_PASS", " ")

        with pytest.raises(SystemExit) as stopped:
            main()

        said = str(stopped.value.code)
        assert "RUNPOD_API_KEY is missing" in said
        assert "OWNER_PASS is missing" in said
