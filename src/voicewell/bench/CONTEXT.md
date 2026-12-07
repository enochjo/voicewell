# The Bench

Where you are: the Bench, which scores this checkout's code on Test clips. Run by hand on the Mac, never part of the
checks. Each folder is named for the thing it handles (ADR 156); its `CONTEXT.md` says what it does and how it is
checked.

## You want, run, go to

The Bench's commands, in the order they run:

| You want to | Run | Go to |
| --- | --- | --- |
| 1. make a new Test clip set from the Source meetings, and print its fingerprint | `scripts/bench remake` | `clip_set/` |
| 2. remake the hearings a Quick look lacks: sends the order to RunPod and finishes; the GPU does the work later and RunPod emails you | `scripts/bench remake-hearings` | `hearings/` (the rented GPU's part: `job.sh`, then `hear.py`) |
| 3. score your change: a Quick look, the first 3 Test clips of each Scenario, about 6 minutes | `scripts/bench` | `scoring/` |
| 3. score translation: the Typical table's 3 Test clips read in Korean, translated live by Claude Haiku, about 7 minutes; needs the internet and the Anthropic key | `scripts/bench --translate` | `scoring/` |
| 4. read or change the Results file and its summary | none; `scripts/bench` writes them | `report/` |
| change a Scenario or the Test clip set | none | `clip_set/` |
| change replaying or translating | none | `hearings/` |
| change a setting or key, the Mac's take-turns lock, or the checkout | none | `settings.py`, `mac.py`, `checkout.py` |

`--candidate NAME`, given to `scripts/bench remake-hearings` or `scripts/bench`, remakes or plays one candidate build's
hearings instead of today's.

## The rules

- **One way down.** `report` → `scoring` → `hearings` → `clip_set` → the loose files (`settings.py`, `mac.py`,
  `checkout.py`, `command_line.py`, `stopped.py`). A folder never uses one above it.
- **Interfaces.** Each folder's `__init__.py` offers only what the others use; only the folder itself and the Bench's
  interface reach inside.
- **Outside services plug in at the edge.** Only a command (`run.py`) and the GPU's entry point (`hearings/hear.py`)
  plug in RunPod, the Home shelf, Claude, AMI's download site and the GPU's models. Everything else receives them, so a
  test hands in fakes at the same spot, through the Bench's one interface, `__init__.py`.

`scripts/check --fast` holds all three.

## Where the outputs go

Clips and hearings go to the Home shelf and the Mac's Bench folder, not an `output/` folder: they are gigabytes, shared
by every checkout. Remaking hearings keeps its status in RunPod's queue and the owner's email, not on disk: the GPU may
start hours later with the Mac off. Running `scripts/bench remake-hearings` again reads it back.
