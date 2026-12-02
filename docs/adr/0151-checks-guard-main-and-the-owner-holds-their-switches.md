# 151. Checks guard main, and the owner holds their switches

**Status:** Fixed by the owner (ADR 101): nothing reaches main without passing the Full checks on GitHub, unless the owner deliberately merges anyway; only the owner trims tests over a Slow line or raises one; and the Phone page has no browser checks while the Bench is the work. The rest is today's approach, open to change by a new ADR (ADR 101).

**Absorbs:** ADRs 73, 82 and 91, with spec #359's decisions on checks (#360, #370, PR #358). Where they differ, the later one is kept: ADR 91 removed the journeys, their Slow line and Hang stop, and the skipping of them that ADR 74 had added to ADR 73 and that ADR 82 answered with `bench`, so `scripts/what-changed` answers only `documents` or `other`; #360 added `scripts/merge`'s case for the Full checks switched off to ADR 73's merge.

## The Fast checks and the Full checks

**An ordinary push runs the Fast checks** through the push gate on the Mac: seconds, no tests, and a failure refuses the push. They include shellcheck (ADR 150) and the Phone page's build. A push that changes only documents, or no file, skips them. A plain push to main is refused; the owner can push to main deliberately with `git push --no-verify`.

**The Full checks**, the Fast checks and the suite, **must pass on GitHub before a merge to main.** Every pull request, drafts included, runs them on GitHub's standard Linux machine, inside the free monthly allowance; a pull request that changes only documents still reports, and passes in seconds without running them. GitHub doesn't enforce this, because the plan doesn't allow it on a private repository and the owner keeps the choice to merge anyway. Agents merge to main only with `scripts/merge`, which brings the branch up to date with main, waits for GitHub's result on its latest commit, refuses a red one and merges a green one. The owner's merge button is unchanged. Agents never run the Full checks on the Mac.

**While the owner has switched the Full checks off** (#360), `scripts/merge` asks GitHub whether the Full checks workflow is on. When it's off, `merge` still brings the branch up to date, then prints "Full checks are switched off; merging without them" and merges at once. When it's on, nothing changes. Before merging, the agent runs, on the Mac, the test files for what it touched and the Fast checks, as nothing else then guards main. This changes the must-pass rule in practice only while the owner has the Full checks switched off; the owner-fixed rule is unchanged.

**While a spec is built**, each ticket is merged into the spec's integration branch, which is pushed after each. With the Full checks on, they run on the integration branch's draft pull request, and the parent agent checks the latest result before merging the next ticket and stops merging while it is red, so a break points at the one ticket that caused it. With them off, the parent runs the ticket's touched test files and the Fast checks on the Mac before merging it. If the free minutes ever run low, the fallback is to run the Full checks only once that pull request is marked ready; it is noted, not built.

**Slow tests warn instead of failing.** The suite has a Slow line and a Hang stop, measured on the clock over the whole run, not by processor time and not per test. The Slow line was set from three runs on GitHub, whose run is the one a merge waits for: the slowest of the three plus 25%, rounded up to a whole minute, giving 4 minutes (#159). The Mac uses the same line. The Hang stop is 10 minutes, an unmeasured starting value well above any run seen so far. A run over its Slow line passes with a warning; a run still going at its Hang stop is stopped and fails as stuck. Every run prints its time against its line and its 5 slowest tests. A run on GitHub over the line also shows the warning on the pull request's check page and opens one `needs-triage` issue, "The tests are over their Slow line", or comments on it when it is open. Trimming tests is the default answer, and only the owner decides it, from that issue; an agent only reports the time, and never re-runs, edits or deletes a test for speed. A Slow line is raised only deliberately, with its reason in a new ADR. The Full checks' own time guard on GitHub, and `merge`'s wait, must outlast every Hang stop; a Fast check holds them so.

**What a change touches is worked out once**, in `scripts/what-changed`. It compares two commits and prints one word: `documents` when only documents changed (Markdown files, or anything under `docs/`) or nothing did, and `other` for anything else. The push gate, the Full checks, the Front desk's deploy and agents on the Mac all ask it, so each rule about what changed is written once (#333).

We chose this because every push ran the Full checks on the one shared Mac: about 87 runs across 19 agents in one spec's build, slowing each other and the owner's machine. A hard two-minute limit then failed a good suite on a busy Mac, and once pushed an agent to rewrite a test that passed on a re-run. Meanwhile merges to main happened on GitHub, where the push gate never ran, so passing the checks before main was a habit rather than something checked (#147, #149, #150, #151, #152).

## No browser checks on the Phone page while the Bench is the work

The journeys, the Phone page's tests tapped through in a real browser engine, are removed, with everything that was there only for them: Playwright, its browser engines on GitHub and the Mac, their own Slow line and Hang stop, and the skipping of them for a change to only the Bench and documents. "While the Bench is the work" means while the owner is working on the Bench, whether the Bench is paused or not: the Phone page's browser checks stay off until the owner turns to the Phone page. Between checkpoints, the owner sees the page on their phone instead.

On GitHub the journeys' cost was nearly all in installing their engines, not in running them: one journey of two taps ran in about 10 s, but installing the engines and their Linux system packages took 40 s to 2 min, and about one run in five 4½ to 12 min, when Ubuntu's package mirror stalled (runs 46625472214, 46645328550, 46649695553, 46653737294 and 46700363060). Two checks stay that need no browser: the Phone page's seam test, and its build, a Fast check, which the journeys used to catch.

**When the Phone page is the work again**, its browser checks come back by a new ADR, leaner than before: Safari's engine only (WebKit), since the owner's guests are on iPhones; on GitHub, in Playwright's ready-made image (`mcr.microsoft.com/playwright`, at the tag matching `@playwright/test`), so no Linux package is installed per run, as most of the stalled minutes went to those packages and most of the packages were WebKit's; and as a job of its own beside the Full checks, so it never adds to their time. That image lacks GitHub's `gh`, which the Slow line's issue needs, so the Full checks stay on GitHub's standard machine.

## The paid Install trial, started by hand

A GitHub workflow started only by hand (#370) runs the Install trial, renting one GPU to check that the real RunPod connection and the real models work end to end. It uses a scratch folder in place of the Mac's Bench folder, keeps the trial's logs as the run's files, and is held to the owner's limits (ADR 132). With no one at a keyboard, the trial never agrees to a quote over them, so it stops before renting. Its keys (RunPod, Hugging Face and the Home shelf's Tigris keys) go to GitHub through `scripts/set-up-accounts` and are checked by `scripts/check-accounts`. This is what now checks the real RunPod connection and models end to end, the gap ADR 140 leaves by keeping the Bench out of the checks.

## The owner's switches

Three switches, all the owner's; nothing in the code switches any of them:

- **The Full checks**: `gh workflow disable` and `gh workflow enable` on the Full checks workflow.
- **The Install trial**: `gh workflow disable` and `gh workflow enable` on its workflow.
- **The Bench**: a deny rule on the Bench's command in the project's agent settings (PR #358), switched back on by changing deny to allow. While it is paused, agents may run the Bench's tests (ADR 150), which use only fakes, but never the Bench itself: nothing that plays Scenarios or rents GPUs.

## Considered options

- **The Full checks on every push, as before.** Replaced: they loaded the shared Mac, and a merge on GitHub skipped them anyway.
- **GitHub refusing a red merge (branch protection).** Rejected: it needs a paid plan or a public repository, and the owner wants to keep merging by hand possible.
- **GitHub's Mac machines.** Rejected: about 10 times the cost of the Linux machine.
- **A hard time limit that fails the run, kept or raised.** Rejected: a busy machine, not a bigger suite, then pushes an agent to delete or rewrite a good test.
- **A limit per test, or by processor time.** Rejected: the whole run on the clock is what the owner waits for.
- **`merge` waiting for the Full checks while they are switched off.** Rejected (#360): it waited 3 minutes for a run that never came, then refused.
- **Separate scripts, each answering one question about what changed.** Rejected. Each caller worked out what changed its own way around them, so the same comparison was written in several places.
- **Running the Install trial on every merge.** Rejected: it costs money.
- **Testing the real adapters against their fakes' promises.** Deferred until a fake is seen to drift, as ADR 150 keeps no tests of a fake's own.
- **Pausing the Bench by a sentence in CLAUDE.md alone.** Rejected: agents ignored it.

## Consequences

- If something red ever reaches main by accident, the must-pass rule (#149) is revisited.
