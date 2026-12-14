# The records once the new translated reader replaces today's Bubbles

Agreed with the owner, 12 Dec 2026, in [#782](https://github.com/enochjo/voicewell/issues/782) on the map [#756](https://github.com/enochjo/voicewell/issues/756). This is **draft wording**: it lands in `GLOSSARY.md` and `docs/adr/` in the same change that builds the new reader, because the records describe how the app works and today's Bubbles still work the old way. Text in quotes below is the wording to land; everything else is a note for whoever lands it.

## ADR 100: the goal and its limits

Replace the limits list with:

> - **First shown:** 1 s for a reader of the spoken language
> - **Final:** 3 s for that reader
> - **Erasure:** under 0.2 for that reader
> - **Understood at:** 3 s typically and 6 s for the slowest clause in ten, for a reader in translation
> - **Misleading shown:** under 5 Judged clauses in 100, for a reader in translation
> - **Room:** 10 Phones
>
> A reader in translation follows the meaning, not each word, so they are held to when they understood each clause rightly and how often their screen told them wrongly, rather than to when each word appeared. The first design to read this way does not yet meet them: about 4.7 s, 7.1–7.4 s and 13–14 in 100, mostly because hearing takes about 2 s to settle words and mishears.

No cost line. The spoken-language reader's limits and Room are unchanged.

## ADR 167: the models

Replace "Claude Haiku, through Anthropic's API, translates each Bubble as it unfolds, re-translating as words arrive." with:

> Claude Haiku, through Anthropic's API, with reasoning off, translates only final words into finished clauses, each answer used whole. Reasoning stays off because no early draft is on screen to cover its wait, which would land on Understood at.

When to ask (a sentence end, every 6 new final words, the speaker finishing) and the absence of prompt caching are settings in the code, not in the ADR.

## ADR 165: Drowned words and Bubbles

Change "marked as guessed wherever it shows: the Bubble, its translation and the Saved line." to:

> marked as guessed wherever it shows: the Bubble, the Saved line, and, in the reader's own language, its translation, filled in only where exactly one "…" stands for it.

## ADR 168 (new): the translated reader sees finished clauses

> # 168. A reader in translation sees finished clauses, and a shown clause changes only if its meaning was wrong
>
> A reader in translation sees each Bubble one Clause at a time: a short stretch of final words translated into finished Korean with its own ending, in the speaker's order. While a clause is still being said they see only the Speaking cue. A rule, not Haiku, decides a clause is ready: when the next one starts, its sentence ends, or its speaker pauses; someone else starting to talk does not hurry it. Once shown, a clause changes only if its meaning was wrong, not to reword it, and not when two voices are joined. Haiku translates the words as heard, never repairing what hearing got wrong.
>
> We chose this over showing words early and correcting them, as the published re-translation method does, because early drafts of an unfinished Korean sentence misled more than they helped a reader who wants the meaning in time to reply. The cost is a later first glimpse, most of it hearing's wait.

## Glossary

### Changed: **Bubble**

> What every reader sees of one Temporary voice's speech, from its first word until that voice pauses or the Bubble reaches its longest length, in the reader's own language. In translation it unfolds one **Clause** at a time, with the **Speaking cue** while the next is being said; nothing unfinished is shown. Each **Drowned word** shows as a grey "…" in its place, in every Reading language. Beneath it, in small text, are the words heard behind the clauses shown, so a reader can check the translation against what was said. It shows no name until its first Saved line. Someone else's words in between, however many, are a Bubble of their own and never end it. When two voices are joined, their Bubbles are rebuilt as if the voice had always been one: two that lie within a pause and the longest length of each other become one, highlighted for a moment, their shown clauses kept word for word in the order said.
> _Avoid_: Reader view, reading, message, card

### New: **Clause**

> A short stretch of a **Bubble**'s final words, shown to a reader in translation as finished words of their language with its own ending, in the speaker's order. It shows when the next clause starts, its sentence ends, or its speaker pauses, and changes after only if its meaning was wrong. Neighbouring clauses whose translations repeat each other are shown as one.
> _Avoid_: Segment, chunk, piece, sentence (it is often less than one)

### New: **Speaking cue**

> A pulsing "• • •" in a reader's **Bubble** while a **Clause** is still being said and is not yet shown.
> _Avoid_: Typing dots, listening dots (those are the Live line's), placeholder

### Changed: **Drowned word**

Keep the entry; add after "never translating it away or filling it in": "A **Guessed word** fills it in a translation only where exactly one "…" stands for it."

### Changed: **Guessed word**

Replace "It replaces the "…" in the Bubble, in its translation as heard, every translated word around it as it was, and in the Saved line, and is always marked guessed, shown in square brackets such as "[hall]", never passing as heard." with:

> It replaces the "…" in the Bubble and the Saved line, and in each translation as a word of that Reading language, every word around it as it was, and is always marked guessed, shown in square brackets such as "[hall]" or "[강당]", never passing as heard. Putting it into a Reading language is not a **Translation ask**.

### Changed: **Translation ask**

> One time a **Bubble**'s final words not yet translated are sent to Haiku to translate into one **Reading language**, whether or not its answer is ever shown. Putting a **Guessed word** into a Reading language is not one. The Bench reports them per minute of speech, beside the share whose answer arrived but no reader saw, both reported, not limited. An answer that failed or came too late is not counted unseen.
> _Avoid_: Haiku call, API call, translation request

### Changed: **Erasure**

Drop "Spoken words that give way to their translation are not lost; a translated word taken back is." and "and for translation alike"; it is held under 0.2 for a reader of the spoken language only.

### Changed: **Measure**

Replace "When a run translates, the reader's First shown, Final and Erasure count only translated words and are reported but not limited: that reader is held instead to … both reported but not limited." with:

> When a run translates, its reader is scored by what they understood, clause by clause, on **Understood at**, **Misleading shown**, **Misled for**, **Rewordings** and **Lost, wrong and invented**, the first two limited, and by **Translation closeness** and **Translation asks**; their First shown, Final and Erasure are not scored. The **Judge**'s use of the owner's subscription is shown beside Haiku's cents an hour.

and "as First shown, Final and Erasure are in a run read as heard" stays.

### New: **Judged clause**

> One short stretch of what was really said in a Test clip, made once from its Answer key with the key questions a reader who understood it could answer, and kept beside the Test clip set. The Bench's Measures of meaning count and time these, not the **Clauses** a reader was shown.
> _Avoid_: Clause (alone, that is what readers see), sentence, unit

### New: **Judge**

> Claude Opus, asked through Claude Code on the owner's subscription, never with the API key, which reads what a reader in translation was shown and answers each **Judged clause**'s key questions from it. Its use on each run is shown in the dollars Claude Code reports, not billed, reported, not limited.
> _Avoid_: Grader, evaluator, scorer (the Word and Speaker scorers are something else)

### New: **Understood at**

> How long after a **Judged clause** was said a reader's screen first answered its key questions rightly, and kept doing so to the end, typically and for the slowest one in ten. A clause never understood has no time and counts as lost, wrong or invented. Limited to 3 s and 6 s.
> _Avoid_: Latency, time to translation

### New: **Misleading shown**

> How many **Judged clauses** in 100 a reader's screen at some moment answered wrongly, whether still wrong at the end or later put right, shown beside "of which put right". Limited to under 5.
> _Avoid_: Wrong rate, hallucination rate

### New: **Misled for**

> How long a reader was told wrongly about a **Judged clause** that was later put right, from when it was first shown wrong until it was put right. A clause still wrong at the end has no time here. Reported, not limited.
> _Avoid_: Wrong time, misleading duration

### New: **Rewording**

> A change to words of a translation already on a reader's screen that changes no **Judged clause**'s key answers, counted once however many clauses can see it, and only after the clause it touches was understood. Reported per 100 Judged clauses, not limited.
> _Avoid_: Flicker, churn, erasure (that is the spoken-language reader's)

### New: **Lost, wrong and invented**

> How many **Judged clauses** in 100 a reader in translation never understood because their meaning never showed, showed wrongly at the end, or was met by meaning nobody said. Each is shown beside its best case, Opus's all-at-once translation of the Answer key judged through the same key questions, kept once per Test clip. Reported, not limited.
> _Avoid_: Recall, precision, accuracy

### Retire

No term is deleted. First shown, Final and Erasure stay for the reader of the spoken language; they stop being scored for the reader in translation.
