import io
import tarfile
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path, PurePath

from voicewell.benchmark import ROOMS, HaikuSettings, Stopped, StoredRoom
from voicewell.benchmark.rooms import Script
from voicewell.gpus import (
    ENDS_ITSELF_AFTER,
    Card,
    GpuJob,
    GpuNeeds,
    Gpus,
    GpuState,
    HeldByRunPod,
    NoGpu,
    RentedGpu,
    RunPodFailed,
    packed_code_with,
)
from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf, HomeShelfFailed
from voicewell.shared.settings import as_environment
from voicewell.shared.speech_models import SpeechModels

__all__ = ["Renting", "Work", "run_on_a_gpu"]

_START_SCRIPT = (Path(__file__).parent / "on_the_gpu.sh").read_text()
_OURS = "voicewell-benchmark-"
_SHELF_FOLDER = "benchmark-rentals/"
_CARDS_TRIED = 3
_LOADED = SpeechModels()
_SET_UP_WITHIN = timedelta(minutes=20)
_EACH_ROOM_WITHIN = timedelta(minutes=6)
_HANDED_IN_WITHIN = timedelta(minutes=2)
_LOOKED_AT_EVERY = timedelta(seconds=10)
_STAYS = timedelta(minutes=1)

_CODE, _LOG, _RESULTS, _BROKEN_GPU = "code.tar.gz", "log", "results.tar.gz", "broken-gpu"


@dataclass(frozen=True)
class Renting:
    gpus: Gpus
    shelf: HomeShelf
    clock: Clock


@dataclass(frozen=True)
class Work:
    makes: Sequence[Script]
    plays: Sequence[StoredRoom]
    times: Sequence[StoredRoom]


@dataclass(frozen=True)
class _Errand:
    given: Mapping[str, bytes]
    jobs: str
    brings: Mapping[str, Path]
    works_for: timedelta
    asks_haiku: bool


async def run_on_a_gpu(renting: Renting, folder: Path, work: Work) -> None:
    errand = _errand(folder, work)
    name = f"{renting.clock.now():%Y-%m-%d-%H%M%S}"
    try:
        rented = await renting.gpus.rented(_OURS)
        if already := [gpu for gpu in rented if gpu.state is not GpuState.STOPPED]:
            raise Stopped(
                f"{already[0].name} is still at work, and the Benchmark rents one GPU at a time. Wait for it, or end "
                f"it with scripts/gpus end {already[0].name}."
            )
        renting.shelf.put(f"{_SHELF_FOLDER}{name}/{_CODE}", packed_code_with(errand.given))
    except (RunPodFailed, HomeShelfFailed) as failed:
        raise Stopped(f"No GPU was rented. {failed}") from failed
    broken: list[str] = []
    while len(broken) < _CARDS_TRIED:
        rental = _Rental(errand, renting, name=name, number=len(broken) + 1)
        if (card := await rental.broken_card(known=broken)) is None:
            return
        print(f"The {card}'s CUDA doesn't start, so another Card is tried.", flush=True)
        broken.append(card)
    raise Stopped(f"CUDA started on none of {', '.join(broken)}. Try again in a while.")


def _errand(folder: Path, work: Work) -> _Errand:
    scripts = {f"given/{script.name}.txt": script.text.encode() for script in work.makes}
    made = {script.name for script in work.makes}
    made_before = [file for room in (*work.plays, *work.times) if room.name not in made for file in room.recording]
    jobs = {
        "make": list(scripts),
        "play": [str(ROOMS / room.name) for room in work.plays],
        "time": [str(ROOMS / room.name) for room in work.times],
    }
    recordings = [file for name in made for file in StoredRoom(folder / name).recording]
    return _Errand(
        given=scripts | {str(ROOMS / file.name): file.read_bytes() for file in made_before},
        jobs="\n".join("\t".join([job, *files]) for job, files in jobs.items() if files),
        brings={
            file.name: file
            for file in [
                *recordings,
                *(room.played_file for room in work.plays),
                *(room.timed_file for room in work.times),
            ]
        },
        works_for=_SET_UP_WITHIN + _EACH_ROOM_WITHIN * (len(work.makes) + len(work.plays) + len(work.times)),
        asks_haiku=bool(work.plays),
    )


class _HandedIn:
    def __init__(self, shelf: HomeShelf, folder: str, *, brings: Mapping[str, Path]) -> None:
        self._shelf = shelf
        self._folder = folder
        self._brings = brings
        self._log_said = 0

    def whether_it_worked(self) -> bool | None:
        handed_in = {name.removeprefix(self._folder) for name in self._shelf.names(self._folder)}
        if _LOG in handed_in:
            log = self._shelf.get(self._folder + _LOG).decode(errors="replace")
            print(log[self._log_said :], end="", flush=True)
            self._log_said = len(log)
        if _BROKEN_GPU in handed_in:
            return False
        if _RESULTS in handed_in:
            self._bring_back(self._shelf.get(self._folder + _RESULTS))
            return True
        return None

    def _bring_back(self, results: bytes) -> None:
        wanted = self._brings
        with tarfile.open(fileobj=io.BytesIO(results)) as archive:
            brought = {PurePath(each.name).name: each for each in archive.getmembers()}
            for name in wanted.keys() & brought.keys():
                content = archive.extractfile(brought[name])
                assert content is not None, f"{name} is a file"
                wanted[name].parent.mkdir(parents=True, exist_ok=True)
                wanted[name].write_bytes(content.read())
        if missing := wanted.keys() - brought.keys():
            raise Stopped(f"The GPU failed before it made {', '.join(sorted(missing))}; its log above says why.")


class _Rental:
    def __init__(self, errand: _Errand, renting: Renting, *, name: str, number: int) -> None:
        self._errand = errand
        self._renting = renting
        self._code = f"{_SHELF_FOLDER}{name}/{_CODE}"
        self._handed_in = f"{_SHELF_FOLDER}{name}/{number}/"
        self._name = f"{_OURS}{name}-{number}"
        self._ends_at = renting.clock.now() + min(errand.works_for + _HANDED_IN_WITHIN, ENDS_ITSELF_AFTER)

    async def broken_card(self, *, known: Collection[str]) -> str | None:
        def why_not(card: Card) -> str | None:
            broken = f"CUDA doesn't start on the {card.name}, and no other Card is free. Try again in a while."
            return broken if card.name in known else None

        rental: RentedGpu | NoGpu = NoGpu(None)
        try:
            rental = await self._renting.gpus.rent(self._job(), why_not)
            if isinstance(rental, NoGpu):
                raise Stopped(rental.why or "RunPod didn't say whether it rented a GPU. Try again in a while.")
            minutes = (self._ends_at - rental.rented_at) // timedelta(minutes=1)
            print(
                f"Rented {self._name}, an {rental.card} at ${rental.dollars_per_hour:.2f} an hour, for {minutes} "
                f"minutes at most: {_cost(rental, self._ends_at)}.",
                flush=True,
            )
            return None if await self._worked() else rental.card
        finally:
            if isinstance(rental, RentedGpu) or rental.why is None:
                await self._renting.gpus.end(self._name)
            if isinstance(rental, RentedGpu):
                print(f"The GPU is deleted. It cost {_cost(rental, self._renting.clock.now())}.", flush=True)

    def _job(self) -> GpuJob:
        shelf, lasts = self._renting.shelf, self._ends_at - self._renting.clock.now()
        settings = {
            "LOG_LINK": shelf.link_to_write(self._handed_in + _LOG, lasts),
            "RESULTS_LINK": shelf.link_to_write(self._handed_in + _RESULTS, lasts),
            "BROKEN_GPU_LINK": shelf.link_to_write(self._handed_in + _BROKEN_GPU, lasts),
            "ROOMS": str(ROOMS),
            "JOBS": self._errand.jobs,
            "ENDS_AT": str(int((self._ends_at - _HANDED_IN_WITHIN).timestamp())),
            "STAYS_SECONDS": str(int(_STAYS.total_seconds())),
        }
        haiku = as_environment(HaikuSettings(HeldByRunPod.ANTHROPIC_KEY)) if self._errand.asks_haiku else {}
        return GpuJob(
            self._name,
            GpuNeeds(_LOADED.memory_gb, _LOADED.rented_disk_gb),
            code_address=shelf.link_to_read(self._code, lasts),
            code_headers={},
            start_script=_START_SCRIPT,
            settings=settings | haiku,
        )

    async def _worked(self) -> bool:
        clock = self._renting.clock
        handed_in = _HandedIn(self._renting.shelf, self._handed_in, brings=self._errand.brings)
        while True:
            gpu = await self._renting.gpus.found(self._name)
            try:
                if (worked := handed_in.whether_it_worked()) is not None:
                    return worked
            except HomeShelfFailed as failed:
                print(f"{failed}. It is asked again.", flush=True)
            else:
                if isinstance(gpu, NoGpu) or gpu.state is GpuState.STOPPED:
                    raise Stopped("The GPU stopped before it handed anything in.")
            if clock.now() >= self._ends_at:
                raise Stopped("The GPU ran out of time before it handed anything in.")
            await clock.sleep(_LOOKED_AT_EVERY.total_seconds())


def _cost(gpu: RentedGpu, until: datetime) -> str:
    seconds = int((until - gpu.rented_at).total_seconds())
    return f"${gpu.dollars_per_hour * seconds / 3600:.2f}"
