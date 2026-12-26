import asyncio
import os
import subprocess
import tarfile
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from voicewell.benchmark.command import bench
from voicewell.benchmark.machine import Stopped
from voicewell.gpus import SESSIONS
from voicewell.gpus.runpod.fake import A_CARD, Trouble
from voicewell.test_benchmark.owner import Owner, Tiny, clips_of, heard, silent

_GPUS_FOR_A_HUNDRED_CLIPS = 3


def silents(count: int) -> list[Tiny]:
    return [silent(f"clip-{number}", 1 + number / 100) for number in range(1, count + 1)]


class TestRentingGpus:
    def test_a_gpu_slower_than_planned_ends_itself_before_runpod_stops_it_and_the_next_hears_the_rest(
        self, tmp_path: Path
    ) -> None:
        owner = Owner(tmp_path, silents(20))
        (slow,) = owner.rents()

        assert owner.runs_on(slow, each_clip=timedelta(minutes=10)) == [f"clip-{n}" for n in range(1, 12)]
        (next_one,) = owner.rents()
        assert clips_of(next_one) == [f"clip-{n}" for n in range(12, 21)]
        owner.runs_on(next_one)
        assert (owner.rents(), owner.runpod.still_rented) == ([], [])

    def test_many_clips_are_shared_out_so_that_each_gpu_has_time_for_its_own(self, tmp_path: Path) -> None:
        owner = Owner(tmp_path, silents(100))

        gpus = owner.rents()

        assert sorted(name for gpu in gpus for name in clips_of(gpu)) == sorted(f"clip-{n}" for n in range(1, 101))
        for gpu in gpus:
            assert timedelta(minutes=15) + len(clips_of(gpu)) * timedelta(seconds=112) < timedelta(hours=2)
            assert not gpu.name.startswith(SESSIONS)
        assert len(gpus) == _GPUS_FOR_A_HUNDRED_CLIPS

    def test_asked_again_while_its_gpus_still_hear_it_rents_no_more_and_names_them(self, tmp_path: Path) -> None:
        owner = Owner(tmp_path, silents(100))
        session = f"{SESSIONS}1"
        asyncio.run(
            owner.runpod.rent(
                session, A_CARD, start_script="", settings={}, stop_at=owner.clock.now() + timedelta(hours=2)
            )
        )
        hearing = owner.rents()
        assert len(hearing) == _GPUS_FOR_A_HUNDRED_CLIPS

        said = bench(["make-stored-model-outputs", "eng_Latn"], owner.outside)

        assert all(gpu.name in said for gpu in hearing)
        assert session not in said
        assert [gpu.name for gpu in owner.runpod.still_rented] == [session, *(gpu.name for gpu in hearing)]

    @pytest.mark.parametrize("trouble", [None, Trouble.ANSWER_LOST])
    def test_a_gpu_that_runpod_is_slow_to_own_up_to_is_never_rented_again(
        self, tmp_path: Path, trouble: Trouble | None
    ) -> None:
        owner = Owner(tmp_path, silents(100))
        owner.runpod.meets(lambda ask: trouble if ask == "rent" else None)
        a_minute = timedelta(minutes=1)
        owner.runpod.shows(lambda gpu: gpu if owner.clock.now() - gpu.rented_at >= a_minute else None)

        hearing = owner.rents()

        assert sorted(name for gpu in hearing for name in clips_of(gpu)) == sorted(f"clip-{n}" for n in range(1, 101))
        assert owner.rents() == []

    @pytest.mark.parametrize("fails", ["has none free", "rent", "rented"])
    def test_when_no_gpu_can_be_rented_it_says_so_and_the_next_ask_rents_them_all(
        self, tmp_path: Path, fails: str
    ) -> None:
        owner = Owner(tmp_path, silents(100))
        owner.runpod.has_free(lambda _card: fails != "has none free")
        owner.runpod.meets(lambda ask: Trouble.NOT_REACHED if ask == fails else None)

        with pytest.raises(Stopped):
            owner.rents()

        assert owner.runpod.gpus == []
        owner.runpod.has_free(lambda _card: True)
        owner.runpod.meets(lambda _ask: None)
        assert len(owner.rents()) == _GPUS_FOR_A_HUNDRED_CLIPS

    def test_it_waits_for_a_run_already_playing_as_two_at_once_make_the_machine_swap(self, tmp_path: Path) -> None:
        owner = heard(tmp_path, *silents(2))
        playing, done = threading.Event(), threading.Event()

        def a_run() -> bool:
            with owner.machine.turn("another run"):
                playing.set()
                return done.wait(1)

        with ThreadPoolExecutor() as beside:
            run = beside.submit(a_run)
            playing.wait()
            owner.rents()
            done.set()
            done_while_it_played = run.result()

        assert not done_while_it_played

    def test_a_gpu_whose_hearing_hangs_ends_itself_and_keeps_its_log(self, tmp_path: Path) -> None:
        (gpu,) = Owner(tmp_path, silents(1)).rents()
        assert datetime.fromtimestamp(int(gpu.settings["HEARING_STOPPED_AT"]), gpu.stop_at.tzinfo) < gpu.stop_at
        machine, shelf = tmp_path / "machine", tmp_path / "shelf"
        machine.mkdir()
        shelf.mkdir()
        with tarfile.open(shelf / "code.tar.gz", "w:gz") as code:
            code.addfile(tarfile.TarInfo("src/voicewell/gpus/runpod/install.sh"))
        for program, does in {
            "curl": '[[ $* == *"-T "* ]] && cp "$(sed "s/.*-T \\([^ ]*\\).*/\\1/" <<< "$*")" "${@: -1}" || cat "${@: -1}"',
            "python3": "echo Hearing; exec sleep 30",
            "timeout": 'seconds=$1; shift; "$@" & hung=$!; sleep "$seconds"; kill "$hung"; wait "$hung"',
        }.items():
            (machine / program).write_text(f"#!/bin/bash\n{does}\n")
            (machine / program).chmod(0o755)
        now = int(shelf.stat().st_mtime)
        settings = {**gpu.settings, "RENTAL_FOLDER": f"{shelf}/", "HEARING_STOPPED_AT": str(now + 2)}

        ended = subprocess.run(
            ["bash", "-c", gpu.start_script],
            env={"PATH": f"{machine}:{os.environ['PATH']}", **settings},
            timeout=20,
            check=False,
        )

        assert ended.returncode != 0
        assert "Hearing" in (shelf / gpu.settings["RENTAL_LOG"]).read_text()
