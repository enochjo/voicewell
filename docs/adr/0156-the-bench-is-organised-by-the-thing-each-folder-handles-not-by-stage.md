# 156. The Bench is organised by the thing each folder handles, not by stage

**Changed by:** ADR 157, which keeps in `hearings/` only how a Test clip is read, as heard or translated, puts
Translation closeness and its reference translations in `scoring/`, and adds a sixth loose file, `from_settings.py`,
which builds adapters too.

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Absorbs:** ADR 154, except its four stage folders, its `_shared/` folder and its six import rules; ADR 154 had
absorbed ADR 150's wording of the Bench's seam and ADR 153's numbered steps. ADR 152, except its numbered stage folders;
ADR 152 had replaced ADR 142's Replaying (spec #582, #583).

The Bench's folders are named for what they hold: `clip_set/` the Test clip set and the Scenarios, `hearings/` Recorded
hearings with replaying, translating and remaking them, `scoring/` the Bench run and the Measures, `report/` the
Report: the Results file, the summary and the Watching file, where in the Bench folder each run keeps them, and the
newest run of a language, which Watching asks it for (spec #639). What every folder uses, the settings, the Mac, the checkout, the commands' parser and the
"can't go on" error, sits beside them in five files, each named for its job. ADR 155's four files for remaking hearings
stay in force, now in `hearings/`.

ADR 142's Replaying, which played and scored a Test clip and held remaking too, stays split: playing a clip back from its
Recorded hearing is `hearings/`, the Measures and scoring are `scoring/`. Translating stays beside replaying, as
remaking hearings replays through it too.

Kept from ADR 154:

- **Each command owns its `run.py`.** Its `main` reads the settings and plugs in outside services; one function holds
  the whole job with them handed in, and tests call that.
- **Outputs go to the Home shelf and the Mac's Bench folder,** not an `output/` folder: clips and hearings are
  gigabytes, shared by every checkout.

Three rules, held by `scripts/check`:

1. **One way down:** `report`, `scoring`, `hearings`, `clip_set`, then the loose files. Scoring's command hands its
   scores straight to the Report, so only it imports `report` from below.
2. **Interfaces:** each folder's `__init__.py` offers only what other folders use; only the folder itself and the
   Bench's interface reach inside. The commands (`run.py`, `hearings/hear.py`) are left out of the folders' interfaces,
   so only the Bench's interface starts them.
3. **Outside services plug in at the edge:** only a command and `hearings/hear.py` build adapters.

We chose this because `_shared/` held most of the Bench's code, every file in it was used by two or more stages, so no
file could move into one stage, and the owner couldn't tell which folder a change belonged in. Naming folders for what
they hold puts the Test clip set's making and its opening in one place, and the same for hearings. The order the
commands run in moved from the folder names into the map, which already listed them in order. Moving files changes no
behaviour, so the Bench's scores don't move.

## Considered options

- **Keep the stages, rename `_shared/`.** Rejected: the names get clearer but the split stays: changing a Scenario still
  meant leaving stage 1's folder.
- **Each shared thing lives with the stage that makes it** (the set in stage 1, hearings in stage 2). Rejected: the
  same code layout as this one, but with folder names that mislead: stage 1's folder would hold the Scenarios and Quick
  look that stage 3 plays.
- **Merge stages 2 and 3 around replaying.** Rejected: the Test clip set and the loose files are used by stage 1 too,
  so a shared folder would remain, and one folder would hold two commands.
- **A `common/` folder for the five loose files.** Rejected: a folder named for being shared becomes the drawer anything
  falls into.
