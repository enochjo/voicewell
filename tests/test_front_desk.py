"""The Front desk, from the outside: its web interface, with RunPod, a session's GPU and the clock faked."""

import asyncio
from decimal import Decimal
from pathlib import Path

from starlette.testclient import TestClient

from voicewell.clock import SteppedClock
from voicewell.phone_link import START_SESSION, StartFailed, WayIn
from voicewell.renting import HOST_PASS_ASK, Card, FakeRunPod, FakeSessionGpus, HostPassAnswer, Renting
from voicewell.startups.front_desk import front_desk


class TestStartingASession:
    def test_starting_a_session_sends_the_hosts_phone_into_that_session(self, tmp_path: Path) -> None:
        clock = SteppedClock()
        runpod = FakeRunPod([Card("NVIDIA RTX A4000", Decimal("0.25"))], clock)
        gpus = FakeSessionGpus(runpod, "https://session.voicewell.test")
        gpus.answer(HOST_PASS_ASK, HostPassAnswer("host-pass-1"))
        desk = TestClient(front_desk(Renting(runpod, gpus, clock, price_limit=Decimal("1")), tmp_path))

        response = desk.post("/sessions")

        assert START_SESSION.read(response.json()) == WayIn("https://session.voicewell.test", "host-pass-1")
        assert len(runpod.running) == 1

    def test_a_sessions_gpu_that_never_answers_is_ended(self, tmp_path: Path) -> None:
        clock = SteppedClock()
        runpod = FakeRunPod([Card("NVIDIA RTX A4000", Decimal("0.25"))], clock)
        gpus = FakeSessionGpus(runpod, "https://session.voicewell.test")
        desk = TestClient(front_desk(Renting(runpod, gpus, clock, price_limit=Decimal("1")), tmp_path))

        response = desk.post("/sessions")

        assert START_SESSION.read(response.json()) == StartFailed(
            "The session's GPU didn't get ready in time. Please try again."
        )
        assert runpod.running == {}


class TestWaitingToDeploy:
    def test_the_front_desk_says_a_session_is_live_until_its_gpu_is_ended(self, tmp_path: Path) -> None:
        clock = SteppedClock()
        runpod = FakeRunPod([Card("NVIDIA RTX A4000", Decimal("0.25"))], clock)
        gpus = FakeSessionGpus(runpod, "https://session.voicewell.test")
        gpus.answer(HOST_PASS_ASK, HostPassAnswer("host-pass-1"))
        desk = TestClient(front_desk(Renting(runpod, gpus, clock, price_limit=Decimal("1")), tmp_path))

        before = desk.get("/sessions").json()
        desk.post("/sessions")
        during = desk.get("/sessions").json()
        asyncio.run(runpod.end("gpu-1"))
        after = desk.get("/sessions").json()

        assert before == {"live_or_starting": False}
        assert during == {"live_or_starting": True}
        assert after == {"live_or_starting": False}


class TestThePhonePage:
    def test_opening_the_front_desks_address_shows_the_phone_page(self, tmp_path: Path) -> None:
        (tmp_path / "index.html").write_text("<title>Voicewell</title>")
        clock = SteppedClock()
        runpod = FakeRunPod([], clock)
        gpus = FakeSessionGpus(runpod, "https://session.voicewell.test")
        desk = TestClient(front_desk(Renting(runpod, gpus, clock, price_limit=Decimal("1")), tmp_path))

        response = desk.get("/")

        assert response.text == "<title>Voicewell</title>"
