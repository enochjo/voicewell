"""The Front desk, from the outside: its web interface, with RunPod, a session's GPU and the clock faked."""

import asyncio
from decimal import Decimal
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from voicewell.clock import SteppedClock
from voicewell.phone_link import START_SESSION, StartFailed, WayIn
from voicewell.renting import (
    HOST_PASS_ASK,
    BenchJob,
    Card,
    FakeGpuStartup,
    FakeRunPod,
    FakeSessionGpus,
    HostPassAnswer,
    Renting,
)
from voicewell.startups.front_desk import front_desk, main

A4000 = Card("NVIDIA RTX A4000", Decimal("0.25"))


def a_front_desk(
    runpod: FakeRunPod, phone_page_files: Path, *, host_pass: str | None = None, sessions_can_start: bool = True
) -> TestClient:
    """The Front desk renting from `runpod` and showing the Phone page in `phone_page_files`. Its sessions' GPUs answer
    the Host pass ask with `host_pass`, or never when it is None; while not `sessions_can_start`, no session's GPU can
    be started, as in production until GPU startup is built."""
    startup = FakeGpuStartup()
    gpus = FakeSessionGpus(runpod, startup, "https://session.voicewell.test")
    if host_pass is not None:
        gpus.answer(HOST_PASS_ASK, HostPassAnswer(host_pass))
    renting = (
        Renting(runpod, startup, gpus, runpod.clock, price_limit=Decimal("1"))
        if sessions_can_start
        else Renting(runpod, None, None, runpod.clock, price_limit=Decimal("1"))
    )
    return TestClient(front_desk(renting, phone_page_files))


class TestStartingASession:
    def test_starting_a_session_sends_the_hosts_phone_into_that_session(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        response = desk.post("/sessions")

        assert START_SESSION.read(response.json()) == WayIn("https://session.voicewell.test", "host-pass-1")
        assert len(runpod.running) == 1

    def test_while_sessions_cant_start_starting_one_is_refused_at_once_and_rents_no_gpu(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1", sessions_can_start=False)
        asked_at = runpod.clock.now()

        response = desk.post("/sessions")

        assert START_SESSION.read(response.json()) == StartFailed("Sessions can't start yet. Please try again later.")
        assert runpod.clock.now() == asked_at
        assert runpod.running == {}
        assert runpod.ended == {}


class TestWaitingToDeploy:
    def test_the_front_desk_says_a_session_is_live_until_its_gpu_is_ended(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path, host_pass="host-pass-1")

        before = desk.get("/sessions").json()
        desk.post("/sessions")
        during = desk.get("/sessions").json()
        asyncio.run(runpod.end("gpu-1"))
        after = desk.get("/sessions").json()

        assert before == {"live_or_starting": False}
        assert during == {"live_or_starting": True}
        assert after == {"live_or_starting": False}

    def test_a_bench_jobs_gpu_is_never_taken_for_a_sessions_nor_ended_with_one(self, tmp_path: Path) -> None:
        runpod = FakeRunPod([A4000], SteppedClock())
        desk = a_front_desk(runpod, tmp_path)
        bench_jobs_gpu = asyncio.run(runpod.rent(A4000, BenchJob("remake1")))

        before = desk.get("/sessions").json()
        # The session's GPU never answers, so it is ended.
        desk.post("/sessions")

        assert before == {"live_or_starting": False}
        assert list(runpod.running) == [bench_jobs_gpu]
        assert list(runpod.ended) == ["gpu-2"]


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
        monkeypatch.setenv("PRICE_LIMIT", "a dollar or so")

        with pytest.raises(SystemExit) as stopped:
            main()

        said = str(stopped.value.code)
        assert "RUNPOD_API_KEY is missing" in said
        assert "PRICE_LIMIT isn't a number" in said
        assert "a dollar or so" not in said

    def test_a_front_desk_reads_no_setting_for_reaching_sessions_while_none_can_start(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for name in ("RUNPOD_API_KEY", "SHARED_SECRET_KEY", "SESSION_ADDRESS", "PRICE_LIMIT"):
            monkeypatch.delenv(name, raising=False)

        with pytest.raises(SystemExit) as stopped:
            main()

        said = str(stopped.value.code)
        assert "SHARED_SECRET_KEY" not in said
        assert "SESSION_ADDRESS" not in said
