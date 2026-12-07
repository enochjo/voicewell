# 155. Stage 2 is one flat folder, and the GPU runs one script

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Replaces:** ADR 153's two Cards, their one request each and the GPU cancelling the other; ADR 154's `gpu/` folder, its two GPU shell scripts and its rejection of merging them; ADR 144's step 2, the GPU checking it can reach its own delete before working.

Stage 2 is one flat folder of four files: `job.py` (ADR 153's settings, with one Card), `run.py` (the Mac), `job.sh` (everything the rented GPU runs) and `hear.py` (the hearing `job.sh` runs). `job.sh` opens with `main`, the three steps in the order they run: 1. start the delete timer, 2. fetch the code, install and hear, 3. save the log and delete the GPU. Each step is a function below it, then the helpers. Step 3 is also set to run however the script ends, so a failure or a stop in step 2 still reaches it.

Step 2 stops at its first error while the rest of the script must never stop early, so step 2 runs as its own process inside `job.sh`: an error ends the work, never the delete. That is what the second script was for, kept without the second file.

`job.py` names one Card, the RTX A5000, as `CARD`. RunPod's line takes one Card per request and has no "cancel the others once one starts", so two Cards meant two requests and the GPU that started cancelling the other, with a second GPU possible if that cancel failed. One Card is one request, and the cancelling is gone, in the GPU and in the RunPod port alike. The cost: when the A5000 stays sold out for `WAIT`, the request runs out and nothing is rented; the owner then changes `CARD` or runs the command again.

The check before working is gone. A GPU that can't reach its own delete can't delete itself afterwards either, so the check saved no money; it also only asked about the GPU rather than trying a delete, and the retried delete already writes every failure to the GPU's log.

We chose this because the owner couldn't follow stage 2: what the GPU runs sat in two scripts a folder down, the most important one was the hardest to find, and keeping a second Card's request from starting a second GPU took code in three places.

## Considered options

- **Settings at the top of `job.sh`,** as a SLURM job script has them. Tried and rejected: the Mac's Python can't import a bash script, so it needed a reader for the settings, about 20 lines and a test, to save one file.
- **Two Cards, the GPU cancelling the other's request,** as ADR 153 had. Rejected: it waits less when a Card is sold out, but needs the cancel and leaves a second GPU possible.
- **Keeping the check before working.** Rejected, for the reasons above.

## Consequences

- Stage 2's `CONTEXT.md` is three steps and drops ADR 154's Reads, Does, Writes and Check headings: the steps' details live once, beside their code, in `run.py`'s and `job.sh`'s comments.
- Tests stand in for a rented GPU by calling `record_hearings` with a fake RunPod's environment, in the test file; `on_a_rented_gpu`, the stand-in `hear.py` held for them, is gone.
- `job.sh` is sent whole with every request; it stays far under RunPod's 100 KB limit.
