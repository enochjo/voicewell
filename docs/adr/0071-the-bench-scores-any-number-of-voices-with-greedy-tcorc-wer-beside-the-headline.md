# 71. The Bench scores any number of voices, with greedy tcORC-WER beside the headline

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 66, whose tcORC-WER becomes greedy tcORC-WER; the rest of ADR 66 stands.

The first real hearings (#78) gave Transcripts of 12 to 21 Temporary voices from 6 to 8 Phones, and the Big table has 12 people. MeetEval refuses to score more than 20 speakers by tcpWER and more than 10 by tcORC-WER, so the Bench crashed at scoring. MeetEval's own note on these limits (`doc/num_speaker_limits.md`) says they are there to catch mistaken input, not because the scores stop meaning anything, and offers no setting past them.

**tcpWER stays exact, for any number of people and voices.** Pairing voices with people is the Hungarian algorithm, which takes moments at any number. The Bench builds tcpWER from MeetEval's own parts, with the same settings as MeetEval's tcpWER, leaving out only the refusal. On 300 random clips within the limits it gives the same pairing and the same counts as MeetEval's tcpWER.

**Beside it, greedy tcORC-WER replaces tcORC-WER.** Exact tcORC-WER grows about fourfold with each voice. On a made-up 2-minute clip of 360 words it took 0.4 s at 4 voices, 6 s at 6 and 23 s at 7, so a real clip of 8 or more voices would take minutes to hours, refusal or not. Greedy tcORC-WER is MeetEval's own fast reckoning of the same measure ("Fast Greedy Approximation of tcORC WER" in its README). It starts from tcpWER's pairing and only improves on it, so it is never above tcpWER, and never below exact tcORC-WER. On the same made-up clips it was 3 to 6 words of 360 above. It too is built from MeetEval's parts without the refusal, and matched MeetEval's greedy tcORC-WER on the same 300 clips. The results file and summary name it greedy tcORC-WER, its standard name, and the wrong-person share is tcpWER less greedy tcORC-WER.

**A clip that still can't be scored doesn't stop the run.** It is listed as not scored, with why, as a clip without a usable Recorded hearing is, and the traceback is printed.

## Considered options

- **Exact tcORC-WER up to 10 voices and greedy past that.** Rejected. Clips in one Scenario would be scored two ways, and exact is already too slow from about 8 voices.
- **Asking MeetEval to raise its limits.** Worth doing, but the Bench can't wait for it, and exact tcORC-WER would still be too slow.
- **Merging voices before scoring so fewer reach MeetEval.** Rejected. It changes what is scored: a person split into two voices would no longer cost the second voice's words (ADR 66).

## Consequences

- Greedy tcORC-WER can read a little high, so the wrong-person share can read a little low. Neither is marked as a real move (ADR 66).
- Upgrading MeetEval means checking that the parts the Bench builds from still give what MeetEval's own tcpWER and greedy tcORC-WER give.
