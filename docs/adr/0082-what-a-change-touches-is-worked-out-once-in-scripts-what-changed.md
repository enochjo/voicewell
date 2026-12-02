# 82. What a change touches is worked out once, in scripts/what-changed

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 74: its rules are written in `scripts/what-changed`, not in `scripts/journeys-unaffected` and `scripts/only-documents`. Which changes skip the journeys, and what a document is, are unchanged. ADR 89 amends where the Bench's own files are listed: in `pyproject.toml`, read through `scripts/project_settings.py`, not in `scripts/what-changed`. The rest stands. ADR 91 removes the `bench` answer, with the journeys: `scripts/what-changed` answers `documents` or `other`.

`scripts/what-changed` compares two commits and prints one word: `documents` when only documents changed, `bench` when only the Bench and documents did, so the journeys can't be affected, and `other` for anything else. The push gate, the Full checks, the Front desk's deploy and agents on the Mac all ask it, so each rule about what changed is written once (#333). `scripts/journeys-unaffected` and `scripts/only-documents` are deleted.

## Considered options

- **Keep the two scripts, each answering one question.** Rejected. Each caller worked out what changed its own way around them, so the same comparison was written in several places.
