# 152. The Bench is laid out in numbered stage folders

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Replaces:** ADR 142's Replaying, the part of the Bench that played and scored a Test clip and held remaking too (spec #582, #583; decided on the map #570 in #575, #576 and #577).

The Bench's code is laid out as one folder per Bench stage, numbered in the order its work flows:

- `stage1_remake_test_clips`: Test clip set remaking, `scripts/bench remake`.
- `stage2_remake_hearings`: Hearings remaking, `scripts/bench remake-hearings`, with both shell scripts the rented GPU runs.
- `stage3_bench_run`: the Bench run, `scripts/bench`: playing here, the Measures and scoring.
- `stage4_report`: the Report, the Results file and the summary. It has no command; the Bench run writes it.

The rest of the Bench's layout, what the stages share, where each command lives, each folder's contract and the import rules, is set by ADR 154.

We chose this because the owner couldn't tell from the folders which part makes the Test clip set, which remakes Recorded hearings on a rented GPU, which plays and scores a run, and which writes the Results file: most of it sat in `replaying/`, and stage 2's and stage 3's code shared a file.

## Considered options

- **Translation split between `replay/` and stage 3.** Deferred: stage 2 replays through it too, so splitting it is a code change, not a move.
- **Folder names without "remake" for stage 1 (`stage1_test_clips`).** Rejected: too easily confused with `test_clip_set/`.
