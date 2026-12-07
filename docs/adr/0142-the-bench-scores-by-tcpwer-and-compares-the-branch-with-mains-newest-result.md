# 142. The Bench scores by tcpWER and compares the branch with main's newest result

**Status:** Today's approach, open to change by a new ADR (ADR 103). **Absorbs ADRs 66, 71, 72 and 75**, and records spec #359's decisions for the Bench. ADR 143 replaced its speed and what it scores (spec #381). **ADR 144 (spec #433) superseded** its Real moves, the per-clip average as a Scenario's headline, comparing the branch with main's newest result and everything under it, Sides, the refusal of a Bench run on main, and the Quick look's six clips and its rules for main; each superseded part is marked in place and kept as it was decided. Read in order:

- ADR 71 replaced ADR 66's tcORC-WER with greedy tcORC-WER, and ADR 76 (now ADR 100) replaced the goal ADR 66 scored for and turned its speed into limits.
- ADR 72 replaced ADR 22's rejection of keeping main's scores between runs.
- Spec #359 retired ADR 72's label and everything that rested on it: "nothing the Bench plays changed", "edited while it played", the rejection of keying by main's commit, the rule that Replaying may not load Renting, and the reasons for the modules placed only to keep the label small, and "returning to old code reuses its scores". It also retired ADR 72's "every pull request shows a Bench run", and ADR 75's promise that kept results are read by any version of the code. ADR 72's Quick look, runs taking turns and Replaying's place inside the Bench stand, and so does ADR 75's reading of main's live answer by Measure name.
- Where spec #359 changed something still in force, the later decision is kept and says so below: a Quick look now keeps main's six-clip result (ADR 72 kept none). *Superseded by ADR 144 (spec #433):* a Quick look keeps no main result.

## How the words are scored

What the Bench scores, a whole played Test clip, and how it measures First shown and Final from what Phones showed, is ADR 143. This section is how it scores the words: the headline and the numbers beside it are scored on the Transcript, the session's Saved lines, each with its Temporary voice and when it was said. Names and tools are those of published tests of many-speaker meeting transcription, so our numbers mean what theirs mean: CHiME-8 and NOTSOFAR rank by tcpWER with tcORC-WER beside it, scored per meeting with MeetEval (`docs/research/meeting-transcription-test-methodology.md`).

**The headline is tcpWER.** For each Test clip, every Temporary voice is paired with the Answer key person it fits best. A word counts as wrong if it was misheard, missed, extra, or credited to the wrong person. A word counts as right only if the Transcript places it within 5 seconds of when the Answer key says it was spoken. The score is wrong words as a share of the words really said. Each Test clip is scored on its own, and a Scenario's score is the average of its clips, so every clip weighs the same. *Superseded by ADR 144 (spec #433):* a Scenario's headline pools all its clips' words, all their wrong words as a share of all the words really said, so a longer clip weighs more.

**tcpWER is exact for any number of people and voices.** MeetEval refuses more than 20 speakers by tcpWER and more than 10 by tcORC-WER, and the first real hearings gave Transcripts of 12 to 21 Temporary voices from 6 to 8 Phones. MeetEval's own note says those limits catch mistaken input, not that the scores stop meaning anything. So the Bench builds tcpWER from MeetEval's own parts, with the same settings as MeetEval's tcpWER, leaving out only the refusal. Pairing voices with people is the Hungarian algorithm, which takes moments at any number. On 300 random clips within the limits it gave the same pairing and the same counts as MeetEval's tcpWER.

**Beside the headline**, to explain it:

- **greedy tcORC-WER**, the same score whoever said the words, and the gap between the two, the **wrong-person** share. Exact tcORC-WER grows about fourfold with each voice (23 s at 7 voices on a made-up 2-minute clip), so it would take minutes to hours on a real clip. Greedy tcORC-WER is MeetEval's own fast reckoning of the same measure. It starts from tcpWER's pairing and only improves on it, so it is never above tcpWER and never below exact tcORC-WER; on made-up clips it read 3 to 6 words in 360 above exact. It too is built from MeetEval's parts without the refusal, and matched MeetEval's greedy tcORC-WER on the same 300 clips.
- **missed**, **extra** and **misheard** words, with **Overheard** words counted apart within extra: extra words that match a word someone else said at that moment.
- **short-reply credit**, reported but not limited (spec #400): the share of the Answer key's turns of 1 s or less whose words are all in the Transcript in the Temporary voice tcpWER pairs with their speaker, right or misheard. Crediting by voice is weakest on them. A turn whose words the clean-up drops entirely, such as "mm", isn't counted, and a Scenario with no short replies shows no score rather than 0.
- **Translation closeness**, in a translated run only, reported but not limited: chrF against the clip's reference translation, Opus's Korean of the Answer key (#532), with the all-at-once ceiling beside it, Haiku's Korean of the Answer key all at once against the same reference (#533), and between them the live translation of the true words, the Answer key played into Bubbles as said and translated live (#534), as ADR 143 says.
- **voice changes** and **the last voice change**, reported but not limited (ADR 100, spec #400): how often a shown Saved line's voice changed, per 100 Saved lines, and how long after a line was first shown its voice last changed, measured from what Phones showed (ADR 143).

Before comparing, both the Transcript and the Answer key go through the standard English text clean-up CHiME-8 uses: lowercase, no punctuation, numbers and spellings written one way, filler sounds like "um" dropped. Scores are computed from MeetEval. Only the Overheard count, short-reply credit, and First shown, Final, Erasure and voice changes (ADR 143), are our own code.

**Only the headline, First shown and Final (ADR 143) are marked** as moves beyond or within what the Test clips can tell apart. A move is a **Real move** when the 95% confidence range of the per-clip difference between the branch and main excludes zero; the number of Test clips sets how small a move can be told apart (ADR 140). The other numbers are shown without a mark. *Superseded by ADR 144 (spec #433):* no move is marked; Real moves are gone.

**A clip that can't be scored doesn't stop the run.** It is listed as not scored, with why, as a clip without a usable Recorded hearing is, and the traceback is printed. *Superseded by spec #561:* a clip that can't be scored is a bug in scoring, and it stops the run with the error, keeping nothing, so the bug gets fixed rather than worked around; nothing is ever listed as not scored. A Recorded hearing that refuses to replay stops the run at that clip too.

## The branch is compared with main's newest result

*Superseded by ADR 144 (spec #433):* this whole section, down to "Who does what inside the Bench". A Bench run plays only its own checkout, a run on main is allowed, and each run writes one results file it never reads back; an agent compares two runs by reading their files.

A full Bench run plays only the branch and compares it with **main's newest result**: main's side of the newest full run, kept on the Mac, that played main's code beside a branch, by `--with-main` or because no usable main result existed, identified by main's commit. The glossary names it Main's newest result. The Summary names that commit, how many commits main has gained since, and their titles. Counting and listing those commits is the Surroundings port's job, since it already knows the branch and main's latest commit. The agent reads the titles and judges whether any of them could have moved a score.

**`--with-main`** is an option on a full run and on a Quick look. It plays main's current code from main's own checkout beside the branch, and keeps main's result for the next run. Without it, main is played only when there is no usable main result.

**A Bench run on main is refused**, a full run or a Quick look, with or without `--with-main`, at start-up: "A Bench run compares a branch with main: run it on a branch." There is no change on main to compare, and main's newest result always comes from main's side played beside a branch, from a clean checkout of main's latest commit, so it never depends on what a checkout of main holds.

**"No usable main result" means only:** none is kept, it was made on another Test clip set, its results file is in an older layout, or its results file lists other Measures than the current code's. A results file that can't be parsed counts as an older layout. Then main is played and the Summary's **first line** says why (a Quick look's second line; see below). The run never stops to ask.

**Only main's side played beside a branch counts as main's newest result**, and only with no clip of main's left unheard. A branch's scores never count as main's. A run that names a Card always plays main beside the branch and keeps nothing.

Main and the branch are still compared clip by clip on the same Test clips for Real moves, so a Real move means what it meant before.

### The results file is read strictly, by one owner

A run's results file has one layout, carrying a layout version number and the list of Measures the code that wrote it scores, and is written once. A kept result is read only when both its layout number and its **list of Measures** match the current code's; otherwise it is unusable, main is played, and the Summary says which of the two it was. A kept result is never read by a version of the code with other Measures, as ADR 131 assumes for the Front desk's asks. A branch that adds or removes a Measure therefore plays main once; its run keeps main's result in the branch's list, which that branch's later runs reuse.

One module owns the results file's layout: it writes the file and reads main's side back from one, so a change to the layout is one change in one place. Main's newest result is decided in one module of its own: finding it among earlier runs' Reports, judging whether it is usable and why not, and wording why main was played and how far behind main it is. Neither is Sides, although Sides is the one that uses main's newest result: the results file lays out Findings' types, and Findings takes Sides' types, so inside Sides the imports would go in a circle. The run's start-up decides whether main is played and hands Sides either main's newest result or main's latest commit.

### Main's live answer is still read by Measure name

When main is played, main's own checkout answers in writing for the branch's code to read, and that code is often not the code that wrote the answer: a branch that adds a Measure reads main's answer from code that doesn't have it yet. How that answer is written and read is known to one module, Sides' playing of a side in a checkout, and shares nothing with the results file's layout. Main's live answer is read by Measure name:

- A Measure the branch's code knows and main's answer lacks is **not measured** on main, and each Test clip's result says which of its Measures weren't. Main's column shows "—" for it, and main's Summary line says which Measures main doesn't measure yet.
- If a Measure main lacks decides a Real move (the headline, First shown or Final), the Summary says no Real move can be judged on it until it is on main; the other is judged as usual.
- A Measure main's answer has and the branch's code doesn't know is left out.
- A live answer from main's side that can't be read at all is a Bench bug and stops the run.

**When main's code can't play the branch's Test clip set, the branch is shown alone** (#414). Main is played on the set the branch names (ADR 140), so a branch that remakes the set, as one adding a Scenario must, hands main a set its recipes don't describe, and main's own Bench stops. The run then goes on without main: the Summary's first line says main wasn't played and gives main's own Bench's last words, every figure is the branch's against "—" for main, no Real move is judged, each limit is still marked, and nothing is remade or kept as main's newest result. Main is compared again once the branch merges and main's code names the set. Before, every Bench run on such a branch stopped, so the change that added a Scenario, and every change after it on the same branch, could never be scored.

## Who does what inside the Bench

Playing a Test clip from its Recorded hearing and scoring it is a part of the Bench rather than a twelfth module (ADR 102): the Bench is its only user and its tests enter through the Bench (ADR 150). Playing a clip back is the Bench's `replay/` base folder, which Hearings remaking (stage 2) and the Bench run (stage 3) both use, and the Measures and scoring are the Bench run's (ADR 152, #583, which supersedes this part's earlier name, Replaying).

Inside Replaying, **Sides** plays both sides: it plays the branch here and main from main's own checkout through the Surroundings port, or shows main's newest result when it is handed one, and remakes stale Recorded hearings on rented GPUs when the run may rent (ADR 141). Remaking belongs to Replaying so that Sides can remake. *Superseded by ADR 144 (spec #433):* there are no Sides: playing here plays this checkout's code, and remaking is its own command, `scripts/bench remake-hearings`, on one rented GPU.

**Findings** works out everything a run found (fresh scores, comparisons with main, Real moves, what wasn't scored and why), so a new Measure is one edit. The Summary and the Report only lay out what Findings hands them. *Superseded by ADR 144 (spec #433):* Findings no longer compares with main or marks Real moves.

## Runs take turns

One full Bench run plays at a time and the rest wait, first come first served. Quick looks take turns in a lane of their own and never wait behind a full run. Two full runs side by side push the 8 GB Mac into swap, and both finish later than if they had taken turns. *Superseded by spec #443:* every Bench run, a Quick look or a full run, takes turns in one lane, so only one plays at a time on a Mac, and a run that is waiting says so. *Superseded by spec #561:* the lane is one lock the system frees however a run ends, so a run waiting behind another plays once it ends, but which of several waiting runs plays next is not promised: first come first served is gone.

## The Quick look

*Superseded by ADR 144 (spec #433):* this section's six clips and its rules for main. A Quick look, `scripts/bench`, plays the first 3 Test clips of each Scenario, `scripts/bench --full` the first 10, neither rents, and neither has anything to do with main.

While trying ideas, an agent takes a **Quick look**: the first Test clip of each Scenario, the same six every time, in about a minute. It is a full run's machinery over that smaller choice of clips: one run, with the same Report, results file layout, Findings, Summary and Main's newest result, and the results file records which clips the run chose. Its Summary words every move as a hint, never marks a Real move, because six clips can't reach the 95% confidence a Real move needs, and says how many Scenarios got better. It stops rather than rent a GPU when a Recorded hearing is stale: it never remakes or rents.

A Quick look follows a full run's rules for main: it reuses main's newest result for its six clips, from a full run or a Quick look, and takes `--with-main`. This replaces old ADR 72's "a Quick look's scores are never kept": a Quick look that played main's code keeps main's result for the next Quick look. A full run never reads a Quick look's result, since it holds only six clips; both Reports sit side by side, and a full run tells them apart by the clips each records. A Quick look opens and closes with "a hint, not a verdict", which must stay its first line (#116), so its line saying why main was played is **second**, unlike a full run's first.

## When the Bench is run

Agents run the Bench when they judge their change could move a score or what it spends. When one is run, the pull request shows its Summary on the change's final code, with its author's judgment of the trade beneath it (ADR 140), and never a Quick look's numbers. Nothing passes or fails: the owner judges at merge. When to take a Quick look and when a full run is in CLAUDE.md; `scripts/bench --help` lists the commands. *Superseded by ADR 144 (spec #433):* the pull request shows the change's before and after for each Scenario, from two Quick looks or two full runs.

We chose this whole arrangement because a branch run spent about 12 minutes on the Mac, half of it replaying main's unchanged code, and nothing gave an answer while working. Comparing with main's newest result, a run takes about 7 minutes, and a Quick look about one (`docs/research/the-bench-on-the-macs-cores.md`, #113). Replays from Recorded hearings are identical to the last digit, so old ADR 22's reason for never keeping main's scores, that several-Phone scores wobbled from run to run, is gone.

## Considered options

- **Old ADR 72's label: keeping each side's scores under the contents of every code file the replay loaded, its library versions and the Test clip set's fingerprint, and reusing main's scores kept under that label when it matched main now.** Replaced by main's newest result. It was exact with no hand-kept list, but it decided where every Bench module could live: every module had to know which process imported it, a module existed only so Replaying imported nothing else, a re-export table existed only so a side's label didn't hold the rest of the Bench, and Replaying could not load Renting, so the Card was placed below every module. That is why those placements held until spec #359; ADR 102 now holds that no module is placed or split only so another process won't load it.
- **Replaying main automatically whenever main had moved since its newest result.** Tried and found too eager: most commits to main can't move a score, yet each cost a replay of main. The agent judges from the listed commits instead, and main is played automatically only when there is nothing usable to compare with.
- **Keying kept scores by main's commit alone, replaying on any change** (rejected by old ADR 72 because every docs merge would cost a replay). Main's newest result is identified by its commit, but a newer main doesn't force a replay; the listed commits let the agent judge.
- **A hand-kept list of the folders that can move a score.** Rejected: bookkeeping that goes stale, and one miss merges a score-moving change with no scoreboard.
- **Old ADR 75's tolerant reading of every past results file,** by any version of the code. Retired: it needed the results file written twice and a 138-line reader for a layout only days old, and four modules knew the layout.
- **Reading kept results by Measure name**, as main's live answer is, so a kept result with another list of Measures is still reused. Tried in review, rejected by the owner: spec #359 removes all cross-version reading of kept results; a branch adding a Measure plays main once.
- **A layout version stamp alone.** Rejected: a new Measure would then crash the reader, or need tolerant reading again. The list of Measures is checked too.
- **Reading main's live answer strictly.** Rejected: a Measure added on a branch could not be judged until it reached main. Playing main again, or renting, when its answer lacks a Measure was rejected too: main's code still can't measure what it doesn't have.
- **The results file's owner inside Sides,** as spec #359 first said. Rejected: the imports would go in a circle (above).
- **A run on every pull request.** Retired: it contradicted the Bench being paused, and agents can judge when a change could move a score or spend.
- **Only full Bench runs, with no few-clip mode** (owner, #105). Replaced: even at about 7 minutes a run is too slow, and takes too much of the shared Mac's memory, for trying ideas; a Quick look is labelled a hint and never judges a merge.
- **Two full runs side by side, or a fifth clip player.** Rejected: swap on the 8 GB Mac; a fifth player saves about 35 seconds.
- **Renting a machine to replay faster.** Rejected for now: reusing main's newest result makes it unnecessary. *Superseded by ADR 144 (spec #433):* with no main to replay, a run replays only its own checkout.
- **A 1-second time tolerance, because Voicewell is live.** Rejected: the tolerance compares when a word was said with where the Transcript places it, not when it was shown, so a tight one doesn't reward speed. It would count small timing slips, such as one in the Answer key's own word times, as a missed word plus an extra one. Final is scored on its own (ADR 143).
- **A words-only headline (tcORC-WER).** Rejected: it doesn't test the right person, which ADR 100 puts first.
- **Pooling every clip's words into one Scenario score.** Rejected: the Real move works clip by clip, so the score it marks is the per-clip average. *Superseded by ADR 144 (spec #433):* pooling is chosen, as there is no Real move.
- **Scoring Live lines too.** Left for when Live lines show on the Phone page.
- **A real-move mark on every number.** Rejected: at 95% about one number in twenty would be marked by luck alone. *Superseded by ADR 144 (spec #433):* no number is marked.
- **Our own scoring code.** Rejected: MeetEval already computes the headline and its breakdown.
- **Exact tcORC-WER up to 10 voices and greedy past that.** Rejected: clips in one Scenario would be scored two ways, and exact is already too slow from about 8 voices.
- **Asking MeetEval to raise its limits.** Worth doing, but the Bench can't wait for it, and exact tcORC-WER would still be too slow.
- **Merging voices before scoring so fewer reach MeetEval.** Rejected: it changes what is scored, as a person split into two voices would no longer cost the second voice's words.

## Consequences

- Splitting one person into two Temporary voices costs the second voice's words. Merging two people into one costs the words of whoever is left unpaired.
- Greedy tcORC-WER can read a little high, so the wrong-person share can read a little low. Neither is marked.
- Changing the headline, the tolerance or the clean-up makes old scores incomparable, so it needs a new ADR. Upgrading MeetEval means checking that the parts the Bench builds from still give what MeetEval's own tcpWER and greedy tcORC-WER give.
- Adding, removing or renaming a Measure, or changing the results file's layout, makes every kept main result unusable, so the next full run and the next Quick look each play main and say why. A branch that adds a Measure shows "—" on main's side for it when main is played, until it is merged. *Superseded by ADR 144 (spec #433):* no kept result is read back.
- Main's newest result may be behind main; the Summary says by how much, and `--with-main` is the agent's remedy. *Superseded by ADR 144 (spec #433):* there is no main's newest result.
- A kept Recorded hearing that refuses to replay is found only by playing, so its run gives its turn up while GPUs remake it and waits for another turn to play it again: other runs never wait on a remake, at the cost of that run's turn not being one for the whole run. *Superseded by ADR 144 (spec #433):* a Bench run never rents; it stops and names `scripts/bench remake-hearings`.
- Whether the Quick look's six clips point the same way as a full run is unchecked until about ten tuning pull requests have kept both sides (#121). *Superseded by ADR 144 (spec #433):* the Quick look is 3 clips of each Scenario, and a full run's 10 include them.
