import io
import tarfile
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path, PurePath

from voicewell.benchmark.rooms import ROOMS, Stopped
from voicewell.gpus import ENDS_ITSELF_AFTER, GpuJob, Gpus, GpuState, NoGpu, RentedGpu, packed_code
from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import HomeShelf

__all__ = ["Errand", "Renting", "run_on_a_gpu"]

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
class Errand:
    given: Mapping[str, bytes]
    makes: tuple[str, ...]
    plays: tuple[str, ...]

    @property
    def brings(self) -> frozenset[str]:
        made = {f"{room}{ending}" for room in self.makes for ending in (".flac", ".json")}
        return frozenset(made | {f"{room}.played" for room in self.plays})


async def run_on_a_gpu(errand: Errand, renting: Renting, rooms: Path) -> None:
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
        rental = _Rental(errand, renting, rooms, name=name, number=len(broken) + 1)
        if (card := await rental.broken_card(leaving_out=broken)) is None:
            return
        print(f"The {card}'s CUDA doesn't start, so another Card is tried.", flush=True)
        broken.append(card)
    raise Stopped(f"CUDA started on none of {', '.join(broken)}. Try again in a while.")


class _Rental:
    def __init__(self, errand: Errand, renting: Renting, rooms: Path, *, name: str, number: int) -> None:
        self._errand = errand
        self._renting = renting
        self._rooms = rooms
        self._given = f"{_SHELF_FOLDER}{name}/"
        self._handed_in = f"{_SHELF_FOLDER}{name}/{number}/"
        self._name = f"{_OURS}{name}-{number}"
        works_for = _SET_UP_WITHIN + _EACH_ROOM_WITHIN * (len(errand.makes) + len(errand.plays))
        self._ends_at = renting.clock.now() + min(works_for, ENDS_ITSELF_AFTER)

    async def broken_card(self, *, leaving_out: Collection[str]) -> str | None:
        rental: RentedGpu | NoGpu = NoGpu(None)
        try:
            rental = await self._renting.gpus.rent(
                GpuJob(self._name, _START_SCRIPT, self._settings()), lambda _card: None, leaving_out=leaving_out
            )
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
            "PLAYS": "yes" if self._errand.plays else "no",
            "ENDS_AT": str(int(self._ends_at.timestamp())),
            "STAYS_SECONDS": str(int(_STAYS.total_seconds())),
            "HF_TOKEN": self._renting.hf_token,
        }
        return settings | ({"ANTHROPIC_API_KEY": self._renting.anthropic_api_key} if self._errand.plays else {})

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
        self._rooms.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(results)) as archive:
            brought = {PurePath(each.name).name: each for each in archive.getmembers()}
            wanted = self._errand.brings
            archive.extractall(self._rooms, [brought[each] for each in wanted & set(brought)], filter="data")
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
