import asyncio
import os
import sys
from collections.abc import Coroutine
from datetime import timedelta

import pytest

from voicewell.gpus import SESSIONS
from voicewell.gpus.command import gpus_command
from voicewell.gpus.runpod import CardAndDisk
from voicewell.gpus.runpod.fake import A_CARD, FakeRunPod
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock


def test_scripts_gpus_ends_any_gpu_but_a_live_sessions() -> None:
    clock = SteppedClock()
    runpod = FakeRunPod(clock)

    def awaited[T](work: Coroutine[object, object, T]) -> T:
        return asyncio.run(clock.run_until(work), loop_factory=SettlingLoop)

    def run(*words: str) -> str:
        return awaited(gpus_command(words, runpod, clock))

    for name, stops_at in ((f"{SESSIONS}1", 120), (f"{SESSIONS}2", 60), ("voicewell-benchmark-1", 120)):
        awaited(
            runpod.rent(
                name,
                CardAndDisk(A_CARD.with_disk(50), 50),
                start_script="",
                settings={},
                stop_at=clock.now() + timedelta(minutes=stops_at),
            )
        )
    awaited(clock.sleep(90 * 60))

    live, stopped, benchmark = run("list").splitlines()
    assert f"{SESSIONS}1: running" in live
    assert "$0.26" in live
    assert "1 h 30 min" in live
    assert "stopped" in stopped
    assert "running" in benchmark
    with pytest.raises(SystemExit):
        run("end", f"{SESSIONS}1")
    run("end", f"{SESSIONS}2")
    run("end", "voicewell-benchmark-1")
    run("end", "no-such-gpu")
    assert [gpu.name for gpu in runpod.still_rented] == [f"{SESSIONS}1"]


async def _asked_of_the_proxy_by_scripts_gpus() -> str:
    asked = asyncio.Queue[str]()

    async def refuses(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        asked.put_nowait((await reader.readline()).decode())
        writer.close()

    async with await asyncio.start_server(refuses, "127.0.0.1", 0) as proxy:
        settings = {**os.environ, "HTTPS_PROXY": f"http://127.0.0.1:{proxy.sockets[0].getsockname()[1]}"}
        program = "from voicewell.gpus.command import main; main()"
        running = await asyncio.create_subprocess_exec(sys.executable, "-c", program, "list", env=settings)
        assert await running.wait() == 1
    return asked.get_nowait()


def test_scripts_gpus_asks_runpod_through_the_clouds_proxy_which_adds_the_key() -> None:
    assert asyncio.run(_asked_of_the_proxy_by_scripts_gpus()).startswith("CONNECT api.runpod.io:443 ")
