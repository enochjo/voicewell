# How often real hearing makes each mistake the Translation dials add

Research done on 2026-12-12 for issue #788 (map #783), from Bench runs already kept on the owner's Mac. Nothing was played, rented or asked of a paid service. The question: on today's Recorded hearings, scored against the Answer key, how often does hearing mishear, correct, drop and "…" words, credit them to the wrong person, and how late does it show them? These rates are the defaults for the redesigned Bench's Translation dials.

Every number is marked:

- **[measured]**: read straight from a Bench run's `results.json` or `summary.md`, as the Bench scored it.
- **[counted]**: counted by me from the same run's `watching.json` (what each Phone was sent, and the Answer key), using MeetEval from the repo's own environment. The Bench doesn't report it, but it comes straight from the run's own record.
- **[inferred]**: an estimate built on an assumption I state.

## The short answer

Proposed dial defaults, from the Typical table, with the hard Scenarios' range beside them:

| Dial | Typical table (default) | Hard Scenarios (Quick look) | Kind |
|---|---|---|---|
| Dropped words (said, never shown) | **33% of words said** (63 a minute) | 33–38%; **59%** when talking over each other | [counted] |
| Misheard words (shown, but the wrong word) | **9% of words said** (17 a minute) | 7–11% | [counted] |
| Extra words (shown, never said) | **2% of words said** (3.5 a minute), plus 2% Overheard copies (a word shown twice) | 1–3%, copies 1–3% | [counted] / [measured] |
| "…" (Drowned) words | **2.2% of words said** shown as "…" at first (4 a minute); 1.0% still "…" at the end, the rest replaced by a Guessed word | 0.4–1.6% | [counted] |
| Corrections (shown words later taken back) | **0.05 words per final word** (about 7 a minute) | 0.055–0.08 | [measured] |
| …of which meaning words | **about 45% of the words taken back** | 38–50% | [inferred] |
| Wrong speaker | **8% of words said** shown in another person's voice (estimate); 21% of short replies wholly in their speaker's voice; 11% of shown words ever under a name not their speaker's | 8–9% | [inferred] / [measured] |
| A person split into several voices | **about 2.6 voices per person** in a 2-minute clip | 1.7–3.0 | [counted] |
| Voice changes on shown lines | **3.8 per 100 Saved lines**, about 6 s after first shown | 0.9–3.5 | [measured] |
| Delay to First shown (after the word is said) | **1.6 s typically, 2.7 s for the slowest tenth** | 1.4–1.6 s / 2.5–2.7 s | [measured] |
| Delay to Final | **2.1 s typically, 3.0 s for the slowest tenth** | 2.1–2.2 s / 2.9 s | [measured] |

The two most important things for the dials:

1. **Hearing's big mistake is dropping words, not mishearing them.** A third of words said in the Typical table never reach a Saved line, and well over half when people talk over each other. Only about 1 in 11 is misheard. Words are almost never made up from nothing. [counted]
2. **The Bench's own "missed / extra / misheard" figures can't be used as dial rates as they stand.** The Bench's headline score (tcpWER) counts a right word in the wrong person's voice as one word missed and one extra. Its "42% missed, 11% extra, 5% misheard" therefore mixes dropped words with wrong-speaker words. The table above splits them apart, by scoring the same Saved lines again without regard to who said them (see "How the split was made").

## Where the numbers come from

**Main source.** The newest English Quick look: `bench/runs/2026-12-12-021531-worktree-issue-728-drowned-rule/` (commit `5d4f753f`, Test clip set `6ba4805a…`, Omnilingual CTC 3B, 4 s window, heard twice, Recorded on an RTX 2000 Ada). It plays the first 3 Test clips of the four Scenarios not resting (Typical table, Talking over each other, Big table, Short replies): 12 clips of about 2 minutes each, 23.7 minutes and 4,497 words said in all. The earlier run `2026-12-12-015036-worktree-726-measures-own-formulas` (commit `29891c38`) gives the same figures to within 0.3 points, so they are stable from one run to the next on the same hearings.

**For translation.** The newest translated Quick look, `bench/runs/2026-12-12-123019-spec-776-opus-through-claude-code/` (commit `a06d4a23`, Typical table's 3 clips). Its hearing figures match the English run's to within half a point.

**For all seven Scenarios.** The newest full 210-clip run, `bench/runs/2026-12-03-122205-ticket-429-tune-margins-joining/`, from an older build, before the word scorer and Drowned words. Use it only to see how the Scenarios compare with each other, not for today's levels.

**Definitions.** The Measures are in `src/voicewell/bench/scoring/measures.py`; the word alignment is `score_clip` in `src/voicewell/bench/scoring/scoring.py`; the words are defined in `GLOSSARY.md` (Measure, Erasure, Drowned word, Guessed word, First shown). Two facts from the code matter here:

- `missed`, `extra` and `misheard` are tcpWER's deletions, insertions and substitutions, which are speaker-attributed (`scoring.py`, `missed_words=scored.deletions` etc.). `wrong_person` is the tcpWER rate minus the greedy tcORC-WER rate, which ignores the speaker (`measures.py`).
- A Drowned word ("…") counts as no word (`counts_as_a_word` in `scoring.py`), so every "…" is a missed word in the Bench's figures. First shown and Final are measured from the **end** of the word as said, and only for words shown right (`firsts=… person["said"][1]`).

## Per Scenario, today's build (Quick look, 3 clips each)

Words said per minute: Typical 194, Talking over each other 200, Big table 173, Short replies 193. Answer-key turns per minute: 12.3, 29.3, 13.6 and 14.7. [counted]

### Words, without regard to who said them [counted]

The same Saved lines, scored by greedy ORC-WER over each Answer-key turn, without timing. "Per minute" is per minute of Answer key, first word to last.

| Scenario | Dropped | Misheard | Extra | Still "…" at the end | Shown as "…" at first | Saved words / words said |
|---|---|---|---|---|---|---|
| Typical table | 32.5% (63/min) | 8.8% (17/min) | 1.8% (3.5/min) | 1.0% | 2.2% (4.2/min) | 67% |
| Talking over each other | 59.3% (119/min) | 7.1% (14/min) | 0.8% (1.5/min) | 0.3% | 0.7% (1.3/min) | 40% |
| Big table | 32.5% (56/min) | 11.3% (20/min) | 2.6% (4.4/min) | 0.1% | 0.4% (0.7/min) | 66% |
| Short replies | 38.0% (73/min) | 9.7% (19/min) | 2.1% (4.1/min) | 0.6% | 1.6% (3.0/min) | 64% |
| All 12 clips | 41.0% (78/min) | 9.1% (17/min) | 1.8% (3.4/min) | 0.5% | 1.2% (2.3/min) | 59% |

Within the Typical table, clip by clip: dropped 28–36%, misheard 7.5–11.6%, shown as "…" at first 1.3–3.4%. [counted]

About 4% of the Answer key's words are "uh", "um", "mm" and the like, so fillers make up a little of what is dropped. [counted]

### The Bench's own figures, by person [measured]

From `results.json` `scenarios[]`, each the mean of the Scenario's clips:

| Scenario | tcpWER | Wrong whoever said them (greedy tcORC) | Credited to the wrong person | Missed | Extra | Misheard | Overheard copies |
|---|---|---|---|---|---|---|---|
| Typical table | 57.3% | 40.9% | 16.8% | 42.1% | 10.9% | 4.8% | 2.3% |
| Talking over each other | 84.3% | 65.7% | 18.9% | 69.1% | 10.7% | 4.8% | 1.7% |
| Big table | 58.3% | 40.2% | 18.5% | 41.8% | 10.9% | 6.1% | 2.5% |
| Short replies | 59.1% | 43.5% | 15.6% | 44.5% | 10.5% | 4.1% | 1.3% |

My speaker-blind recount comes out 2–6 points above the Bench's greedy tcORC (Typical 43.1% against 40.9%), because it ignores timing and pools words rather than averaging clips. Its split between dropped, misheard and extra is close, not exact.

### Corrections: shown words taken back [measured, with one inferred split]

Erasure, shown words later taken back for each final word, the most of any one Phone (`erasure` in `results.json`): Typical 0.049, Talking over each other 0.079, Big table 0.055, Short replies 0.069. As counts: 39 of 771 final words in the Typical table, about 6.6 a minute; 6.3–8.5 a minute in the others. [measured counts; per minute counted]

Which words get taken back: I replayed what each Phone was sent (Live lines and their Saved lines) and listed every word lost. Across the 12 clips, 94 of 215 words lost (44%) were not on a short list of function words ("a", "to", "the", "you", "that"…); per Scenario it was 38–50%. **[inferred]** This approximates the "meaning words changed after being shown" dial: about 0.02–0.03 meaning words taken back per final word. The list is mine, and the sample is small.

Note: the Guessed word that replaces a "…" is not counted as taking anything back (`_kept` in `scoring.py`), and nor is a voice change.

### Wrong speaker [measured, counted and inferred]

- Credited to the wrong person, 15.6–18.9% of words said, in tcpWER's units [measured]. A word heard right but in another person's voice costs tcpWER two errors (one missed, one extra), so **about half that, roughly 8% (8–9%) of words said, are shown in a voice belonging to someone else** [inferred: it assumes each such word costs exactly two errors].
- Short replies (turns of 1 s or less) wholly in their speaker's voice: Typical 21%, Talking over each other 4%, Big table 37%, Short replies 19% [measured].
- Voices per person: 16–28 voices for 6–12 people per 2-minute clip, 2.6 a person in the Typical table and 2.5 over all 12 clips (Big table 1.7, Short replies 3.0), so the usual wrong-speaker case is **one person shown as several voices**. Words credited to someone else's voice are rarer [counted from the voices on the final Saved lines; inferred as to cause].
- Named wrong: 294 of 2,647 shown words (11.1%) were at some point shown under a name not their speaker's, across the whole English run [measured, `names.named_wrong`].
- Voice changes on lines already shown: Typical 3.8 per 100 Saved lines, 6.0 s after first shown; the others 0.9–3.5 per 100. Renamed by a join: 4.1 words per 100 saved words in the Typical table, 6.5 s after said typically, 8.5 s at the slowest [measured].

### Delays [measured]

From the end of each word as said, for words shown right, per Scenario (clip range in brackets):

| Scenario | First shown, typical | First shown, slowest tenth | Final, typical | Final, slowest tenth |
|---|---|---|---|---|
| Typical table | 1.58 s (1.52–1.63) | 2.69 s | 2.13 s (2.08–2.17) | 2.97 s |
| Talking over each other | 1.58 s (1.33–1.83) | 2.57 s | 2.15 s | 2.94 s |
| Big table | 1.43 s | 2.55 s | 2.09 s | 2.90 s |
| Short replies | 1.47 s | 2.51 s | 2.18 s | 2.94 s |

Delays hardly differ between Scenarios. They follow the 2 s beat at which each Phone's audio is heard (`docs/research/first-shown-delay.md`). For the dial, that is a spread of roughly 1–3 s per word, arriving in batches every 2 s. [inferred from the 2 s beat]

### All seven Scenarios, older build, for comparison only [measured, 2026-12-03, 30 clips each]

Greedy tcORC-WER (wrong whoever said them): Typical 40.7%, Talking over each other 59.4%, Big table 41.9%, No Phone nearby 39.9%, Noisy room 79.6%, Echoey room 42.7%, Short replies 39.9%. First shown typically 1.39–1.66 s and Final 1.95–2.01 s in every Scenario. So of the three now resting, only the Noisy room is much harder than the Typical table, about twice its errors. Erasure was then 0.16–0.19, before the word scorer. Today's is about a third of that, so don't use it.

## What a reader actually sees, for checking the dials [measured]

From the translated Typical-table run (`2026-12-12-123019`), for checking that the dials, applied to true words, give a reader roughly what real hearing gives. These are outputs, not dial settings: Korean first shown typically 4.08 s (slowest tenth 7.9 s), Final 4.32 s (8.3 s), translated Erasure 0.095, Understood at 3.5 s, Misleading shown 14.2 per 100 clauses. With the true words played live instead (`true_words_*`): Understood at 3.05 s, Misleading shown 6.4 per 100. Translation closeness: 20.3 with hearing, 29.4 with the true words live, 35.5 all at once. A dial setting that turns the true-words figures into the with-hearing figures is consistent with real hearing.

## Caveats

- **Few clips.** These are 3 clips (about 6 minutes) per Scenario. Clip-to-clip spread within a Scenario is large: dropped 28–36% and wrong person 7–23% in the Typical table. The rates are good to a few points, not to a decimal.
- **Rates aren't even across a session.** Drops come in runs: overlapping speech and short replies lose words far more often than a lone speaker does, as the per-Scenario figures show. A dial that drops words independently, one at a time, would spread them too evenly. I didn't measure how they cluster (whole turns lost, or scattered words); that needs a per-word alignment the run files don't keep. **[open]**
- **The recount isn't the Bench's.** The dropped, misheard and extra split is my greedy ORC-WER over Saved lines, without timing. The Bench's speaker-blind total, greedy tcORC, is 2–6 points lower. Treat the split as close, and the Bench's totals as the truth.
- **Today's build only.** Any change to hearing moves these rates. The Bench could report the speaker-blind split itself, so the dial defaults can be refreshed from any run.

## How the split was made

For each of the 12 clips in `watching.json`, I took the last version of every Saved line that Phone 1 was sent (each Phone is sent every line), as the final transcript. A "…" counts as no word, as the Bench counts it. "Shown as … at first" is the "…" words in each line's first version. "Still … at the end" is those left in its last version. I scored the lines against the Answer key with MeetEval's `greedy_orcwer`, one stream per voice. Its 10-voice safety check, there only to guard run time, was switched off for my run alone. Lost words came from the longest common run of words between each Live line's successive versions and its Saved line, for the Phone that lost the most, as `_erased` does. The script lived outside the repo and isn't kept. Everything else was read from `results.json`.
