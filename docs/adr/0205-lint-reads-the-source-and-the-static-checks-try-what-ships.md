# 205. Lint reads the source, and the Static checks try what ships

`scripts/lint` asks whether the source is written right. Agents run it as they go. `scripts/check` asks whether what we ship and have saved still works. The push hook runs both. So does GitHub, as edits there pass no hook.

- **One settings file for each tool.** A rule set again for a folder replaces the project's, and so eight folders lost the ban on `vi`. A ban is said once, and set again only for the file that does the banned job.
- **Three outcomes.** A rule is kept, broken, or couldn't be checked, and the last also fails.
- **Every rule is seen to refuse.** `lint/test_rules.py` and `lint/test_run.py` plant its breach.
- **Every ready-made rule is on**, or `lint/left_off.py` says why.
- **A rule stays out only when following it makes the code worse.** A true finding changes the code, a false one the rule. We hold it by the first of these that can: a type, a ready-made rule, a pattern, a program of ours. Ours may read mypy's types, or compare functions' answers.
- **Neither sees the order of events**, so a test tries every short one (ADR 217).
- **Lint and the standards stay apart.** `CODING_STANDARDS.md` and `DESIGN_STANDARDS.md` don't say what lint holds, and lint doesn't cite them.

We rejected writing every tool's settings from one file of ours. That is more to keep than the repeats it saves.
