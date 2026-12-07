"""Stage 2's job file, like an sbatch script: its settings on top, then the steps that turn them into RunPod's request
for a GPU (ADR 153). The only place stage 2's settings live."""

from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Any

from voicewell.renting import BenchJob, Card, RunPod

# ── Your settings ────────────────────────────────────────────────────────────────────────────────────────────────
NAME = "remake-hearings"
TIME = timedelta(hours=1)  # the GPU deletes itself this long after it starts, finished or not
CARDS = ["NVIDIA RTX A5000", "NVIDIA RTX A4500"]  # first choice first
WAIT = timedelta(hours=12)  # how long RunPod keeps our place in line when no Card is free (30 days at most)
# ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────

DELETE_AFTER_SECONDS = "VOICEWELL_DELETE_AFTER_SECONDS"


async def queue(
    runpod: RunPod,
    card: Card,
    now: datetime,
    start_up: str,
    environment: Mapping[str, str],
    notify_email: str,
    show: Callable[[Mapping[str, Any]], None],
) -> bool:
    """Asks RunPod for one GPU on `card`, one of CARDS, that runs `start_up` with `environment` as it boots, emailing
    `notify_email` as it starts, fails or runs out of time, and showing the request to `show` just before it is sent;
    returns whether it waits in line, rather than renting at once."""
    return await runpod.queue_to_run(
        # Step 1, CARDS: one request per Card, in order, because RunPod's line takes one Card per request; the first
        # GPU to start hearing cancels the others still waiting.
        card,
        # Step 2, NAME: the GPU's name on RunPod's website, after "voicewell-bench-", so you can spot it there.
        BenchJob(NAME),
        # Fixed, not a setting: the boot script, on_a_rented_gpu_at_boot.sh. The image, Secure cloud and disk are the
        # same as every GPU the app rents, so they sit in the RunPod adapter, which sessions share.
        start_up,
        # Step 3, TIME: RunPod has no time limit of its own, so TIME goes to the GPU as seconds; its boot script
        # starts a timer with it that deletes the GPU.
        {**environment, DELETE_AFTER_SECONDS: str(int(TIME.total_seconds()))},
        # Step 4, WAIT: turned into a clock time; RunPod keeps our place in line until then, with the Mac off.
        now + WAIT,
        # Fixed, not a setting: RunPod emails the owner when the GPU starts, fails, or the wait runs out, so they hear
        # back with the Mac off. The address is the Bench's RUNPOD_NOTIFY_EMAIL setting, one on the RunPod account.
        notify_email,
        show,
    )
