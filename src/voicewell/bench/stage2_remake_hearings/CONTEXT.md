# Stage 2: Hearings remaking

The only stage on a rented GPU: `scripts/bench remake-hearings`. It sends an order to RunPod and finishes; the GPU does the work later, with your Mac off, and RunPod emails you when it starts, fails, or gives up waiting. Run it again any time: it only ever asks for what is still missing.

`run.py` runs on the Mac, `gpu/` on the rented GPU. `job.py` holds the settings, like an `sbatch` script: name, time limit, which GPU types (Cards), first choice first, and how long to wait in line.

## The Mac's steps (`remake_hearings` in `run.py`)

1. Find the Test clips a Quick look plays with no Recorded hearing heard as this code hears: missing, or made by older code.
2. None missing: say so, rent nothing, stop.
3. Ask RunPod for one GPU: one request per Card in `job.py`, in order, each waiting in RunPod's line until `WAIT` runs out. If a Card is free at once, the later ones aren't asked for. RunPod refusing stops here with nothing kept.
4. Upload the code the GPU will run to this Hearings remaking's folder on the Home shelf. (It is read before step 3, so code that can't be read stops before anything is asked.)
5. Print what was sent, secrets hidden.

## The GPU's steps (`gpu/`, see its CONTEXT.md)

1. Cancel this job's other requests still waiting in line, so only one GPU runs.
2. Hear each missing clip and keep its Recorded hearing at once, so a GPU that stops early loses nothing it finished.
3. Delete itself when done, or `TIME` after it starts, whatever happens.

## Contract

- **Reads:** the Test clip set; the Recorded hearings already on the Hearings shelf; `job.py`.
- **Writes:** Recorded hearings on the Hearings shelf; the code it sent and the GPU's log in its remake folder on the Home shelf.
- **Options:** `--candidate NAME` remakes one candidate build's hearings instead of today's.
- **Check:** `tests/test_bench.py`, `TestRemakingHearings`, `TestRemaking`, `TestCandidateBuilds`, against a fake RunPod. Live: run `scripts/bench remake-hearings` again; "nothing was rented" means every hearing is there.
