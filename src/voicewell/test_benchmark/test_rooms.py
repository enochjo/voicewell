import asyncio
import os
import re
import subprocess
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pytest

from voicewell.benchmark import MicOff, Room, RoomPhone, Stopped, StoredRoom
from voicewell.benchmark.command import Outside, Renting, bench_command
from voicewell.benchmark.rooms.cloner.fake import FakeCloner
from voicewell.gpus import Gpus
from voicewell.gpus.runpod import CardAndDisk
from voicewell.gpus.runpod.fake import A_CARD, CardWithoutDisk, FakeRunPod, Trouble
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.home_shelf.fake import FakeHomeShelf
from voicewell.shared.tasks import started
from voicewell.test_benchmark import never_asked

A5000 = CardWithoutDisk("NVIDIA RTX A5000", Decimal("0.30"), 24, "NVIDIA")
A6000 = CardWithoutDisk("NVIDIA RTX A6000", Decimal("0.90"), 48, "NVIDIA")
L4 = CardWithoutDisk("NVIDIA L4", Decimal("0.40"), 24, "NVIDIA")
TIME_TO_WORK = timedelta(hours=1)

TEA = """\
phone | late | jitter | muted
1     | 0.10 | 0.02   |
2     | 0.40 | 0.05   | 4-6, 9-10

person | language | sounds like       | by phone
Ann    | eng_Latn | en_us/dev/ann.wav | 1
Bora   | kor_Hang | ko_kr/dev/bo.wav  | 2

after | person | says                                | meaning
0.5   | Ann    | do you want tea or coffee now Bora  |
0.2   | Bora   | 저는 차 주세요                         | Tea for me, please.
-1.0  | Ann    | and there is no sugar left          |
"""


@dataclass(frozen=True)
class Made:
    room: Room
    sound: npt.NDArray[np.float64]

    def loudness(self, start: float, *, to: float) -> list[float]:
        heard = self.sound[round(start * 24_000) : round(to * 24_000)]
        each: list[float] = np.sqrt((heard**2).mean(axis=0)).tolist()
        return each


class Bench:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.rooms = folder / "rooms"
        self.cloner = FakeCloner()
        self.clock = SteppedClock()
        self.shelf = FakeHomeShelf(self.clock)
        self.runpod = FakeRunPod(self.clock, program=self._works)
        self.gpu: Callable[[Mapping[str, str]], Coroutine[object, object, None]] = self.runs_the_start_script
        self.broken: tuple[str, ...] = ()
        self.play_goes = "true"
        self.left_to_work = TIME_TO_WORK
        self.job: asyncio.Task[None] | None = None

    def script(self, text: str = TEA) -> Path:
        path = self.folder / "tea.txt"
        path.write_text(text)
        return path

    def runs(self, job: str, *files: Path) -> None:
        outside = Outside(
            cloner=lambda _recordings: self.cloner,
            renting=lambda: Renting(Gpus(self.runpod, self.clock), self.shelf, self.clock),
            clock=self.clock,
            rooms=self.rooms,
            listener=never_asked,
            timed_gpu=never_asked,
            writer=never_asked,
            haiku=never_asked,
        )

        async def running() -> None:
            self.job = started(bench_command([job, *map(str, files)], outside))
            await self.clock.run_until(self.job)

        asyncio.run(running(), loop_factory=SettlingLoop)

    def makes(self, text: str = TEA) -> Made:
        self.runs("make", self.script(text))
        recorded = StoredRoom(self.rooms / "tea").recorded()
        return Made(recorded.room, recorded.sound / 32768)

    async def _works(self, settings: Mapping[str, str]) -> None:
        await self.gpu(settings)

    async def runs_the_start_script(self, settings: Mapping[str, str]) -> None:
        await self.clock.sleep(self._stays_after_working(settings))

    def _stays_after_working(self, settings: Mapping[str, str]) -> float:
        machine = self.folder / self.runpod.gpus[-1].id
        links = {name: link for name, link in settings.items() if name.endswith("_LINK") or name == "CODE_ADDRESS"}
        shelf = {name: machine / name for name in links}
        machine.mkdir()
        shelf["CODE_ADDRESS"].write_bytes(self.shelf.read_through(links["CODE_ADDRESS"]))
        for program, does in {
            "curl": '[[ $* != *file://* ]] || exec /usr/bin/curl "$@"',
            "uv": "",
            "sleep": 'echo "$1" > "$HOME/last sleep"; exec /bin/sleep 0.1',
            "date": f'echo "$((ENDS_AT - {int(self.left_to_work.total_seconds())}))"',
            "timeout": """exec perl -e 'alarm shift; exec @ARGV' "$@" """,
            "python3": f"""case "$*" in
              *cuInit*) exit {int(self.runpod.gpus[-1].card.name in self.broken)} ;;
              *"main() make given/tea.txt") mkdir -p "$ROOMS"; head -c 9 given/tea.txt > "$ROOMS/tea.flac"; echo '{{}}' > "$ROOMS/tea.json" ;;
              *"main() play benchmark-data/rooms/tea") {self.play_goes} && cat "$ROOMS/tea.flac" "$ROOMS/tea.json" && echo "$HAIKU_API_KEY" > "$ROOMS/tea.played" ;;
              *"main() time benchmark-data/rooms/tea") cat "$ROOMS/tea.flac" "$ROOMS/tea.json" && echo "${{HAIKU_API_KEY-no key}}" > "$ROOMS/tea.timed" ;;
            esac""",
        }.items():
            (machine / program).write_text(f"#!/bin/bash\n{does}\n")
            (machine / program).chmod(0o755)
        paths = {name: f"file://{path}" for name, path in shelf.items()}
        subprocess.run(
            ["bash", "-c", self.runpod.gpus[-1].start_script],
            env={**settings, **paths, "PATH": f"{machine}:{os.environ['PATH']}", "HOME": str(machine)},
            timeout=20,
            check=False,
        )
        for name in ("LOG_LINK", "BROKEN_GPU_LINK", "RESULTS_LINK"):
            if shelf[name].exists():
                self.shelf.write_through(links[name], shelf[name].read_bytes())
        return float((machine / "last sleep").read_text())


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    return Bench(tmp_path)


class TestMakingARoom:
    def test_a_room_says_whose_mic_was_off_and_who_talked_when_with_no_silence_counted_as_talk(
        self, bench: Bench
    ) -> None:
        made = bench.makes()

        assert made.room.phones == (
            RoomPhone(0.10, 0.02, ()),
            RoomPhone(0.40, 0.05, (MicOff(4.0, 6.0), MicOff(9.0, 10.0))),
        )
        assert [(each.person, each.language, each.text) for each in made.room.spoken] == [
            ("Ann", "eng_Latn", "do you want tea or coffee now Bora"),
            ("Bora", "kor_Hang", "저는 차 주세요"),
            ("Ann", "eng_Latn", "and there is no sugar left"),
        ]
        times = [time for each in made.room.spoken for time in (each.start, each.end)]
        assert times == pytest.approx([0.5, 4.5, 4.7, 6.2, 5.2, 8.2], abs=0.05)
        before, talking = made.loudness(0.1, to=0.4), made.loudness(0.6, to=4.0)
        assert talking[0] > 3 * before[0]

    def test_a_phone_hears_who_sits_by_it_best(self, bench: Bench) -> None:
        made = bench.makes()

        by_ann, by_bora = made.loudness(0.6, to=4.4), made.loudness(4.75, to=5.15)

        assert by_ann[0] / by_ann[1] > 1.5 * by_bora[0] / by_bora[1]

    def test_two_people_are_never_given_one_persons_voice(self, bench: Bench) -> None:
        bench.cloner = FakeCloner(same_person_as={"ko_kr/dev/bo.wav": "en_us/dev/ann.wav"})

        with pytest.raises(Stopped, match=r"Ann.*Bora"):
            bench.makes()

        assert not bench.rooms.exists()


class TestRentingAGpu:
    def test_one_gpu_makes_and_plays_the_rooms_and_is_deleted_once_they_are_brought_back(self, bench: Bench) -> None:
        bench.runs("make-and-play-on-gpu", bench.script())

        assert {path.name for path in bench.rooms.iterdir()} == {"tea.flac", "tea.json", "tea.played"}
        assert (bench.rooms / "tea.flac").read_text() == TEA[:9]
        (gpu,) = bench.runpod.gpus
        assert gpu.ended_at is not None
        assert gpu.ended_at - gpu.rented_at < timedelta(minutes=1)

    def test_a_room_made_before_is_played_alone(self, bench: Bench) -> None:
        bench.makes()
        made = (bench.rooms / "tea.flac").read_bytes()

        bench.runs("play-on-gpu", bench.rooms / "tea")

        assert (bench.rooms / "tea.played").read_text() == "{{ RUNPOD_SECRET_anthropic_api_key }}\n"
        assert (bench.rooms / "tea.flac").read_bytes() == made
        assert bench.runpod.still_rented == []

    def test_a_room_is_timed_on_a_gpu_that_gets_no_key_to_haiku(self, bench: Bench) -> None:
        bench.makes()

        bench.runs("time-on-gpu", bench.rooms / "tea")

        assert (bench.rooms / "tea.timed").read_text() == "no key\n"
        assert bench.runpod.still_rented == []

    def test_a_room_kept_elsewhere_is_played_into_its_own_folder(self, bench: Bench) -> None:
        bench.makes()
        elsewhere = bench.rooms.rename(bench.folder / "elsewhere")

        bench.runs("play-on-gpu", elsewhere / "tea")

        assert (elsewhere / "tea.played").exists()
        assert not bench.rooms.exists()

    def test_a_job_survives_the_home_shelf_being_out_of_reach_for_a_while(self, bench: Bench) -> None:
        async def works_while_the_shelf_is_away(settings: Mapping[str, str]) -> None:
            bench.shelf.unreachable = True
            await bench.clock.sleep(5 * 60)
            bench.shelf.unreachable = False
            await bench.runs_the_start_script(settings)

        bench.gpu = works_while_the_shelf_is_away

        bench.runs("make-on-gpu", bench.script())

        assert (bench.rooms / "tea.flac").exists()
        assert bench.runpod.still_rented == []

    def test_a_gpu_that_only_makes_rooms_gets_no_key_to_haiku(self, bench: Bench) -> None:
        bench.runs("make-on-gpu", bench.script())

        assert {path.name for path in bench.rooms.iterdir()} == {"tea.flac", "tea.json"}
        assert "{{ RUNPOD_SECRET_anthropic_api_key }}" not in bench.runpod.gpus[0].settings.values()

    def test_a_card_whose_cuda_is_broken_is_deleted_before_another_is_rented(self, bench: Bench) -> None:
        bench.runpod.offers(A_CARD, A5000)
        bench.broken = (A_CARD.name,)

        bench.runs("make-on-gpu", bench.script())

        broken, works = bench.runpod.gpus
        assert (broken.card.name, works.card.name) == (A_CARD.name, A5000.name)
        assert broken.ended_at is not None
        assert broken.ended_at <= works.rented_at
        assert (bench.rooms / "tea.flac").exists()
        assert bench.runpod.still_rented == []

    def test_when_playing_fails_the_room_made_is_still_brought_back_and_the_log_says_why(
        self, bench: Bench, capsys: pytest.CaptureFixture[str]
    ) -> None:
        bench.play_goes = 'echo "CUDA out of memory"; exit 1'

        with pytest.raises(Stopped, match=r"tea\.played"):
            bench.runs("make-and-play-on-gpu", bench.script())

        assert (bench.rooms / "tea.flac").exists()
        assert "CUDA out of memory" in capsys.readouterr().out
        assert bench.runpod.still_rented == []

    def test_a_gpu_whose_job_hangs_stops_it_in_time_to_hand_in_the_room_made(self, bench: Bench) -> None:
        bench.play_goes = "exec /bin/sleep 30"
        bench.left_to_work = timedelta(seconds=1)

        with pytest.raises(Stopped, match=r"tea\.played"):
            bench.runs("make-and-play-on-gpu", bench.script())

        assert (bench.rooms / "tea.flac").exists()
        assert bench.runpod.still_rented == []

    def test_no_fourth_gpu_is_rented_once_cuda_starts_on_none_of_three_cards(self, bench: Bench) -> None:
        bench.runpod.offers(A_CARD, A5000, L4, A6000)
        bench.broken = (A_CARD.name, A5000.name, L4.name)

        with pytest.raises(Stopped) as stopped:
            bench.runs("make-on-gpu", bench.script())

        assert [gpu.card.name for gpu in bench.runpod.gpus] == [*bench.broken]
        assert all(name in str(stopped.value) for name in bench.broken)
        assert bench.runpod.still_rented == []

    def test_the_owner_is_told_the_most_a_gpu_can_cost_and_then_what_it_did(
        self, bench: Bench, capsys: pytest.CaptureFixture[str]
    ) -> None:
        async def works_for_20_minutes(settings: Mapping[str, str]) -> None:
            await bench.clock.sleep(20 * 60)
            await bench.runs_the_start_script(settings)

        bench.runpod.offers(A6000)
        bench.gpu = works_for_20_minutes

        bench.runs("make-on-gpu", bench.script())

        said = capsys.readouterr().out
        assert re.findall(r"\$\d+\.\d\d", said) == ["$0.91", "$0.42", "$0.30"]

    @pytest.mark.parametrize("trouble", ["hangs", "vanishes", "the owner stops it", "RunPod's answer is lost"])
    def test_the_gpu_is_deleted_whatever_goes_wrong(self, bench: Bench, trouble: str) -> None:
        async def goes_wrong(_settings: Mapping[str, str]) -> None:
            if trouble == "vanishes":
                return
            if trouble == "the owner stops it":
                assert bench.job is not None
                bench.job.cancel()
            await asyncio.Event().wait()

        bench.gpu = goes_wrong
        if trouble == "RunPod's answer is lost":
            bench.runpod.meets(lambda ask: Trouble.ANSWER_LOST if ask == "rent" else None)
            unlisted = timedelta(minutes=3)
            bench.runpod.shows(lambda gpu: gpu if bench.clock.now() - gpu.rented_at >= unlisted else None)

        with pytest.raises((Stopped, asyncio.CancelledError)):
            bench.runs("make-on-gpu", bench.script())

        (gpu,) = bench.runpod.gpus
        assert gpu.ended_at is not None
        assert gpu.ended_at - gpu.rented_at < timedelta(minutes=30)

    def test_a_job_of_many_rooms_that_hangs_is_over_before_runpod_stops_its_gpu(self, bench: Bench) -> None:
        async def hangs(_settings: Mapping[str, str]) -> None:
            await asyncio.Event().wait()

        bench.gpu = hangs
        scripts = [bench.script().rename(bench.folder / f"tea {number}.txt") for number in range(20)]

        with pytest.raises(Stopped):
            bench.runs("make-on-gpu", *scripts)

        (gpu,) = bench.runpod.gpus
        assert gpu.ended_at is not None
        assert gpu.ended_at < gpu.stop_at

    def test_while_a_gpu_is_at_work_no_second_one_is_rented(self, bench: Bench) -> None:
        name = "voicewell-benchmark-2026-01-01-1"
        stop_at = bench.clock.now() + timedelta(hours=2)
        asyncio.run(
            bench.runpod.rent(
                name, CardAndDisk(A_CARD.with_disk(50), 50), start_script="", settings={}, stop_at=stop_at
            )
        )

        with pytest.raises(Stopped, match=name):
            bench.runs("make-on-gpu", bench.script())

        assert [gpu.name for gpu in bench.runpod.gpus] == [name]

    @pytest.mark.parametrize("away", ["Home shelf", "RunPod"])
    def test_with_the_home_shelf_or_runpod_out_of_reach_the_owner_is_told_which_and_nothing_is_rented(
        self, bench: Bench, away: str
    ) -> None:
        bench.shelf.unreachable = away == "Home shelf"
        bench.runpod.meets(lambda _ask: Trouble.NOT_REACHED if away == "RunPod" else None)

        with pytest.raises(Stopped, match=away):
            bench.runs("make-on-gpu", bench.script())

        assert bench.runpod.gpus == []

    @pytest.mark.parametrize(
        ("changed", "named"),
        [(("-1.0  | Ann ", "-1.0  | Cho "), "Cho"), (("ko_kr/dev/bo.wav ", "en_us/dev/ann.wav"), "Ann and Bora")],
    )
    def test_a_script_with_a_stranger_or_a_voice_used_twice_rents_nothing(
        self, bench: Bench, changed: tuple[str, str], named: str
    ) -> None:
        with pytest.raises(Stopped, match=rf"tea\.txt.*{named}"):
            bench.runs("make-on-gpu", bench.script(TEA.replace(*changed)))

        assert bench.runpod.gpus == []
