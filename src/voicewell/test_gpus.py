import asyncio
from datetime import timedelta

import pytest

from voicewell.gpus import SESSIONS
from voicewell.gpus.command import gpus_command
from voicewell.gpus.runpod.fake import A_CARD, FakeRunPod
from voicewell.shared.clock.stepped import SteppedClock


def test_scripts_gpus_ends_any_gpu_but_a_live_sessions() -> None:
    clock = SteppedClock()
    runpod = FakeRunPod(clock)

    def run(*words: str) -> str:
        return asyncio.run(gpus_command(words, runpod, clock))

    for name, stops_at in ((f"{SESSIONS}1", 120), (f"{SESSIONS}2", 60), ("voicewell-benchmark-1", 120)):
        asyncio.run(
            runpod.rent(name, A_CARD, start_script="", settings={}, stop_at=clock.now() + timedelta(minutes=stops_at))
        )
    asyncio.run(clock.sleep(90 * 60))

    live, stopped, benchmark = run("list").splitlines()
    assert f"{SESSIONS}1: running" in live
    assert "$0.25" in live
    assert "1 h 30 min" in live
    assert "stopped" in stopped
    assert "running" in benchmark
    with pytest.raises(SystemExit):
        run("end", f"{SESSIONS}1")
    run("end", f"{SESSIONS}2")
    run("end", "voicewell-benchmark-1")
    run("end", "no-such-gpu")
    assert [gpu.name for gpu in runpod.still_rented] == [f"{SESSIONS}1"]
