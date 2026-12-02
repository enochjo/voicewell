# 74. The journeys are skipped when only the Bench and documents change

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 73: the Full checks on a pull request leave out the journeys, and the install of their browser engines, when it changes only the Bench and documents. ADR 73's must-pass rule, which is fixed by the owner, is unchanged. ADR 52's journeys in Safari's engine and Android's Chrome are unchanged whenever the journeys run. ADR 82 amends where its rules are written: in `scripts/what-changed`, which also says what a document is. The rest stands. ADR 91 supersedes it whole: the journeys are removed, so nothing is skipped for the Bench.

A pull request that changes only the Bench (its code, its tests and `scripts/bench`) and documents runs the Full checks without the journeys, and skips installing their two browser engines and their Linux system packages. Every other pull request runs them as before, including one that touches a new folder or the shared library lists. Agents on the Mac follow the same rule before ending a ticket. It is written once, in `scripts/journeys-unaffected`, which builds on `scripts/only-documents` for what a document is.

The Bench can't affect the journeys: the layers check, one of the Fast checks, keeps everything a journey runs, the Front desk, the Session app and all they use, from importing it. A Bench-only change that breaks that rule fails the layers check first.

We chose this because installing the browser engines took 36 to 71 seconds of a run of about 5½ minutes, while the one journey itself took about 10 seconds, and most pull requests while the Phone page is set aside are Bench tuning (91 Bench files changed from mid-October to the end of November, against 19 for the Phone page). The saving is about a minute on each such pull request, not on the rest.

## Considered options

- **Every pull request runs the journeys, as before.** Rejected: a minute of installing on every Bench-only pull request, for a check the change can't affect.
- **Dropping the journeys.** Rejected: they are the one check that the page, the Front desk and a session still work together, and their screenshots are what the owner reviews between checkpoints (ADR 53).
- **Only Safari's engine.** Rejected: on Linux most of the system packages are WebKit's, so dropping Chromium saves little, and ADR 52 has the page work in Chrome on Android.
- **Running the journeys only when listed folders change, such as the Phone page and the Phone link.** Rejected: a change to the Session app or the Front desk could break the page unnoticed, and each new folder would need adding by hand. Skipping only what is known to be unrelated fails safe.
- **A ready-made Playwright machine image with the engines installed.** Rejected: downloading the image takes about as long, and it complicates installing Python from the lock files.

## Consequences

- A Bench-only pull request has no journey screenshots and no journeys time; the Slow-line warning, which reads only a run's own times, says nothing of them.
- If another module is ever found that the journeys can't reach, it is added to `scripts/journeys-unaffected` only with a check, like the layers check, that keeps it so.
