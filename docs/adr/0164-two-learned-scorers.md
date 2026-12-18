# 164. Two scorers, learned from the Reference, decide who said it and which word

Two logistic regressions decide what the Transcript says, both fitted on the Training set's Reference. The speaker scorer asks of each Turn whether it was said by the same Speaker as each Voice so far and each other Phone's Turn at that moment; the Turn joins the likeliest Voice when that chance clears the Clustering threshold, and otherwise starts a Voice of its own. Later, two whole Voices are merged by the same kind of question, and the smaller's lines are renamed with their words as they were. The word scorer lines up every Phone's words in each person's row and shows the likeliest choice at each spot: a spelling heard or silence.

We chose this so who said it and what was said are taught from what was really said.

Since ADR 181, the speaker scorer is fitted on the Test set, not the Training set, and starts bare: likeness alone, with no Merge of whole Voices by sound. Superseded for the word scorer by ADR 187: it is fitted again on the Test set by scripts/fit-scorers, for the lowest Word error rate, and its Drowned word is gone. Since ADR 183, the speaker scorer is two scorers whose inputs a penalized fit chooses.

ADR 184, decided and not yet built, replaces the speaker scorer: who said it will follow each Phone's Local speakers, with pooled voiceprints linking them, and a word is never dropped for lying far from a Turn. The word scorer stays.
