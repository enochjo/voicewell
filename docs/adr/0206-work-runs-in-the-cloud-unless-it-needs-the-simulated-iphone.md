# 206. Work runs in the cloud unless it needs the simulated iPhone

The owner's Mac has 8 GB of memory, and several agents testing at once exhaust it. So a session on a Mac hands its task to a cloud session, and keeps only what needs the simulated iPhone (ADR 200) or a key in the Mac's Keychain, as renting GPUs and running the Benchmark do.

- **`scripts/cloud` starts one.** `claude --cloud` refuses to run without a terminal, which an agent's commands don't have, so macOS's `script` lends it one. Claude Code doesn't promise that this works. If it stops, the command fails and shows what Claude Code said.
- **The cloud starts from GitHub.** Commits not pushed and changes not committed stay behind, and the command lists them.
- **An agent asked for with isolation `remote` is refused on a Mac.** Twice it ran on the Mac and reported a normal start. Take the hook out of `.claude/settings.json` once it runs remotely or fails.
- **`scripts/test` refuses other tests on a Mac.** An instruction alone can be misjudged, and tests are what exhaust the memory. A task that needs the Mac and other tests too runs them with `VOICEWELL_TESTS_HERE=1`.
