# 152. The Bench is laid out in numbered stage folders over two base folders

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Replaces:** ADR 142's Replaying, the part of the Bench that played and scored a Test clip and held remaking too (spec #582, #583; decided on the map #570 in #575, #576 and #577).

The Bench's code is laid out as one folder per Bench stage, numbered in the order its work flows:

- `stage1_remake_test_clips`: Test clip set remaking, `scripts/bench remake`.
- `stage2_remake_hearings`: Hearings remaking, `scripts/bench remake-hearings`, with both shell scripts the rented GPU runs.
- `stage3_bench_run`: the Bench run, `scripts/bench`: playing here, the Measures and scoring.
- `stage4_report`: the Report, the Results file and the summary. It has no command; the Bench run writes it.

They sit over two base folders, named for what they hold rather than one `shared/`, which would say nothing and gather anything:

- `test_clip_set/`: what a Test clip set is made of, and the Scenarios. It uses nothing else of the Bench.
- `replay/`: keeping, opening and playing a set, the Hearings shelf, the replay engine, translation, and taking turns. It uses `test_clip_set/` and never the reverse.

The commands, the start-up, the run record, checkout and settings stay on top, beside the front door the tests use (ADR 150). Every command sits in one module, the only place besides the settings that plugs in outside services (RunPod, Tigris, the translators). The start-up runs stage 2, or stage 3 then stage 4, so stages 3 and 4 never need each other. The command names don't change; `scripts/bench --help` lists them in stage order with their numbers.

Each folder opens with a `README.md` saying what it reads, does, writes and is checked by, with no "Uses:" line, since the import rules already say it and can't drift. Each folder's code comment is one line, so the two can't disagree.

Three import rules hold the layout:

1. **The Bench's stages run in order:** one layers rule, from the top: the commands, the start-up, stage 4, stages 1 to 3 side by side so none uses another, `replay`, `test_clip_set`, then the run record, checkout and settings. Every layer is required, so a stage folder renamed or removed fails the check.
2. **Stage 1 composes without knowing how a set is played:** stage 1 never uses `replay`.
3. **Only the startups and the Bench's plugging-in build adapters:** of the Bench, only the commands and the settings may.

We chose this because the owner couldn't tell from the folders which part makes the Test clip set, which remakes Recorded hearings on a rented GPU, which plays and scores a run, and which writes the Results file: most of it sat in `replaying/`, and stage 2's and stage 3's code shared a file.

## Considered options

- **One `shared/` base folder.** Rejected: its name says nothing about what's in it.
- **Each stage's command inside its own folder.** Rejected: outside services would be plugged in from four places, and stage 3 writing stage 4's Results file would make each need the other.
- **Translation split between `replay/` and stage 3.** Deferred: stage 2 replays through it too, so splitting it is a code change, not a move.
- **Folder names without "remake" for stage 1 (`stage1_test_clips`).** Rejected: too easily confused with `test_clip_set/`.

## Consequences

- The layers allow stage 4 to use stages 1 and 2. It doesn't today.
- Nothing checks that every folder has a `README.md`.
