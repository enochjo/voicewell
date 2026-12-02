# 89. The Bench's own files are listed in pyproject.toml, and scripts/what-changed reads them from there

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 82: the Bench's own files are listed in `pyproject.toml`, not written in `scripts/what-changed`. What `scripts/what-changed` answers, and who asks it, are unchanged. ADR 91 supersedes it whole: with the `bench` answer gone, the Bench's own files are listed nowhere.

The Bench's own files, the ones a change may touch and still print `bench`, are listed once, in `pyproject.toml`'s `[tool.voicewell.bench]` table as `paths`, a path ending in `/` standing for a folder and everything in it. `scripts/what-changed` reads them through `scripts/project_settings.py`, the one reader of `pyproject.toml`, which also reads the test seams, the journeys and the modules the deployed image must leave out (#351). Its other rules, which files are documents and what each word means, stay in `scripts/what-changed`.

`scripts/what-changed` runs before any library is installed, so `scripts/project_settings.py` reads the file with Python's own TOML reader, which needs Python 3.11 or later. Where uv is installed, as on the Mac, it runs on uv's Python; otherwise on the machine's own `python3`, which on GitHub's Ubuntu is 3.12. A change of only documents is answered before any Python runs.

We chose this because every other list the checks hold about the code, the seams, the journeys and the layers, is already in `pyproject.toml`, read one way; the Bench's paths were the one list kept in a shell script, where no other script could read it. Now a new Bench file is listed beside the other settings it goes with.

## Considered options

- **Keep the list in `scripts/what-changed`, as ADR 82 wrote it.** Rejected. It was the only list about the code outside `pyproject.toml`, so a reader looking for the Bench's files had two places to look, and no other script could read it.
- **Read `pyproject.toml` with a shell tool.** Rejected. No shell tool reads TOML reliably, and a second reader of `pyproject.toml` would undo it having one.
