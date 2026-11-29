# 72. The Bench keeps main's scores, gives a quick look while working, and every pull request shows a Bench run

**Status:** Today's approach, open to change by a new ADR (ADR 61). It supersedes ADR 22's rejection of keeping main's scores between runs, and adds to ADR 22 that every pull request shows a Bench run.

Every Bench run keeps each side's scores in its results file, labelled by the contents of every code file the replay loaded, the library versions and the Test clip set's fingerprint. A later run shows a kept side as Main's kept scores when its label matches main now, and plays main only when none matches; a merged branch so hands its scores to main. When the branch's label matches too, the Bench says "nothing the Bench plays changed" within seconds and stops. ADR 22 dropped keeping main's scores because several-Phone scores wobbled from run to run; replays from Recorded hearings are now identical to the last digit, so that reason is gone.

Playing a Test clip from its Recorded hearing and scoring it lives in Replaying, a module inside the Bench. Asked for a side's scores on some Test clips, it reuses a kept side or plays them, waits its turn on the Mac, and labels what it played. It never imports Renting or any adapter, so the files it loads are only those that can move a score, and the label is exact with no hand-kept list. One full Bench run plays at a time and the rest wait, first come first served; quick looks take turns in a lane of their own and never wait behind a full run. Two full runs side by side push the 8 GB Mac into swap, and both finish later than if they took turns.

While trying ideas, an agent takes a Quick look: the first Test clip of each Scenario, the same six every time, against Main's kept scores or main's same six, in about a minute. It shows how many of the six got better and never marks a Real move, because six clips cannot reach the 95% confidence a Real move needs (ADR 66). It opens and closes with "a hint, not a verdict", its scores are never kept as main's, and it stops rather than rent a GPU when a Recorded hearing is stale.

Every pull request shows the summary of a Bench run on its final code, with its author's judgment of the trade beneath it (ADR 22), and never a Quick look's numbers. Still nothing passes or fails: the owner judges at merge.

We chose this because a branch run spent about 12 minutes on the Mac, half of it replaying main's unchanged code, and nothing gave an answer while working. With main's scores kept, a run takes about 7 minutes, and a Quick look about one (`docs/research/the-bench-on-the-macs-cores.md`, #113). No scoreboard stands behind this change: it moves no score, by construction.

## Considered options

- **Only full Bench runs, with no few-clip mode** (owner, #105). Replaced: even at about 7 minutes a run is too slow, and takes too much of the shared Mac's memory, for trying ideas; a Quick look is labelled a hint and never judges a merge.
- **Keying kept scores by main's commit.** Rejected: every docs merge would cost a replay.
- **A hand-kept list of the folders that can move a score.** Rejected: bookkeeping that goes stale, and one miss merges a score-moving change with no scoreboard.
- **Replaying as a twelfth module beside the Bench (ADR 51).** Rejected: the Bench is its only user and its tests enter through the Bench (ADR 70), so it hides as well behind the Bench's outside.
- **Two full runs side by side, or a fifth clip player.** Rejected: swap on the 8 GB Mac; a fifth player saves about 35 seconds.
- **Renting a machine to replay faster.** Rejected for now: keeping main's scores makes it unnecessary.

## Consequences

- Old results stay where they are, so returning to old code reuses its scores; nothing is cleaned up.
- A run that names a Card ignores kept scores and keeps none.
- Code edited during a run is caught when it ends: its scores are shown but not kept.
- A Recorded hearing that is kept but refuses to replay is found only by playing, so its run gives its turn up while GPUs remake it and waits for another to play it again: other runs never wait on a remake, at the cost of that run's turn not being one for the whole run.
- Whether the Quick look's six clips point the same way as a full run is unchecked until about ten tuning pull requests have kept both sides (#121).
