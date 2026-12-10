"""Every setting and key the Bench's commands read."""

from dataclasses import dataclass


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


@dataclass(frozen=True)
class RentingSettings:
    """A Bench run never rents, so never reads these."""

    # Stays on the Mac: RunPod deletes the GPU once its work ends, so the GPU needs no key of the owner's (ADR 130).
    runpod_api_key: str
    # Given only to the GPU's model downloads (ADR 130).
    huggingface_token: str


@dataclass(frozen=True)
class TranslatingSettings:
    """A run read as heard never reads this."""

    anthropic_api_key: str
