# 73. The Full checks pass on GitHub before main, a push runs the Fast checks, and slow tests warn

**Status:** Fixed by the owner: nothing reaches main without passing the Full checks on GitHub, unless the owner deliberately merges anyway; and only the owner trims tests over a Slow line or raises one. The rest is today's approach, open to change by a new ADR (ADR 61). It supersedes ADR 39's Full checks before every push, its two-minute budget, its pruning and its "never raised", and the journeys' two-minute limit from spec #34. ADR 39's other rules stand, and ADR 70's "inside the same two-minute budget" now means under the suite's Slow line. ADR 74 amends it: a pull request that changes only the Bench and documents runs the Full checks without the journeys. ADR 91 removes the journeys and supersedes ADR 74: the Full checks are the Fast checks and the suite.

**The Full checks must pass on GitHub before a merge to main.** Every pull request, drafts included, runs them on GitHub's standard Linux machine, inside the free monthly allowance; a pull request that changes only documents (`*.md`, `docs/`) still reports, and passes in seconds without running them. GitHub doesn't enforce this, because the plan doesn't allow it on a private repository and the owner keeps the choice to merge anyway. Agents merge to main only with `scripts/merge`, which brings the branch up to date with main, waits for GitHub's result on its latest commit, refuses a red one, and merges a green one. The owner's merge button is unchanged.

**An ordinary push runs the Fast checks**, through the push gate on the Mac: seconds, no tests, and a failure still refuses the push. As before, a push that changes only documents, or no file, skips them. A plain push to main is refused; the owner can push to main deliberately with `git push --no-verify`.

**While a spec is built, the Full checks run on the integration branch's draft pull request** after each ticket is merged into it and the branch is pushed. The parent agent checks the latest result before merging the next ticket, and stops merging while it is red, so a break points at the one ticket that caused it. Agents never run the Full checks on the Mac. If the free minutes ever run low, the fallback is to run them only once that pull request is marked ready; it is noted, not built.

**Slow tests warn instead of failing.** The suite and the journeys each have a Slow line and a Hang stop, measured on the clock over the whole run, not by processor time and not per test. The Slow lines were set from three runs on GitHub, whose run is the one a merge waits for: the slowest of the three, plus 25%, rounded up to a whole minute, giving 4 minutes for the suite and 1 minute for the journeys (#159). The Mac uses the same lines. The Hang stop is 10 minutes for each, an unmeasured starting value well above any run seen so far. A run over its Slow line passes with a warning; a run still going at its Hang stop is stopped and fails as stuck. Every run prints its time against its line and its 5 slowest tests or journeys. A run on GitHub over a line also shows the warning on the pull request's check page and opens one `needs-triage` issue, "The tests are over their Slow line", or comments on it when it is open. Trimming tests is the default answer, and only the owner decides it, from that issue; an agent only reports the time, and never re-runs, edits or deletes a test for speed. A Slow line is raised only deliberately, with its reason in a new ADR.

ADR 39's "run only the tests of what you touched" and its one-test-per-behaviour rule stand. `docs/agents/testing.md` says how agents test day to day.

We chose this because every push ran the Full checks on the one shared Mac: about 87 runs across 19 agents in one spec's build, slowing each other and the owner's machine. A hard two-minute limit then failed a good suite on a busy Mac, and once pushed an agent to rewrite a test that passed on a re-run. Meanwhile merges to main happened on GitHub, where the push gate never ran, so passing the checks before main was a habit rather than something checked (#147, #149, #150, #151, #152).

## Considered options

- **The Full checks on every push, as before.** Replaced: they loaded the shared Mac, and a merge on GitHub skipped them anyway.
- **GitHub refusing a red merge (branch protection).** Rejected: it needs a paid plan or a public repository, and the owner wants to keep merging by hand possible.
- **GitHub's Mac machines.** Rejected: about 10 times the cost of the Linux machine.
- **A hard time limit that fails the run, kept or raised.** Rejected: a busy machine, not a bigger suite, then pushes an agent to delete or rewrite a good test.
- **A limit per test, or by processor time.** Rejected: the whole run on the clock is what the owner waits for.

## Consequences

- On Linux, the Safari-engine journeys run a WebKit a little further from real Safari than the Mac's. They still check what the page does.
- If something red ever reaches main by accident, the must-pass rule (#149) is revisited.
