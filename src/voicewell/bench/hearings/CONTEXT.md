# Recorded hearings

A rented GPU has the hardware the speech models need, so it hears each Test clip once and saves what it heard; scoring
replays that on the Mac. `__init__.py` lists what the other folders may use.

- **Replaying** (`replaying.py`, `hearings_shelf.py`, `translating.py`): plays a clip back from its Recorded hearing on
  the Hearings shelf (the Home shelf), and reads it as heard or translated.
- **Remaking**: run `scripts/bench remake-hearings` when `scripts/bench` says hearings are missing.
  1. **Mac** (`run.py`): finds the missing hearings, asks RunPod for a GPU, and finishes. RunPod emails the owner when
     it starts.
  2. **GPU** (`job.sh`, then `hear.py`): hears each missing clip and saves it at once.
  3. **GPU** (`job.sh`): saves its log and deletes itself, when done or after `TIME`.

Settings are in `job.py`. Tests: `TestRemaking`, `TestRemakingHearings` in `tests/test_bench.py`; scoring's tests all
replay through here.
