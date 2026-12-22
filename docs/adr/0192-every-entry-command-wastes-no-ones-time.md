# 192. Every entry command wastes no one's time

Agents working in parallel worktrees on the one 8 GB Mac spent most of the #1119 run waiting, re-running and working around the tooling, and building #1173 they tested every Screen 48 times for changes to a few. So `scripts/test`, the one way to run a test, must be told which: those a change touches. GitHub's workflow runs all the Tests but the Screens', which run only on the Mac (ADR 190). A run says how each test file and Screen went as it finishes, each failure as it happens, and when it starts waiting for memory, so a slow run is never taken for a stuck one.

Every entry command, one the owner or an agent runs by name (`scripts/check`, `scripts/test`, `scripts/merge`, `scripts/set-up` and the git hooks), sets itself up from the lock files, waits only while the Mac's memory couldn't hold it beside the runs already going, and logs its setup, waits and outcome to `voicewell-entry-commands.tsv` in the git directory every worktree shares.

We rejected setting up as a step of its own, which instructions forget; one exclusive turn per run, as memory is what is scarce, not turns; and skipping what already passed on the same code, by a record of passes, which is worth its upkeep only while whole runs are repeated.
