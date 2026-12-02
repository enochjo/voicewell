"""The settings the Bench's commands read, each kind read only by the commands that need it, all in one call to
`voicewell.settings.read_settings` per command: the Home shelf's and the Mac's Bench folder. A side loads
this file, so renting's settings sit in `voicewell.bench.commands`, which no side loads (ADR 72)."""

from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.home_shelf.adapter import TigrisHomeShelf


@dataclass(frozen=True)
class HomeShelfSettings:
    """The Home shelf's bucket on Tigris, and the key that reads and writes it, each read from the variable of its
    name in capitals, such as TIGRIS_HOME_BUCKET; on the Mac, and on a GPU a Bench run rents, which it sends them."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str

    def shelf(self) -> HomeShelf:
        """The Home shelf these settings name."""
        return TigrisHomeShelf(self.tigris_home_bucket, self.tigris_home_key_id, self.tigris_home_secret)


@dataclass(frozen=True)
class MacBenchFolder:
    """The Mac's folder kept out of git, shared by every checkout, read from MAC_BENCH_FOLDER. It holds the Source
    meetings in `ami/`, this Mac's copies of Test clip sets in `test-clip-sets/`, and each Bench run's results file
    and summary in `runs/`."""

    mac_bench_folder: str

    @property
    def folder(self) -> Path:
        """The Mac's Bench folder."""
        return Path(self.mac_bench_folder)

    def local_copies(self) -> Path:
        """The folder of this Mac's copies of Test clip sets, made if it isn't there yet."""
        local_copies = self.folder / "test-clip-sets"
        local_copies.mkdir(parents=True, exist_ok=True)
        return local_copies
