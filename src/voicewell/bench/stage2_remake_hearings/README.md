# Stage 2: Hearings remaking

The only stage on a rented GPU: `scripts/bench remake-hearings`.

- **Reads:** the Test clip set, and which Recorded hearings are already on the Hearings shelf.
- **Does:** replays every clip a Quick look plays on the Mac to find the missing hearings, then asks RunPod for one GPU, as `job.py` says: one request per Card it names, in order, each waiting in RunPod's own line, for as long as it says, when none is free, with the Mac off. The first GPU to start hearing cancels the other requests still waiting, so normally only one GPU runs. It prints the request, secrets hidden, and returns as soon as RunPod accepts it. RunPod emails the owner when a GPU starts, fails, or a wait runs out, at the RunPod account's address saved as the Bench's `RUNPOD_NOTIFY_EMAIL` setting: that is how you hear back with the Mac off. The GPU deletes itself when done, or when the job's time limit in `job.py` runs out after it boots, whatever happens.
- **Writes:** Recorded hearings on the Hearings shelf, and the GPU's log in its remake folder on the Home shelf.
- **Checked by:** `tests/test_bench.py`, `TestRemakingHearings`, `TestRemaking`, `TestCandidateBuilds`, against a fake RunPod.

`job.py` is the job file, like an `sbatch` script: its four settings on top (name, time limit, Cards, how long to wait), with their values, then the steps that turn them into RunPod's request. Stage 2's settings live there and nowhere else.

The two `.sh` files are what the GPU itself runs: `on_a_rented_gpu_at_boot.sh` at start-up, which runs `on_a_rented_gpu.sh`.
