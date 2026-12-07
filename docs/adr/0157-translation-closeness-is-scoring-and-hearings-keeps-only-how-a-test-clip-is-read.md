# 157. Translation closeness is scoring, and hearings keeps only how a Test clip is read

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Narrows:** ADR 156, whose `hearings/` held translating whole, whose loose files were five, and in which only a
command and `hearings/hear.py` built adapters (spec #605).

`hearings/translating.py` holds only how a Test clip is read: as heard, or translated by the live translator into its
Reading language, Korean. Replaying plays a clip's Phones that way and says whether every live translation gave a whole
answer. Remaking hearings reads every clip as heard and uses nothing else of it.

Translation closeness is a Measure, so `scoring/translation_closeness.py` holds it beside the others:

- making and keeping each Test clip's reference translation: Claude Opus's Korean of the Answer key, checked to be
  Korean, kept beside the Test clip set on the Home shelf and reused by every later run;
- the all-at-once ceiling;
- the live translation of the true words;
- chrF;
- what the Measures read of a translated clip: its three scores, each with why it isn't scored when it isn't, or that
  its live translator gave no whole answer.

How a translated run makes reference translations, with Claude Opus, is scoring's too: hearings holds no reference
translator.

Scoring takes from hearings only how a clip is read. Hearings takes nothing from scoring, as ADR 156's "one way down"
already holds.

The loose files beside the folders are six: `from_settings.py` builds the Home shelf and the Mac from the settings,
the one constructor every command shares. So adapters are built by a command, `hearings/hear.py` and
`from_settings.py`, the three `pyproject.toml` allows, and nothing else.

The Bench caps what it spends with its job settings, in `hearings/job.py`: a remake rents the one Card they name, one
GPU per remake, which deletes itself after their time limit, an hour, finished or not (ADRs 153 and 155). A Bench run
rents nothing. The Bench has no dollar limit.

We chose this because scoring had to reach back into hearings for a translated clip's scores, so changing a translation
Measure meant editing hearings, and remaking hearings carried scoring code it never ran.

## Considered options

- **All of translating moves to scoring.** Rejected: replaying reads each clip through its reading, and remaking
  hearings replays, so hearings would have to import scoring, against "one way down".
- **A folder of its own for Translation closeness.** Rejected: one Measure would sit apart from the rest, and a change
  to the Measures would again span two folders.

## Consequences

- Hearings tells scoring one fact about translating, whether every live translation answered; scoring decides what that
  means for the clip's scores.
- Reference translations keep their place on the Home shelf; none is remade.
- The Bench's tests, at its seam, check the same translation behaviour as before.
