# 164. Two scorers, learned from the Answer key, decide who said it and which word

Two logistic regressions decide what the Transcript says, both fitted on the Fitting clip set's Answer key. The speaker scorer asks of each Diarizer turn whether it was said by the same person as each Temporary voice so far and each other Phone's turn at that moment; the turn joins the likeliest voice when that chance clears the join dial, and otherwise starts a voice of its own. Later, two whole voices are joined by the same kind of question, and the smaller's lines are renamed with their words as they were. The word scorer lines up every Phone's words in each person's row and shows the likeliest candidate at each spot: a spelling heard, silence, or a Drowned word.

We chose this so who said it and what was said are taught from what was really said.
