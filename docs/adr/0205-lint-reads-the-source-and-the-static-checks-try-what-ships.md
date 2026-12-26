# 205. Lint reads the source, and the Static checks try what ships

`scripts/lint` asks whether the source is written right. It only reads, so agents run it as they work. `scripts/check` asks whether what we ship and have saved still works. A new check goes where its question does.

- **One settings file for each tool.** A rule set again for a folder replaces the rule for the whole project: that is how the ban on `vi` was lost in eight folders. So a ban is said once, for everywhere, and set again only for the file that does the banned job.
- **Three outcomes.** A rule is kept, broken, or couldn't be checked, and the last also fails. A tool that crashed without a word used to pass.
- **Every rule is seen to refuse.** `lint/test_rules.py` plants breaches in a copy of the repository and runs the real command on it.
- **A rule earns its place** by a breach that really happened, and by leaving the nearest right code be. We hold it by the first of these that can: a type, a ready-made rule, a pattern, a program of ours.
- **Lint and the standards stay apart.** `CODING_STANDARDS.md` and `DESIGN_STANDARDS.md` don't say what lint holds, and lint doesn't cite them. Each is kept, and followed, whole and by itself.

We rejected writing every tool's settings from one file of ours: it would be more to keep than the repeats it saves.
