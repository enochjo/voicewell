# Stage 2: Hearings remaking

The only stage on a rented GPU: `scripts/bench remake-hearings`.

- **Reads:** the Test clip set, and which Recorded hearings are already on the Hearings shelf.
- **Does:** replays every clip a Quick look plays on the Mac to find the missing hearings, then rents one RunPod GPU (cheapest free Card at $2/hour or less) that hears them with the real models. Returns as soon as the GPU is rented. The GPU deletes itself when done, or an hour after it boots, whatever happens.
- **Writes:** Recorded hearings on the Hearings shelf, and the GPU's log in its remake folder on the Home shelf.
- **Checked by:** `tests/test_bench.py`, `TestRemakingHearings`, `TestRemaking`, `TestCandidateBuilds`, against a fake RunPod.

The two `.sh` files are what the GPU itself runs: `on_a_rented_gpu_at_boot.sh` at start-up, which runs `on_a_rented_gpu.sh`.
