# 155. Stage 2 is one flat folder, and the GPU runs one script

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Replaced in part by ADR 161:** `job.py`'s one Card, `CARD`, and RunPod's line it waited in. A remake now rents at once, through Renting, on the Card the Card picker chooses.

**Changed by spec #684:** the GPU's own delete timer and its own delete are gone, and so is `job.py`. RunPod stops every GPU at Renting's longest run (ADR 161), and deletes a remake's GPU as soon as `job.sh` ends, as it rents the GPU to do. The job's name, a label rather than a setting, moved to `run.py`, which rents the GPU.

**Replaces:** the two Cards of an ADR since absorbed into ADR 161, their one request each and the GPU cancelling the other; ADR 154's `gpu/` folder, its two GPU shell scripts and its rejection of merging them; ADR 144's step 2, the GPU checking it can reach its own delete before working.

Stage 2 is one flat folder of three files: `run.py` (the Mac, which rents the GPU under the job's name), `job.sh` (everything the rented GPU runs) and `hear.py` (the hearing `job.sh` runs). `job.sh` opens with `main`, the two steps in the order they run: 1. fetch the code, install and hear, 2. save the log and end. Each step is a function below it, then the helpers. Step 2 is set to run however the script ends, so a failure or a stop in step 1 still reaches it. Once the script ends, RunPod deletes the GPU (spec #684). (Until spec #684, a third step came first, starting the GPU's own delete timer, step 2 also deleted the GPU and then slept forever, and a fourth file, `job.py`, held the job's name and time limit.)

Step 1 stops at its first error while the rest of the script must never stop early, so step 1 runs as its own process inside `job.sh`: an error ends the work, never the keeping of the log. That is what the second script was for, kept without the second file.

One request rents one GPU, so nothing cancels another, in the GPU or in the RunPod port.

The check before working is gone. A GPU that can't reach its own delete can't delete itself afterwards either, so the check saved no money; it also only asked about the GPU rather than trying a delete, and the retried delete already wrote every failure to the GPU's log. Since spec #684 the GPU no longer deletes itself at all, so there is nothing to check.

We chose this because the owner couldn't follow stage 2: what the GPU runs sat in two scripts a folder down, the most important one was the hardest to find, and keeping a second Card's request from starting a second GPU took code in three places.

## Considered options

- **Settings at the top of `job.sh`,** as a SLURM job script has them. Tried and rejected: the Mac's Python can't import a bash script, so it needed a reader for the settings, about 20 lines and a test, to save one file.
- **Keeping the check before working.** Rejected, for the reasons above.

## Consequences

- The steps' details live once, beside their code, in `run.py`'s and `job.sh`'s comments.
- Tests stand in for a rented GPU by calling `record_hearings` with a fake RunPod's environment, in the test file; `on_a_rented_gpu`, the stand-in `hear.py` held for them, is gone.
- `job.sh` is sent whole with every request; it stays far under RunPod's 100 KB limit.
