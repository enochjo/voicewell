# A remake's rented GPU

Everything the rented GPU runs, and nothing the Mac runs, read in the order it runs: `boot.sh`, then `work.sh`, then `hear.py`.

- **Reads:** from its environment, the order (which Test clips, which candidate builds, which Card) and the secrets the Mac sent; from the remake's folder on the Home shelf, the code the Mac packed.
- **Does:**
  - `boot.sh`, RunPod's start-up command: arms a timer that deletes the GPU once the job's time limit runs out, checks it can reach its own delete, fetches the code, runs `work.sh`, then keeps its log and deletes the GPU, however the work ended.
  - `work.sh`: installs uv and the libraries, then runs `hear.py`; stops at its first error.
  - `hear.py`: `main` plugs in RunPod with the GPU's own key and the GPU's models, one speech model at a time; `hear_on_this_gpu` cancels the job's other requests still waiting in line, then hears each clip and keeps its Recorded hearing at once. `on_a_rented_gpu` stands in for the GPU in tests.
- **Writes:** each Recorded hearing on the Hearings shelf as soon as it is heard; `gpu.log` in the remake's folder.
- **Check:** `tests/test_bench.py` runs `boot.sh` as RunPod would with `curl`, `setsid` and `sleep` faked, checks every file it runs is where it runs it from, and stands in for the GPU with the Listener's fake.

**Why two shell scripts, not one.** `boot.sh` must never stop early, so the GPU always deletes itself; it is sent with the request, before any code is on the GPU. `work.sh` stops at its first error and arrives inside the code. Merged, an early error could skip the delete and leave a GPU billing.
