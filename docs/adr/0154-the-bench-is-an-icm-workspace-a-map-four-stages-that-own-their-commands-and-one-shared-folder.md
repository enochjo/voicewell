# 154. The Bench is an ICM workspace: a map, four stages that own their commands, and one shared folder

**Changed by:** ADR 155, which flattened stage 2 into `job.py`, `run.py`, `job.sh` and `hear.py`, merging the two GPU scripts.

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Absorbs:** ADR 152's layout around its four stage folders: its two base folders, the commands, start-up, run record, checkout and settings on top, its `README.md` contracts and its three import rules. ADR 150's wording of the Bench's seam where it said the Bench's interface offers "its command". ADR 153's numbered steps in the job file. (Spec #591, #592 to #596; decided in a grilling session and the prototype on branch `worktree-prototype-bench-icm-layout`.)

The Bench's code is laid out as an ICM workspace, where the folders are the map an agent or the owner follows:

```
bench/
  CONTEXT.md                 the map: "you want X → run this → go to this folder", and the ICM rules broken on purpose
  stage1_remake_test_clips/  run.py (scripts/bench remake); composing unchanged
  stage2_remake_hearings/    run.py (scripts/bench remake-hearings, the Mac's half); job.py (NAME, TIME, CARDS, WAIT only)
    gpu/                     boot.sh, work.sh, hear.py: everything the rented GPU runs, in the order it runs
  stage3_bench_run/          run.py (scripts/bench); scoring unchanged
  stage4_report/             no command; stage 3 hands it the scores
  _shared/                   settings, checkout, stopped, mac, command_line, test_clip_set/, replay/
```

- **The map.** `bench/CONTEXT.md` only routes: for each job, the command and the folder. `scripts/bench --help` prints its `## You want, run, go to` section, found by its heading, by `_shared/command_line.py`, which also holds the commands' shared parser, so the commands are listed in one place and the help block in code is gone.
- **Each Bench stage owns its command.** Its `run.py` has `main`, which reads the settings and plugs in outside services (it builds its own Home shelf and checkout), and one function holding the whole stage with them handed in: `remake_test_clips`, `remake_hearings`, `bench_run`. Tests call the last two through the Bench's interface; stage 1 is tested through `compose` and `keep_test_clip_set`, as its whole-stage function only adds reading the Source meetings from AMI's download site. The top-level commands module and the start-up are gone; stage 2's start-up, `remade_here` and the Mac's half of `remaking` became stage 2's `run.py`.
- **The GPU folder.** Stage 2's `gpu/` holds the GPU's entry point `hear.py` beside its two shell scripts, named for their jobs: `boot.sh`, the boot-safety wrapper RunPod runs (formerly `on_a_rented_gpu_at_boot.sh`), and `work.sh`, install-and-work (formerly `on_a_rented_gpu.sh`). The printed request names the boot script `gpu/boot.sh`. The test stand-in for a rented GPU keeps its name, `on_a_rented_gpu`.
- **One shared folder.** Everything more than one stage uses sits in `_shared/`, under the stages: every setting and key in `settings.py`, which no longer builds adapters (`HomeShelfSettings.shelf()` went); the "can't go on" error in `stopped.py` (the run record left the code); the Mac, its take-turns lock and `folder_named` and `when_said` (moved from stage 4) in `mac.py`; `quick_look` beside the Scenarios, and saving and opening a set in `test_clip_set/storage.py`, both under `test_clip_set/`; `replay/` keeps replay, the Hearings shelf and translating.
- **Contracts named `CONTEXT.md`.** Every stage and shared folder opens with one: Reads, Does, Writes, Check. Each folder's code comment is one line pointing to it.

Six import rules hold it:

1. **Only the startups and the Bench's plugging-in build adapters:** of the Bench, each stage's `run.py` and `gpu/hear.py`.
2. **The Bench's stages run in order:** stage 4, then stage 3, then `stage1 | stage2`, then `_shared`, every layer required, so a stage folder renamed or removed fails the check. Stage 4 reads what stage 3 scores; only stage 3's `run.py`, which hands stage 4 the scores, imports stage 4.
3. **Stage 4 never runs stage 3:** stage 4 never imports stage 3's `run.py`, which the layers alone would allow.
4. **Playing and reporting never remake:** stages 3 and 4 never import stages 1 or 2, which the layers alone would allow.
5. **Stage 1 composes without knowing how a set is played:** stage 1 never imports `replay`, directly or through anything it imports.
6. **A Test clip set knows nothing of Replay:** `_shared/test_clip_set/` never imports `_shared/replay/`; playing a clip takes any reading with the shape Replay's has.

**ICM rules broken on purpose,** also in the map so nobody "fixes" them:

- Folders are `stageN_`, not `0N_`: Python can't import a name starting with a digit.
- Outputs go to the Home shelf and the Mac's Bench folder, not an `output/` folder: clips and hearings are gigabytes, shared by every checkout.
- Stage 3 hands stage 4 its scores in memory.
- Stage 2's status lives in RunPod's queue and the owner's email, not on disk.

We chose this because the owner couldn't follow the Bench: its commands sat in one file far from the stages they ran, beside an entry point only the GPU runs; following `scripts/bench remake-hearings` jumped between areas six times; settings lived in two places; and the GPU's two scripts differed in name by `_at_boot` alone. ADR 152 kept the commands together so outside services were plugged in from one place; four command modules each plugging in their own, held by rule 1, turned out clearer than one module far from what it runs.

## Considered options

- **One `README.md` per folder,** as ADR 152 had. Rejected: ICM's contract file is `CONTEXT.md`, and an agent looks for it by that name.
- **Stage 3 writing a file for stage 4 to read.** Rejected: it would rewrite both stages for no reader; the scores pass in memory.
- **Keeping the commands in one top-level module.** Rejected: it kept the commands far from their stages and made the top level a mix of entry points.
- **Merging the two GPU shell scripts.** Rejected: `boot.sh` must never stop early so the GPU always deletes itself, while `work.sh` stops at its first error; merged, an early error could skip the delete.

## Consequences

- Each new outside service a stage needs is plugged in by that stage's `run.py`, so a test hands in fakes at the same spot.
- Nothing checks that every folder has a `CONTEXT.md`.
- The ICM rules broken on purpose live in the map, not here alone, so a change to one updates the map.
