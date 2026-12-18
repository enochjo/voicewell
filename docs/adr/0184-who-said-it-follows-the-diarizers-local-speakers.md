# 184. Who said it follows the Diarizer's Local speakers

**Status:** Decided by the owner on 18 December 2026; not built yet. Until it is, the app works as ADRs 164, 176, 177, 181 and 183 describe.

Who said each word follows the Diarizer's Local speakers: the people it tells apart in one Phone's audio, each kept in its own slot, in order of first speaking, for the whole Recording. A Local speaker is taken as one person on its Phone. Voiceprints are pooled over everything a Local speaker has said and used for three jobs only: to link Local speakers on different Phones that are one person, to recognise a Group's Enrolled voices, and to catch a Local speaker that has drifted to someone else. They no longer decide each Turn on its own. Every heard word goes to the Local speaker the Diarizer finds likeliest at that moment; none is dropped for lying far from a Turn. A new Voice appears only when a new Local speaker sounds like no one already known, and short speech never makes one: it belongs to its Local speaker. Two Local speakers on one Phone at once are never one person; on different Phones they can be. An Enrolled voice is matched on sound alone, with no allowance for being in the Group. Where Phones hear one person, each moment's words come from the Phone that hears them most clearly.

A name is always the best guess from everything heard so far, and changes whenever the evidence does, with no fixed window. In practice a change is a Merge: a whole Local speaker found to be someone already known, its earlier lines renamed. A new Metric counts the name changes a reader sees. The one number left, how much speech a Local speaker needs before it is compared, is a Coefficient learned from the Clips (ADR 181), not set by hand.

This replaces deciding each Turn's Voice once, from its own voiceprint, against the Clustering threshold. Gone with it: the Clustering threshold, the speaker scorer's two scorers and the penalized choice of their inputs (ADR 183), the Merge switch, and the rule that drops a word more than 0.5 s from any Turn. The word scorer, the Diarizer and the voiceprint model are unchanged.

We chose this because tuning the old way had stopped paying (PR 1016, not merged), and its fault is structural. On the 10 Clips one Speaker showed as a median of 8 Voices, and 91% of the extra ones began from a Turn under 1 s, whose voiceprint is too fuzzy to tell anyone by. Taking each Phone's Local speaker as the person, and nothing else, showed 1 Voice for 1 Speaker and 2 for 2, Coverage up by 9 to 20 points, Purity held near 99%, and no Local speaker drifting to someone else within a Clip ([measurement](../research/trusting-each-phones-local-speakers.md)). The literature agrees: the closest published system to ours links a neural diarizer's local speakers by voiceprints pooled over long speech and keeps short speech out of building people; nobody drops a word; and combining devices works best moment by moment, not by voting on finished labels ([overview](../research/how-others-decide-who-said-what.md)).

## Considered options

- **Keep deciding each Turn by its voiceprint, and tune its inputs.** Rejected: PR 1016 fitted the inputs research suggests, and 2-speaker Clips split more while 1-speaker Clips gained a little.
- **Trust the Diarizer's slots with no voiceprint check.** Rejected: ADR 77 turned this down because the Diarizer's memory "splits or swaps speakers over a long session". It gave no measurement; its Clips then had tables of 6 to 8 people. Our Clips can't show long sessions either, so the pooled voiceprint is kept as the check.
- **A "people keep talking" belief that smooths names over time.** Left out: the Diarizer already does this within a Phone, and with a neural diarizer in front, published work learned it to zero or switched it off.
- **A fixed window, such as 2 s, after which a name can't change.** Rejected as a hand-set cutoff: look-ahead buys little, and what fixes confusion is re-sorting with all the evidence.
- **Haiku rereading the words to correct who said them.** Parked until this is built and measured: the gains are from 2-person calls, offline, and an untuned model made things worse.

## Consequences

- **Success** on the Diarization benchmark is a change too big to be noise on 10 Clips: 1 to 2 Voices for 1 Speaker, about half as many words never shown, and Purity held. The Test set is not grown.
- **Long sessions are untested.** The Clips last about 2 minutes. If Local speakers do swap over an hour, the pooled voiceprint check is what catches it, and it may first show in real use rather than on the Benchmark.
- **Up to 8 Local speakers per Phone**, the Diarizer's limit (`nvidia/Nemotron-3-Diarization` model card: "handles up to eight speakers"; our Stored model outputs carry 8 chances per frame). More than 8 people talking within one Phone's hearing is accepted as rare; splitting a slot that holds several people, as eDIAR does, is the known remedy.
- **Names a reader sees can change later**, including in past Bubbles. No study has measured how readers take this; the new Metric does.
- **2 phones is the least proven part**: Local speakers were stable on each Phone of the Clips, but linking them across Phones has not been measured.
- **Speech the Diarizer never marks** (16 to 19% of speaking time) is untouched; it is the next thing to look at.
