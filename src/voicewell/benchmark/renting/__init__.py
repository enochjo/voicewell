import io
import tarfile
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path, PurePath

from voicewell.benchmark import ROOMS, Stopped, StoredRoom
from voicewell.benchmark.rooms.script import Script
from voicewell.gpus import ENDS_ITSELF_AFTER, Card, GpuJob, Gpus, GpuState, NoGpu, RentedGpu, packed_code
from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf

__all__ = ["Renting", "run_on_a_gpu"]

_START_SCRIPT = (Path(__file__).parent / "on_the_gpu.sh").read_text()
_OURS = "voicewell-benchmark-"
_SHELF_FOLDER = "benchmark-rentals/"
_CARDS_TRIED = 3
_SET_UP_WITHIN = timedelta(minutes=20)
_EACH_ROOM_WITHIN = timedelta(minutes=6)
_HANDED_IN_WITHIN = timedelta(minutes=2)
_LOOKED_AT_EVERY = timedelta(seconds=10)
_STAYS = timedelta(minutes=1)

_LOG, _RESULTS, _BROKEN_GPU = "log", "results.tar.gz", "broken-gpu"


@dataclass(frozen=True)
class Renting:
    gpus: Gpus
    shelf: HomeShelf
    clock: Clock
    anthropic_api_key: str
    hf_token: str


@dataclass(frozen=True)
class _Errand:
    given: Mapping[str, bytes]
    jobs: str
    brings: frozenset[str]
    works_for: timedelta
    asks_haiku: bool


async def run_on_a_gpu(renting: Renting, folder: Path, *, makes: Sequence[Script], plays: Sequence[StoredRoom]) -> None:
    errand = _errand(makes=makes, plays=plays)
    if already := [
        gpu.name
        for gpu in await renting.gpus.rented()
        if gpu.name.startswith(_OURS) and gpu.state is not GpuState.STOPPED
    ]:
        raise Stopped(
            f"{already[0]} is still at work, and the Benchmark rents one GPU at a time. Wait for it, or end it with "
            f"scripts/gpus end {already[0]}."
        )
    name = f"{renting.clock.now():%Y-%m-%d-%H%M%S}"
    renting.shelf.put(f"{_SHELF_FOLDER}{name}/code.tar.gz", packed_code())
    renting.shelf.put(f"{_SHELF_FOLDER}{name}/given.tar.gz", _packed(errand.given))
    broken: list[str] = []
    while len(broken) < _CARDS_TRIED:
        rental = _Rental(errand, renting, folder, name=name, number=len(broken) + 1)
        if (card := await rental.broken_card(known=broken)) is None:
            return
        print(f"The {card}'s CUDA doesn't start, so another Card is tried.", flush=True)
        broken.append(card)
    raise Stopped(f"CUDA started on none of {', '.join(broken)}. Try again in a while.")


def _errand(*, makes: Sequence[Script], plays: Sequence[StoredRoom]) -> _Errand:
    scripts = {f"given/{script.name}.txt": script.text.encode() for script in makes}
    made = {script.name for script in makes}
    made_before = [file for room in plays if room.name not in made for file in room.recording]
    jobs = {"make": list(scripts), "play": [str(ROOMS / room.name) for room in plays]}
    recordings = {file.name for name in made for file in StoredRoom(ROOMS / name).recording}
    return _Errand(
        given=scripts | {str(ROOMS / file.name): file.read_bytes() for file in made_before},
        jobs="\n".join("\t".join([job, *files]) for job, files in jobs.items() if files),
        brings=frozenset(recordings | {room.played_file.name for room in plays}),
        works_for=_SET_UP_WITHIN + _EACH_ROOM_WITHIN * (len(makes) + len(plays)),
        asks_haiku=bool(plays),
    )


class _Rental:
    def __init__(self, errand: _Errand, renting: Renting, folder: Path, *, name: str, number: int) -> None:
        self._errand = errand
        self._renting = renting
        self._folder = folder
        self._given = f"{_SHELF_FOLDER}{name}/"
        self._handed_in = f"{_SHELF_FOLDER}{name}/{number}/"
        self._name = f"{_OURS}{name}-{number}"
        self._ends_at = renting.clock.now() + min(errand.works_for, ENDS_ITSELF_AFTER)

    async def broken_card(self, *, known: Collection[str]) -> str | None:
        def why_not(card: Card) -> str | None:
            broken = f"CUDA doesn't start on the {card.name}, and no other Card is free. Try again in a while."
            return broken if card.name in known else None

        rental: RentedGpu | NoGpu = NoGpu(None)
        try:
            rental = await self._renting.gpus.rent(GpuJob(self._name, _START_SCRIPT, self._settings()), why_not)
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

    def _settings(self) -> dict[str, str]:
        shelf, lasts = self._renting.shelf, self._ends_at + _HANDED_IN_WITHIN - self._renting.clock.now()
        settings = {
            "CODE_LINK": shelf.link_to_read(f"{self._given}code.tar.gz", lasts),
            "GIVEN_LINK": shelf.link_to_read(f"{self._given}given.tar.gz", lasts),
            "LOG_LINK": shelf.link_to_write(self._handed_in + _LOG, lasts),
            "RESULTS_LINK": shelf.link_to_write(self._handed_in + _RESULTS, lasts),
            "BROKEN_GPU_LINK": shelf.link_to_write(self._handed_in + _BROKEN_GPU, lasts),
            "ROOMS": str(ROOMS),
            "JOBS": self._errand.jobs,
            "ENDS_AT": str(int(self._ends_at.timestamp())),
            "STAYS_SECONDS": str(int(_STAYS.total_seconds())),
            "HF_TOKEN": self._renting.hf_token,
        }
        return settings | ({"ANTHROPIC_API_KEY": self._renting.anthropic_api_key} if self._errand.asks_haiku else {})

    async def _worked(self) -> bool:
        shelf, clock = self._renting.shelf, self._renting.clock
        said = 0
        while True:
            gpu = await self._renting.gpus.found(self._name)
            handed_in = {name.removeprefix(self._handed_in) for name in shelf.names(self._handed_in)}
            if _LOG in handed_in:
                log = shelf.get(self._handed_in + _LOG).decode(errors="replace")
                print(log[said:], end="", flush=True)
                said = len(log)
            if _BROKEN_GPU in handed_in:
                return False
            if _RESULTS in handed_in:
                self._bring_back(shelf.get(self._handed_in + _RESULTS))
                return True
            if isinstance(gpu, NoGpu) or gpu.state is GpuState.STOPPED:
                raise Stopped("The GPU stopped before it handed anything in.")
            if clock.now() >= self._ends_at + _HANDED_IN_WITHIN:
                raise Stopped("The GPU ran out of time before it handed anything in.")
            await clock.sleep(_LOOKED_AT_EVERY.total_seconds())

    def _bring_back(self, results: bytes) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(results)) as archive:
            brought = {PurePath(each.name).name: each for each in archive.getmembers()}
            wanted = self._errand.brings
            archive.extractall(self._folder, [brought[each] for each in wanted & set(brought)], filter="data")
        if missing := wanted - set(brought):
            raise Stopped(f"The GPU failed before it made {', '.join(sorted(missing))}; its log above says why.")


def _cost(gpu: RentedGpu, until: datetime) -> str:
    seconds = int((until - gpu.rented_at).total_seconds())
    return f"${gpu.dollars_per_hour * seconds / 3600:.2f}"


def _packed(files: Mapping[str, bytes]) -> bytes:
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for name, content in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
