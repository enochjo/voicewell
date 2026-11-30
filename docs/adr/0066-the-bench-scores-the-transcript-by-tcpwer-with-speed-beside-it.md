# 66. The Bench scores the Transcript by tcpWER, with speed beside it

**Status:** Today's approach, open to change by a new ADR (ADR 61). ADR 71 replaces its tcORC-WER with greedy tcORC-WER. ADR 76 replaces ADR 60, which it scores for, and turns its speed into limits judged on what a reader sees, Live lines included; how the Bench measures them is still open.

ADR 60 judges Voicewell first by the right words from the right person, then by speed. The Bench measures both on each Scenario's Test clips, played from Recorded hearings, using the names and tools that published tests of many-speaker meeting transcription use.

What is scored is the Transcript: the session's Saved lines, each with its Temporary voice and when it was said. Live lines and Bubbles are not scored. Live lines end with the same final words as their Saved lines (ADR 13), and Bubbles add cleaning and translation.

**The headline is tcpWER.** For each Test clip, every Temporary voice is paired with the Answer key person it fits best. A word counts as wrong if it was misheard, missed, extra, or credited to the wrong person. A word also counts as right only if the Transcript places it within 5 seconds of when the Answer key says it was spoken. The score is wrong words as a share of the words really said. Each Test clip is scored on its own, and a Scenario's score is the average of its clips, so every clip weighs the same.

**Beside the headline**, to explain it:
- **tcORC-WER**, the same score whoever said the words, and the gap between the two, the **wrong-person** share
- **missed**, **extra** and **misheard** words, with **Overheard** words counted apart within extra: extra words that match a word someone else said at that moment

**Speed** is how long after a word is spoken it becomes final, shown as the typical delay and the slowest one word in ten. It is measured on the audio's own clock, for the words the headline counts as right. That is the delay that settings add, such as the window (ADR 13) and picking's wait before showing a second speaker (ADR 17). The GPU's own working time is left to the live replay (ADR 22).

Before comparing, both the Transcript and the Answer key go through the standard English text clean-up that CHiME-8 uses. It lowercases, strips punctuation, writes numbers and spellings one way, and drops filler sounds like "um". Scores are computed with MeetEval, the open tool CHiME-8 and NOTSOFAR score with. Only the Overheard count and speed are our own code.

Only the headline and speed are marked as moves beyond or within what the Test clips can tell apart. A move is real when the 95% confidence range of the per-clip difference between the branch and main excludes zero (ADR 63). The other numbers are shown without a mark.

We chose this because CHiME-8 and NOTSOFAR rank by tcpWER with tcORC-WER beside it, scored per meeting with MeetEval (`docs/research/meeting-transcription-test-methodology.md`). Using their names, clean-up and tool means our numbers mean what theirs mean.

## Considered options

- **A 1-second time tolerance, because Voicewell is live.** Rejected. The tolerance compares when a word was said with where the Transcript places it, not when it was shown, so a tight one doesn't reward speed. It would count small timing slips, such as a slip in the Answer key's own word times, as a missed word plus an extra one, moving the headline for reasons a reader never sees. Speed is scored on its own.
- **A words-only headline (tcORC-WER).** Rejected. It doesn't test the right person, which ADR 60 puts first.
- **Pooling every clip's words into one Scenario score.** Rejected. The real-move mark works clip by clip, so the score it marks is the per-clip average.
- **Scoring Live lines too.** Left for when Live lines show on the Phone page (Renting). The brief doubling owners saw on Live lines (ADR 17) isn't scored until then.
- **A real-move mark on every number.** Rejected. At 95% about one number in twenty would be marked by luck alone.
- **Our own scoring code.** Rejected. MeetEval already computes the headline and its breakdown.

## Consequences

- Splitting one person into two Temporary voices costs the second voice's words. Merging two people into one costs the words of whoever is left unpaired.
- Changing the headline, the tolerance or the clean-up makes old scores incomparable, so it needs a new ADR.
- Speed needs the time each word became final from the replay, as well as its words.
