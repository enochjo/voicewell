import json
import os
import re
import subprocess
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Literal

import httpx2
import pytest

from voicewell.gpus import GpuJob, GpuNeeds, Gpus, RentedGpu, packed_code
from voicewell.gpus.runpod import CardAndDisk, GpuId, RunPodFailed
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.gpus.runpod.fake import Trouble
from voicewell.test_front_desk.evening import A5000, FIRST, Voicewell, at, on_an_evening

INSTALLED = "Installed in 41 s, at 2026-01-01T00:01:06Z."


async def rented_by_hand(v: Voicewell, name: str) -> GpuId:
    gpu = await v.runpod.rent(name, CardAndDisk(A5000.with_disk(50), 50), start_script="", settings={}, stop_at=at(120))
    assert gpu is not None
    return gpu


def seconds_in(line: str) -> list[int]:
    return [int(seconds) for seconds in re.findall(r"(\d+) s\b", line)]


@on_an_evening
async def test_every_gpu_on_the_account_is_listed_with_where_it_is_and_how_long_it_took_to_start(v: Voicewell) -> None:
    installs = await rented_by_hand(v, "a-test-by-hand")
    await v.until(1, seconds=6)
    v.runpod.printed[installs].append(INSTALLED)
    await v.until(2)
    never_installs = await rented_by_hand(v, "another-test")
    await v.until(5, seconds=5)
    await v.runpod.end(never_installs)
    await v.until(7)

    newest, oldest = v.owner_runs("starts").splitlines()
    for said in ("1 Jan 2026 00:02", "another-test", "machine-2", "EU-RO-1", "RTX A5000", "not installed"):
        assert said in newest
    assert seconds_in(newest) == [180]
    for said in ("1 Jan 2026 00:00", "a-test-by-hand", "machine-1", "EU-RO-1", "RTX A5000"):
        assert said in oldest
    assert seconds_in(oldest) == [25, 66]


@on_an_evening
async def test_a_sessions_start_is_listed_until_phones_could_reach_it(v: Voicewell) -> None:
    host = await v.host()
    await host.starts(FIRST)
    await v.until(1)
    assert "live" not in v.owner_runs("starts")
    v.runpod.printed[v.runpod.gpus[0].id].append(INSTALLED)
    await v.until(5)
    (start,) = v.owner_runs("starts").splitlines()
    assert "live after 90 s" in start


@pytest.mark.parametrize("missed_by", ["RunPod out of reach", "its logs out of reach", "a restart"])
@on_an_evening
async def test_a_start_that_couldnt_be_watched_for_a_while_is_known_all_the_same(
    v: Voicewell, missed_by: Literal["RunPod out of reach", "its logs out of reach", "a restart"]
) -> None:
    gpu = await rented_by_hand(v, "a-test-by-hand")
    await v.until(0, seconds=20)
    match missed_by:
        case "a restart":
            await v.closes()
        case "its logs out of reach":
            v.runpod.meets(lambda ask: Trouble.NOT_REACHED if ask == "log" else None)
        case "RunPod out of reach":
            v.runpod.meets(lambda _ask: Trouble.NOT_REACHED)
    await v.until(1, seconds=6)
    v.runpod.printed[gpu].append(INSTALLED)
    await v.until(3)
    assert seconds_in(v.owner_runs("starts")) == [15]
    v.runpod.meets(lambda _ask: None)
    if missed_by == "a restart":
        await v.opens()
    await v.until(4)
    assert seconds_in(v.owner_runs("starts")) == [25, 66]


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
    "id": "nowhere-named",
    "name": "voicewell-benchmark-1",
    "createdAt": "2027-01-02T04:30:00.000Z",
    "machine": {"gpuTypeId": "NVIDIA RTX A4000", "dataCenterId": None},
}


@on_an_evening
async def test_runpods_own_words_for_where_a_gpu_is_are_read_once_it_no_longer_refuses(v: Voicewell) -> None:
    placed: Mapping[str, object] = REFUSED

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url == "https://api.runpod.io/graphql":
            return httpx2.Response(200, json=placed)
        if request.url.path == "/v2/pods/onczetcklvuftn/logs":
            logged = {"source": "container", "line": "Installed in 41 s, at 2027-01-02T05:01:11Z."}
            return httpx2.Response(200, text=f"data: {json.dumps(logged)}\n\n")
        return httpx2.Response(404)

    await v.closes()
    runpod = RunPodAdapter("runpod-key", lambda: httpx2.MockTransport(answer))
    v.outside = replace(v.outside, runpod=runpod)
    await v.opens()
    await v.until(1)
    with pytest.raises(RunPodFailed, match=r"Something went wrong\."):
        await runpod.placed()
    placed = {"data": {"myself": {"pods": [NOT_PLACED, WITHOUT_A_GPU, NOWHERE_NAMED, IN_THE_LAB]}}}
    await v.until(2)
    start, nowhere_named = v.owner_runs("starts").splitlines()
    for said in ("2 Jan 2027 04:40", "voicewell-lab-kernels-1798864825", "nzlwrchyj74q", "EU-RO-1", "RTX 4000 Ada"):
        assert said in start
    assert seconds_in(start) == [1200, 1241]
    assert "voicewell-benchmark-1" in nowhere_named


@on_an_evening
async def test_a_job_that_keeps_its_own_log_still_has_its_install_known(v: Voicewell, tmp_path: Path) -> None:
    job = GpuJob(
        "a-job",
        GpuNeeds(memory_gb=16, disk_gb=50),
        code_address="https://voicewell.test/code",
        code_headers={},
        start_script="exec > log 2>&1\nSECONDS=41\nfetch_and_install\n",
        settings={},
    )
    rented = await Gpus(v.runpod, v.clock).rent(job, lambda _card: None)
    assert isinstance(rented, RentedGpu)
    v.runpod.printed[rented.gpu] += printed_by(v.runpod.gpus[0].start_script, tmp_path)
    await v.until(2)
    assert seconds_in(v.owner_runs("starts")) == [25, 66]


def printed_by(start_script: str, machine: Path) -> list[str]:
    (machine / "code.tar.gz").write_bytes(packed_code())
    for program, does in {
        "curl": '[[ $* != *"$CODE_ADDRESS" ]] || cat "$HOME/code.tar.gz"',
        "uv": "",
        "python3": "",
        "date": '[[ $* == "-u +%FT%TZ" ]] && echo 2026-01-01T00:01:06Z',
    }.items():
        (machine / program).write_text(f"#!/bin/bash\n{does}\n")
        (machine / program).chmod(0o755)
    environment = {"PATH": f"{machine}:{os.environ['PATH']}", "HOME": str(machine), "CODE_ADDRESS": "the code"}
    return subprocess.run(
        ["bash", "-c", start_script], env=environment, stdout=subprocess.PIPE, text=True, timeout=20, check=True
    ).stdout.splitlines()
