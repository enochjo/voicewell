"""The Install trial: a Bench rental run by hand, never part of the checks, proving that the GPU listener's three
models install together on a real GPU on Python 3.12 (ADR 62), and measuring the two ways a GPU can get PyTorch (ADR 35).

Run it as scripts/bench install-trial. It rents one GPU through the Bench rental, as a remake does, so it follows the
owner's money rules (ADR 45); installs the GPU's group of libraries on it from the lock file both ways ADR 35 weighs,
loads the three models as a session's GPU does, times a busy beat's voiceprints, prints the GPU's report and what the rental cost, and always ends the GPU.
"""

import traceback
from collections.abc import Callable, Sequence
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.bench.bench_rental import BenchRentals, Interrupted, Limits, RentedGpu, Start, Task
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying import CHECKOUT, code_of
from voicewell.bench.stopped import Stopped
from voicewell.clock import Clock
from voicewell.renting import Ran, RunPod

# The longest the GPU is kept, and what its quote is for. A whole trial on a slow machine is about 10 minutes:
# up to 3.5 to start the machine, about 1 per install and 0.5 per load (docs/research/gpu-start-times.md).
TRIAL_LIMIT = timedelta(minutes=30)
HERE = Path(__file__).parent


def try_install(
    runpod: RunPod,
    shelf: HomeShelf,
    clock: Clock,
    limits: Limits,
    owner_types_yes: Callable[[str], bool],
    huggingface_token: str,
    trials: Path,
) -> bool:
    """Runs one Install trial on a GPU of a Bench rental from `runpod`, on `clock`, its record kept on `shelf`, within
    `limits`, asking `owner_types_yes` for a yes when its quote doesn't fit them; giving its model downloads
    `huggingface_token`, prints its report and what the rental cost, and answers whether every step on the GPU
    succeeded; False, too, when nothing was rented, the trial outran `TRIAL_LIMIT` or RunPod failed to run it.

    It rents, asks the owner, records, ends and keeps logs as `BenchRentals.rent` promises, for one GPU quoted at its
    Card's price for `TRIAL_LIMIT`, and asks the owner about "An Install trial". Its logs, what its GPU printed as
    `gpu-1.log` and its Runpod log as `gpu-1.runpod.log`, go in a folder of its own in `trials`, named for when it ran
    on `clock`, which it names at the end with any Runpod log that couldn't be kept. Stopped at Ctrl-C or by the
    terminate or hang-up signal, it stops as `BenchRentals.rent` does, saying so, and naming that folder and any
    Runpod log not kept once its GPU was ended."""
    rentals = BenchRentals(runpod, shelf, clock, limits, owner_types_yes)
    logs = trials / f"{clock.now():%Y-%m-%d-%H%M%S}"
    # The trial's GPU, once the rental hands it over.
    handed: list[RentedGpu[None]] = []

    async def trial(gpus: Sequence[RentedGpu[None]]) -> tuple[RentedGpu[None], Ran | None]:
        (gpu,) = gpus
        handed.append(gpu)
        card = gpu.card
        print(
            f"Rented GPU {gpu.name} on {card.name} at ${card.dollars_per_hour}/h, quoted at ${gpu.quote:.2f} at most."
        )
        print(
            "Installing and loading the three models on it; this takes about 10 minutes, and the report comes at the end."
        )
        files = code_of(CHECKOUT)
        files |= {name: (HERE / name).read_bytes() for name in ("on_gpu.sh", "load_models.py")}
        ran = None
        printed = ""
        try:
            ran = await gpu.run(files, "bash on_gpu.sh", {"HF_TOKEN": huggingface_token}, gpu.until)
            printed = "" if ran is None else ran.output
        except Exception:  # noqa: BLE001 - RunPod failing to run it fails the trial, its cost and logs still told.
            ran = Ran(1, f"RunPod couldn't run the trial on its GPU:\n{traceback.format_exc()}")
        finally:
            await gpu.end(printed)
        return gpu, ran

    try:
        rental = rentals.rent(
            job="Install trial",
            quoted="An Install trial",
            most_gpus=1,
            # The whole trial is one task taking up to its limit, nothing started before it.
            work=[Task(None, Decimal(TRIAL_LIMIT.total_seconds()), Start(Decimal(0)))],
            card_kind=None,
            logs=logs,
            use=trial,
        )
    except Interrupted as stopped:
        # A GPU rented or left over may have been ended, its logs kept, before the trial's GPU was handed over.
        kept = "" if stopped.where_logs_are is None else f" {stopped.where_logs_are}"
        if handed:
            print(f"Stopped, and its GPU ended.{kept}")
        else:
            print(f"Stopped before its GPU was ready, and nothing it rented is left running.{kept}")
        raise
    if isinstance(rental, Stopped):
        print(rental.reason)
        return False
    gpu, ran = rental.used
    if ran is None:
        print(f"The trial didn't finish within {TRIAL_LIMIT}.")
    else:
        print(ran.output)
    minutes = (clock.now() - gpu.since).total_seconds() / 60
    print(f"Ended GPU {gpu.name} after {minutes:.1f} min, about ${rental.receipt.cost:.2f} at its price.")
    print(rental.receipt.where_logs_are())
    return ran is not None and ran.exit_code == 0
