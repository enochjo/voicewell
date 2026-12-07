"""Every setting and key the Bench's commands read."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HomeShelfSettings:
    """Read on the Mac, and on a GPU a remake rents, which the Mac sends them."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str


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


@dataclass(frozen=True)
class RentingSettings:
    """A Bench run never rents, so never reads these."""

    # Stays on the Mac: the GPU deletes itself with the key RunPod gives it for itself alone (ADR 130).
    runpod_api_key: str
    # Given only to the GPU's model downloads (ADR 130).
    huggingface_token: str
    # Where RunPod emails the owner as a remake's GPU starts, fails or stops waiting; an address on the RunPod account.
    runpod_notify_email: str


@dataclass(frozen=True)
class TranslatingSettings:
    """A run read as heard never reads this."""

    anthropic_api_key: str
