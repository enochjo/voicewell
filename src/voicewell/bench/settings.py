"""The settings the Bench's commands read. Renting's sit in `voicewell.bench.commands`, the only commands that rent."""

from dataclasses import dataclass
from pathlib import Path

from voicewell.home_shelf import HomeShelf
from voicewell.home_shelf.adapter import TigrisHomeShelf


@dataclass(frozen=True)
class HomeShelfSettings:
    """Read on the Mac, and on a GPU a remake rents, which the Mac sends them."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str

    def shelf(self) -> HomeShelf:
        """The Home shelf these settings name."""
        return TigrisHomeShelf(self.tigris_home_bucket, self.tigris_home_key_id, self.tigris_home_secret)


@dataclass(frozen=True)
class MacBenchFolder:
    """The Mac's folder kept out of git, shared by every checkout."""

    mac_bench_folder: str

    @property
    def folder(self) -> Path:
        """The Mac's Bench folder."""
        return Path(self.mac_bench_folder)

    def local_copies(self) -> Path:
        local_copies = self.folder / "test-clip-sets"
        local_copies.mkdir(parents=True, exist_ok=True)
        return local_copies
