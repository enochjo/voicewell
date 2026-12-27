# 192. Every entry command wastes no one's time

Agents working in parallel worktrees on one 8 GB Mac spent most of the #1119 run waiting, re-running and working around the tooling. So a run must be told which tests: those a change touches. Only GitHub runs them all, but the iPhone's, once a pull request is marked ready and on each push after.

A run that is refused, or an iPhone that won't start, couldn't run, which is never taken for broken code. A test that fails and then passes on the same code is called unreliable. No test is retried by itself, which would hide that, or downloads a model, as a download that fails says nothing of the code.

The Tests, `scripts/picture`, lint and the Benchmark's judging share half of the machine's memory. Each gets it in the order it asked, and says for whom it waits. One alone always starts. Only the Tests and `scripts/picture` are refused, never lint or judging: a checkout runs one of them at a time. On a Mac, tests that need no iPhone are refused while two other checkouts run Tests, whatever memory those hold, as its log shows tests slowing once several run.

We rejected setting up as a step of its own, which instructions forget; one exclusive turn per run, as memory is what is scarce, not turns; and a record of what already passed, worth its upkeep only while whole runs are repeated.
