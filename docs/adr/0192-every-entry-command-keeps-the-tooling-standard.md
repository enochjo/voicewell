# 192. Every entry command keeps the Tooling standard

Agents working in parallel worktrees on the one 8 GB Mac spent most of the #1119 run waiting, re-running and working around the tooling rather than changing the product. One ticket spent about 45 of its 68 minutes waiting on the drawing test, and another about 50 of its 80. One-second unit tests waited 102 to 220 seconds behind another worktree's drawing test, and the wait was printed first, where `| tail` lost it. About 50 minutes of merges re-ran the Static checks and Tests on trees that had already passed them. An `npm ci` through a `node_modules` linked from another checkout emptied that checkout. None of this was seen until someone read the transcripts afterwards.

So every entry command makes the same five promises, written as the Tooling standard in CODING_STANDARDS.md. It sets itself up from the lock files. It skips work already done on its tree. It shares the Mac by reserving the memory it uses. It reports its waits and timings. And it leaves evidence with an address. Each command keeps its promises itself, and none relies on an agent remembering a step.

Every run adds one record to `voicewell-entry-commands.tsv` in the repository's git directory: its command, checkout, tree, setup, wait and run seconds, and outcome. The git directory is shared by every worktree, outlives any one of them, and is never committed, so wasted time shows up in one file without anyone reading old transcripts. A command started by another, such as the Static checks under the pre-push hook, keeps its own record and adds its waits to its parent's.

We rejected these alternatives:

- **Setup as its own step**, run by hand or named in CLAUDE.md. Instructions go stale, as the deleted `scripts/shoot` that CLAUDE.md still named showed, and a library one ticket adds would never reach other agents' worktrees.
- **One exclusive turn per test run** across the Mac. It queued one-second runs behind five-minute ones, though the scarce thing is memory, not turns.
- **Results keyed per check by declared inputs.** Hand-declared inputs go stale and could give a false pass. The whole tree, which holds the lock files, is the key.
- **Finding waste in transcripts.** Nobody reads them until the time is already lost.
- **A log in each checkout or in `/tmp`.** A worktree's own file goes when the worktree is deleted, and `/tmp` mixes repositories and is cleared on restart.
