"""The Front desk, from the outside: its web interface, with RunPod, a session's GPU and the clock faked."""

from decimal import Decimal

from starlette.testclient import TestClient

from voicewell.clock import SteppedClock
from voicewell.renting import Card, FakeRunPod, FakeSessionGpus, Renting, WayIn
from voicewell.startups.front_desk import front_desk


class TestStartingASession:
    def test_starting_a_session_sends_the_hosts_phone_into_that_session(self) -> None:
        runpod = FakeRunPod(cards=[Card("NVIDIA RTX A4000", Decimal("0.25"))])
        gpus = FakeSessionGpus(runpod, answers_with=WayIn("https://session.voicewell.test", "host-pass-1"))
        desk = TestClient(front_desk(Renting(runpod, gpus, SteppedClock(), price_limit=Decimal("1"))))

        response = desk.post("/sessions")

        assert response.json() == {"session_address": "https://session.voicewell.test", "host_pass": "host-pass-1"}
        assert len(runpod.running) == 1

    def test_a_sessions_gpu_that_never_answers_is_ended(self) -> None:
        runpod = FakeRunPod(cards=[Card("NVIDIA RTX A4000", Decimal("0.25"))])
        gpus = FakeSessionGpus(runpod, answers_with=None)
        desk = TestClient(front_desk(Renting(runpod, gpus, SteppedClock(), price_limit=Decimal("1"))))

        response = desk.post("/sessions")

        assert list(response.json()) == ["start_failed"]
        assert runpod.running == {}
