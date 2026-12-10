# 159. Watching shows the newest Bench run's saved screens

**Status:** Fixed by the owner (ADR 103), 7 December 2026.

**Supersedes:** ADR 158's "a clip is played on demand, never read back" and its "played as a run plays it": Watching no longer plays anything.

**Changes:** ADR 144's "each run writes one results file ... and never reads one back": a run now also keeps its screens, and Watching reads the newest run's back. Agents still compare two runs by reading their two results files.

Watching played a clip each time it was picked, after the Quick look's clips before it, so a Korean clip took about 4 minutes of real Haiku calls and two comparison translations before anything showed. Every Bench run has already played every clip, so it now keeps what it played.

**A Bench run keeps its screens.** Beside its results file and summary, every run, `scripts/bench` and `scripts/bench --translate` alike, keeps its screens, today in its Watching file (ADR 160): for each Test clip, each Phone's Recording, where the session's moments fall in it, and every message the Phone received, as sent, with when; the clip's Answer key; and its Measures, said as the summary says them.

**Watching opens the newest run of each language at once.** `scripts/bench watch` lists the English clips of the newest `scripts/bench` run that kept its screens, and the Korean clips of the newest `scripts/bench --translate` run, each of today's build: a `--candidate` run, which the results file names, is passed over. It names each run by when it started and its branch. Picking a clip shows it at once: nothing plays, nothing is asked of Claude, and nothing costs money. It doesn't say whether the code has changed since that run, and it offers no older runs; to watch new code, run the Bench. A language with no run that kept its screens says so.

**A Phone reading another language shows only its Bubbles.** The lines above them repeated what the Bubbles say and made the page jump as lines arrived, so a Phone shows its Bubbles alone once it is sent one; each keeps its grey words not yet translated and the small words heard beneath. A Phone reading English, sent no Bubbles, is unchanged. Until the page offers a choice of Reading language, a Phone reading another language shows lines until its first Bubble arrives. (Amended by ADR 162: a Phone reading English is sent Bubbles as heard, and every Phone shows its Bubbles alone, from the start.)

**A Bubble a correction changes is highlighted as a corrected Saved line is,** tinted for about 2 seconds, as ADR 111 promised once the page drew Bubbles.

We chose this because the owner wants to see a run's screens at once, and the Bench run has already played them.

## Considered options

- **Playing on demand, as ADR 158 had it.** Rejected: minutes of waiting and money for a Korean clip, for screens a Bench run had already made.
- **Warning when the code has changed since the run shown.** Declined by the owner: they run the Bench before watching.
- **Choosing among older runs.** Not built: the newest run of each language is the one wanted.
- **Keeping the transcript lines above the Bubbles.** Rejected by the owner from a mock-up: they repeat the Bubbles and make the page jump.
