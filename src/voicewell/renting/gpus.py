"""scripts/gpus' subcommands, each given its words and the RunPod port, returning what it prints."""

import argparse
import sys
from collections.abc import Sequence
from datetime import datetime

from voicewell.clock import Clock
from voicewell.renting.runpod import BenchJob, GpuState, NotVoicewells, RentedGpu, Refused, RunPod, Session

SET_UP = "Run scripts/set-up-accounts to save a working one."


async def gpus_command(arguments: Sequence[str], runpod: RunPod, clock: Clock) -> str:
    """What scripts/gpus prints, given its words after the command's name. Stops, naming the key, when RunPod refuses
    it."""
    parser = argparse.ArgumentParser(prog="scripts/gpus", description="The GPUs rented on the RunPod account.")
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    subcommands.add_parser("list", help="every GPU rented on the account, and whom it is for")
    log = subcommands.add_parser("log", help="one GPU's live Runpod log, its System log and its Container log")
    log.add_argument("gpu", help="the GPU's id, as list shows it")
    end = subcommands.add_parser("end", help="end one GPU, so it is billed no more; never a live session's")
    end.add_argument("gpu", help="the GPU's id, as list shows it")
    words = parser.parse_args(arguments)
    try:
        # Each subcommand is one branch here.
        match words.subcommand:
            case "list":
                return _listed(await runpod.rented(), clock.now())
            case "log":
                return await runpod.log(words.gpu) or (
                    f"RunPod gave no log of {words.gpu}: no GPU of that name is rented now, or RunPod couldn't give "
                    "it.\n"
                )
            case "end":
                return await _ended(words.gpu, runpod)
            case unknown:
                # argparse has already refused any other.
                raise AssertionError(unknown)
    except Refused as refused:
        sys.exit(f"RunPod refused the RunPod key saved in the Mac's Keychain ({refused}). {SET_UP}")


def _listed(rented: list[RentedGpu], now: datetime) -> str:
    if not rented:
        return "Nothing is rented on the RunPod account.\n"
    lines = []
    for gpu in sorted(rented, key=lambda gpu: gpu.rented_at):
        minutes = int((now - gpu.rented_at).total_seconds()) // 60
        lines.append(
            f"{gpu.gpu}: for {_whom(gpu.rented_for)}, {gpu.state}, on an {gpu.card.name} at "
            f"${gpu.card.dollars_per_hour:.2f} an hour, for {minutes // 60} h {minutes % 60:02d} min.\n"
        )
    return "".join(lines)


async def _ended(gpu: str, runpod: RunPod) -> str:
    rented = next((rented for rented in await runpod.rented() if rented.gpu == gpu), None)
    if rented is None:
        return f"{gpu} was already gone.\n"
    # Deliberately no override: ending a live session also means its Ending and the Host's Credits (ADR 132). A
    # stopped one, such as one RunPod's scheduled stop stopped, is no longer live (spec #684).
    if isinstance(rented.rented_for, Session) and rented.state is not GpuState.STOPPED:
        sys.exit(
            f"{gpu} is a session's GPU, so it is left running. Only the Front desk ends a session's GPU, because "
            "ending a session also means its Ending and the Host's Credits (ADR 132)."
        )
    await runpod.end(gpu)
    return f"{gpu} is ended, and billed no more.\n"


def _whom(rented_for: Session | BenchJob | NotVoicewells) -> str:
    match rented_for:
        case Session():
            return "a session"
        # A Bench run's GPU rented before Bench jobs had names.
        case BenchJob(""):
            return "a Bench run"
        case BenchJob(name):
            return f"the Bench job {name}"
        case NotVoicewells():
            return "nothing of Voicewell's"
