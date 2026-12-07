# The Bench

Where you are: the Bench, which scores this checkout's code on Test clips. Run by hand on the Mac, never part of the
checks. This file only routes; each folder's `CONTEXT.md` says what it reads, does, writes and how it is checked.

## You want, run, go to

The Bench's commands, in the order its stages run:

| You want to | Run | Go to |
| --- | --- | --- |
| 1. make a new Test clip set from the Source meetings, and print its fingerprint | `scripts/bench remake` | `stage1_remake_test_clips/` |
| 2. remake the hearings a Quick look lacks, on a GPU queued in RunPod's line; returns at once, and with none lacking says whether each build's Card keeps up | `scripts/bench remake-hearings` | `stage2_remake_hearings/` (the rented GPU's part: `gpu/`) |
| 3. score your change: a Quick look, the first 3 Test clips of each Scenario, about 6 minutes | `scripts/bench` | `stage3_bench_run/` |
| 3. score translation: the Typical table's 3 Test clips read in Korean, translated live by Claude Haiku, about 7 minutes; needs the internet and the Anthropic key | `scripts/bench --translate` | `stage3_bench_run/` |
| 4. read or change the Results file and its summary | none; stage 3's run writes them | `stage4_report/` |
| change a Scenario, the Test clip set, a setting or key, or replay | none | `_shared/` |

`--candidate NAME`, given to stage 2's or stage 3's command, plays or remakes a candidate build's hearings instead of
today's; `remake-hearings` takes several, heard on one GPU in the order the candidates are listed below.

## The one rule

Only a stage's command module (`run.py`) and the GPU's entry point (`stage2_remake_hearings/gpu/hear.py`) plug in
outside services: RunPod, the Home shelf, Claude, AMI's download site, the GPU's models. Everything else receives them,
so a test hands in fakes at the same spot, through the Bench's one interface, `__init__.py`.

## ICM rules broken on purpose

- Folders are `stageN_`, not `0N_`: Python can't import a name starting with a digit.
- Outputs go to the Home shelf and the Mac's Bench folder, not an `output/` folder: clips and hearings are gigabytes,
  shared by every checkout. Each contract names the exact place.
- Stage 3 hands stage 4 its scores in memory, not through a file: a file between them would rewrite both stages.
- Stage 2's status lives in RunPod's queue and the owner's email, not on disk: the GPU may start hours later with the
  Mac off. Running `scripts/bench remake-hearings` again reads it back.
