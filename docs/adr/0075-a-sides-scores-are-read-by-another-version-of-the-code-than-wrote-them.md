# 75. A side's scores are read by another version of the code than wrote them

**Status:** Today's approach, open to change by a new ADR (ADR 61). It adds to ADR 72 how a side's scores are read once a label holds, and to ADR 66 what a Real move is judged on when main can't supply a measure. ADR 72's labels, which decide when Main's kept scores are reused, are unchanged.

A Bench run on a branch plays main's side with main's code in main's checkout, which hands its scores back as written text for the branch's code to read. Main's kept scores are read, before every run, from the results file of every past run on the Mac, which are never cleaned up (ADR 72). In both, the code reading the scores is often not the code that wrote them: a branch that adds a measure reads main's answer from code that doesn't have it yet, and a later run reads results files written by older code, or by a branch never merged.

So a side's scores are read by measure name, by one owner in Replaying that both writes and reads them:

- A measure the reading code knows and the written scores lack is **not measured**. A Test clip's result says which of its measures weren't measured. Main's column shows "—" for it, the summary adds one line saying which measures main doesn't measure yet, such as "main doesn't measure greedy tcORC-WER yet; its column shows —", and the results file holds it as null on main's side, with the measures listed. Every measure both sides have is compared and judged as before.
- If a measure main doesn't have decides a Real move (the headline or speed, ADR 66), the summary says no Real move can be judged on it until it is on main; the other is judged as usual.
- A measure the written scores have and the reading code doesn't know is left out.
- A past results file that can't be read at all, as text that isn't valid or lacks the structure a results file must have (its clips, its label, its Scenarios), is skipped when looking for Main's kept scores, as if it held none. A missing measure doesn't make it unreadable. A live answer from main's side that can't be read stays a Bench bug and stops the run.
- A mismatch never replays or rents anything: the run carries on and raises a flag.
- No version stamp is written. Reading by name is enough, and a stamp would only say what the names already show.

We chose this because the reading expected exactly the measures the reading code knew. The next change to add, rename or drop a measure, as ADR 71 added greedy tcORC-WER, would have crashed every branch's Bench run until it reached main, and every later run on any branch, since some old results file would lack it. The Bench's tests didn't see it: their stand-in for a side passed its scores across directly, never through the written hand-off a real run uses. Now it hands them through that hand-off too, and can stand in for main's code lacking a measure or having one the branch doesn't know.

ADR 42's assumption, that a written message is never read by an older or newer version of the code, holds for the Front desk's asks of the Session app, where a deploy waits until no session is live. It does not hold for the Bench, where both versions run side by side on every branch run and old results files stay.

## Considered options

- **Reading strictly, as before.** Rejected: a measure added on a branch can't be judged by the Bench run its pull request must show (ADR 72) until it is on main.
- **Playing main again, or renting, when its scores lack a measure.** Rejected: main's code still can't measure what it doesn't have, so a replay costs time and gives the same gap.
- **A version stamp on every answer and results file.** Rejected: it says no more than the measure names, and every reader would still need a rule for each older version.
- **Cleaning up old results files when the measures change.** Rejected: it throws away Main's kept scores that still hold, so main replays where its code hasn't changed (ADR 72).

## Consequences

- A branch that adds a measure gets a full Bench run, with "—" on main's side for the new measure until it is merged.
- A side whose scores lack a measure is still kept by its label; a later run reusing it shows the same "—".
- How a side's scores are written down is changed in one place, and whoever changes it keeps older and newer versions able to read each other.
