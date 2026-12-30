import os
import signal
import sys


def main() -> None:
    signal.signal(signal.SIGINT, _stops_at_once)
    from voicewell.own_machine.main import main as run

    run()


def _stops_at_once(_signal: int, _frame: object) -> None:
    os.write(sys.stdout.fileno(), b"\nStopped before Voicewell was on. Run scripts/run-at-home to go on from here.\n")
    os._exit(128 + signal.SIGINT)
