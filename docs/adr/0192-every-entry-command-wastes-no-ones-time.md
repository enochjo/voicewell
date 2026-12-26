# 192. Every entry command wastes no one's time

Agents working in parallel worktrees on the one 8 GB Mac spent most of the #1119 run waiting, re-running and working around the tooling, and building #1173 they tested every Screen 48 times for changes to a few. So `scripts/test`, on any machine the one way to run a test, must be told which: those a change touches. Only GitHub's workflow runs all of them, but the iPhone's, once a pull request is marked ready and on each push after. A run says how each test file went as it finishes, each failure as it happens, and when it waits for memory, so a slow run is never taken for a stuck one.

Every entry command, one the owner or an agent runs by name (such as `scripts/lint`, `scripts/test` and the git hooks), installs from the lock files, switches on the hooks, waits only for memory, and logs its setup, waits and outcome to `voicewell-entry-commands.tsv` in the git directory every worktree shares. `scripts/desk` isn't one, as the log would keep people's emails.

Runs share half of the machine's memory, so a bigger one runs more at once. A run alone always starts.

We rejected setting up as a step of its own, which instructions forget; one exclusive turn per run, as memory is what is scarce, not turns; and a record of what already passed, worth its upkeep only while whole runs are repeated.
