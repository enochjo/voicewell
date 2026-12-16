# 140. The Bench: a tuning tool played on simulated tables

Superseded by [ADR 169](0169-the-bench-reads-labelled-moments-by-plan.md), and then by [ADR 178](0178-the-diarization-benchmark-is-a-fixed-2x2.md).

The Bench plays the whole live session over each Test clip and shows a scoreboard for each Scenario, with each limit marked passed or broken. To compare, an agent runs it before and after a change and reads the two results files; the proposer gives their judgment in the pull request, and the owner decides at merge. It replays Recorded hearings made on a RunPod GPU, so a change in score comes from the change in code.

Each Test clip is a full table whose conversation is dealt from real turns of AMI meetings into a simulated room, with each Phone hearing every sound at its own level, hiss and clock drift. The Typical table is an ordinary session; each other Scenario turns up one hard thing.

We chose this so each Scenario raises one factor at a time, the owner judges each trade-off, and the Bench stays small enough to follow.
