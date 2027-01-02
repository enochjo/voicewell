import json
import os
import re
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Literal

import httpx2
import pytest

from voicewell.gpus import GpuJob, GpuNeeds, Gpus, RentedGpu, packed_code
from voicewell.gpus.runpod import CardAndDisk, GpuId
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.gpus.runpod.fake import Trouble
from voicewell.test_front_desk.evening import A5000, FIRST, NEVER, SECOND, Voicewell, a_key, at, on_an_evening

RUNNING = "Reached running at 2026-01-01T00:00:05Z."
INSTALLED = "Reached installed at 2026-01-01T00:01:06Z."
LOADED = "Reached loaded at 2026-01-01T00:01:40Z."


async def rented_by_hand(v: Voicewell, name: str) -> GpuId:
    gpu = await v.runpod.rent(name, CardAndDisk(A5000.with_disk(50), 50), start_script="", settings={}, stop_at=at(120))
    assert gpu is not None
    return gpu


def seconds_in(line: str) -> list[int]:
    return [int(seconds) for seconds in re.findall(r"(\d+) s\b", line)]


@on_an_evening
async def test_every_gpu_on_the_account_is_listed_with_where_it_is_and_each_step_it_reached(v: Voicewell) -> None:
    loads = await rented_by_hand(v, "loads")
    v.runpod.printed[loads] += [RUNNING, INSTALLED, LOADED]
    never_installs = await rented_by_hand(v, "never-installs")
    v.runpod.printed[never_installs].append(RUNNING)
    await v.until(2)
    never_runs = await rented_by_hand(v, "never-runs")
    await v.until(5, seconds=5)
    await v.runpod.end(never_installs)
    await v.runpod.end(never_runs)
    await v.until(7)

    listed = v.owner_runs("starts").splitlines()
    assert "never-runs" in listed[0]
    starts = {name: line for line in listed for name in ("loads", "never-installs", "never-runs") if name in line}
    for said in ("1 Jan 2026 00:00", "machine-1", "EU-RO-1", "RTX A5000", "models loaded", "still there"):
        assert said in starts["loads"]
    assert seconds_in(starts["loads"]) == [5, 66, 100]
    for said in ("1 Jan 2026 00:00", "machine-2", "running"):
        assert said in starts["never-installs"]
    assert "still there" not in starts["never-installs"]
    assert seconds_in(starts["never-installs"]) == [5, 300]
    for said in ("1 Jan 2026 00:02", "machine-3", "no step"):
        assert said in starts["never-runs"]
    assert seconds_in(starts["never-runs"]) == [180]


@on_an_evening
async def test_a_session_that_was_cancelled_is_told_from_one_that_failed_or_went_live(v: Voicewell) -> None:
    host = await v.host()
    v.ready_in = NEVER
    await host.starts(FIRST)
    await v.until(0, seconds=40)
    await host.ends(FIRST)
    await v.until(1)
    await host.starts(SECOND)
    await v.until(15)
    v.ready_in = 90
    await host.starts(a_key("third"))
    await v.until(20)

    went_live, failed, cancelled = v.owner_runs("starts").splitlines()
    assert "live after 90 s" in went_live
    assert "still there" in went_live
    assert "cancelled" in cancelled
    assert seconds_in(cancelled) == [30]
    for said in ("cancelled", "live", "still there"):
        assert said not in failed
    assert seconds_in(failed) == [600]


@on_an_evening
async def test_a_gpu_whose_log_is_out_of_reach_is_known_to_be_there_all_the_same(v: Voicewell) -> None:
    v.runpod.meets(lambda ask: Trouble.NOT_REACHED if ask == "log" else None)
    gpu = await rented_by_hand(v, "a-test-by-hand")
    await v.until(10, seconds=5)
    assert "still there" in v.owner_runs("starts")
    await v.runpod.end(gpu)
    await v.until(12)
    assert seconds_in(v.owner_runs("starts")) == [600]


@pytest.mark.parametrize("missed_by", ["RunPod out of reach", "its logs out of reach", "a restart"])
@on_an_evening
async def test_a_start_that_couldnt_be_watched_for_a_while_is_known_all_the_same(
    v: Voicewell, missed_by: Literal["RunPod out of reach", "its logs out of reach", "a restart"]
) -> None:
    gpu = await rented_by_hand(v, "a-test-by-hand")
    v.runpod.printed[gpu].append(RUNNING)
    await v.until(0, seconds=20)
    match missed_by:
        case "a restart":
            await v.closes()
        case "its logs out of reach":
            v.runpod.meets(lambda ask: Trouble.NOT_REACHED if ask == "log" else None)
        case "RunPod out of reach":
            v.runpod.meets(lambda _ask: Trouble.NOT_REACHED)
    await v.until(2)
    v.runpod.printed[gpu] += [INSTALLED, LOADED]
    await v.until(3)
    assert seconds_in(v.owner_runs("starts")) == ([5] if missed_by == "its logs out of reach" else [5, 15])
    v.runpod.meets(lambda _ask: None)
    if missed_by == "a restart":
        await v.opens()
    await v.until(4)
    assert "still there" in v.owner_runs("starts")
    assert seconds_in(v.owner_runs("starts")) == [5, 66, 100]


REFUSED: Mapping[str, object] = {"errors": [{"message": "Something went wrong."}], "data": {"myself": None}}
IN_THE_LAB: Mapping[str, object] = {
    "id": "onczetcklvuftn",
    "name": "voicewell-lab-kernels-1798864825",
    "machineId": "nzlwrchyj74q",
    "createdAt": "2027-01-02T04:40:29.689Z",
    "machine": {"gpuTypeId": "NVIDIA RTX 4000 Ada Generation", "dataCenterId": "EU-RO-1"},
}
NOT_PLACED: Mapping[str, object] = {**IN_THE_LAB, "id": "not-placed", "machineId": None, "machine": None}
WITHOUT_A_GPU: Mapping[str, object] = {
    **IN_THE_LAB,
    "id": "no-gpu",
    "machine": {"gpuTypeId": None, "dataCenterId": "EU-RO-1"},
}
NOWHERE_NAMED: Mapping[str, object] = {
    **IN_THE_LAB,
    "machine": {"gpuTypeId": "NVIDIA RTX 4000 Ada Generation", "dataCenterId": None},
}


def answered(*pods: Mapping[str, object]) -> Mapping[str, object]:
    return {"data": {"myself": {"pods": pods}}}


@on_an_evening
async def test_runpods_own_words_for_where_a_gpu_is_are_read_once_it_says_them(v: Voicewell) -> None:
    placed: Mapping[str, object] = REFUSED

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url == "https://api.runpod.io/graphql":
            return httpx2.Response(200, json=placed)
        if request.url.path == "/v2/pods/onczetcklvuftn/logs":
            logged = {"source": "container", "line": "Reached running at 2027-01-02T05:00:30Z."}
            return httpx2.Response(200, text=f"data: {json.dumps(logged)}\n\n")
        return httpx2.Response(404)

    await v.closes()
    v.outside = replace(v.outside, runpod=RunPodAdapter("runpod-key", lambda: httpx2.MockTransport(answer)))
    await v.opens()
    await v.until(1)
    assert not v.owner_runs("starts")
    placed = answered(NOT_PLACED, WITHOUT_A_GPU, NOWHERE_NAMED)
    await v.until(2)
    (start,) = v.owner_runs("starts").splitlines()
    for said in ("2 Jan 2027 04:40", "voicewell-lab-kernels-1798864825", "nzlwrchyj74q", "RTX 4000 Ada"):
        assert said in start
    assert seconds_in(start) == [1200]
    assert "EU-RO-1" not in start
    placed = answered(IN_THE_LAB)
    await v.until(3)
    assert "EU-RO-1" in v.owner_runs("starts")


SAYS_IT_LOADED = f"""{sys.executable} -c '
from datetime import UTC, datetime
from voicewell.shared.gpu_steps import say_loaded
say_loaded(datetime(2026, 1, 1, 0, 1, 40, tzinfo=UTC))'"""


@on_an_evening
async def test_a_job_that_keeps_its_own_log_still_has_each_step_known(v: Voicewell, tmp_path: Path) -> None:
    job = GpuJob(
        "a-job",
        GpuNeeds(memory_gb=16, disk_gb=50),
        code_address="https://voicewell.test/code",
        code_headers={},
        start_script=f"exec > log 2>&1\nfetch_and_install\n{SAYS_IT_LOADED}\n",
        settings={},
    )
    rented = await Gpus(v.runpod, v.clock).rent(job, lambda _card: None)
    assert isinstance(rented, RentedGpu)
    v.runpod.printed[rented.gpu] += printed_by(v.runpod.gpus[0].start_script, tmp_path)
    await v.until(2)
    assert seconds_in(v.owner_runs("starts")) == [5, 66, 100]


def printed_by(start_script: str, machine: Path) -> list[str]:
    (machine / "code.tar.gz").write_bytes(packed_code())
    for program, does in {
        "curl": '[[ $* != *"$CODE_ADDRESS" ]] || { touch "$HOME/fetched"; cat "$HOME/code.tar.gz"; }',
        "uv": "",
        "python3": "",
        "date": """[[ $* == "-u +%FT%TZ" ]] || exit 1
            if [[ -e $HOME/fetched ]]; then echo 2026-01-01T00:01:06Z; else echo 2026-01-01T00:00:05Z; fi""",
    }.items():
        (machine / program).write_text(f"#!/bin/bash\n{does}\n")
        (machine / program).chmod(0o755)
    environment = {"PATH": f"{machine}:{os.environ['PATH']}", "HOME": str(machine), "CODE_ADDRESS": "the code"}
    return subprocess.run(
        ["bash", "-c", start_script], env=environment, stdout=subprocess.PIPE, text=True, timeout=20, check=True
    ).stdout.splitlines()


def test_someones_own_machine_says_no_step() -> None:
    environment = {"PYTHONPATH": str(Path(__file__).parents[2])}
    script = f"exec 3>&1\n{SAYS_IT_LOADED}"
    said = subprocess.run(["bash", "-c", script], env=environment, capture_output=True, text=True, check=True)
    assert not said.stdout + said.stderr
