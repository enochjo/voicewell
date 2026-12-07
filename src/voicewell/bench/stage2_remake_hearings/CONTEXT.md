# Stage 2: Hearings remaking

The only stage on a rented GPU: `scripts/bench remake-hearings`, from `run.py`. Split by which computer runs it: `run.py` on the Mac, `gpu/` on the rented GPU.

- **Reads:** the Test clip set; which Recorded hearings are already on the Hearings shelf; `job.py`'s four settings.
- **Does (on the Mac, `run.py`):** replays every clip a Quick look plays to find the missing hearings, then asks RunPod for one GPU, as `job.py` says: one request per Card it names, in order, each waiting in RunPod's own line, for as long as it says, when none is free, with the Mac off. It asks nothing while an earlier request still waits. It prints the request, secrets hidden, and returns as soon as RunPod accepts it. With nothing missing it rents nothing and says whether each build's Card keeps up. RunPod emails the owner when a GPU starts, fails, or a wait runs out, at the RunPod account's address saved as the Bench's `RUNPOD_NOTIFY_EMAIL` setting: that is how you hear back with the Mac off.
- **Does (on the GPU, `gpu/`):** the first GPU to start hearing cancels the other requests still waiting, so normally only one GPU runs; it hears the missing clips and deletes itself when done, or when the job's time limit runs out after it boots, whatever happens.
- **Writes:** Recorded hearings on the Hearings shelf; the code it sent and the GPU's log in its remake folder on the Home shelf.
- **Check:** `tests/test_bench.py`, `TestRemakingHearings`, `TestRemaking`, `TestCandidateBuilds`, against a fake RunPod. Live: run `scripts/bench remake-hearings` again; "nothing was rented" means every hearing is there.

`job.py` is the job file, like an `sbatch` script's settings: name, time limit, Cards, how long to wait. Stage 2's settings live there and nowhere else. `run.py` holds the command (`main`, which plugs in RunPod and the Home shelf) and `remake_hearings`, the whole Mac half with them handed in, which the tests call.
