# 214. Haiku suggests what was said, and the sound decides

The speech models know what a turn sounded like, and the Translator knows what people say. Here it was Haiku (ADR 224). At each pause:

1. CTC writes the turn down through up to three Phones, once in the letters of each language spoken. The LLM corrects the clearest Phone's drafts wherever it hears something else.
2. Both models score how well each hearing fits the sound. The best-fitting language is taken, after adding up how much worse each language fitted all that Voice said before, up to 50 nats.
3. The Translator suggests three readings in it, or none for a cough, which then goes.
4. Both models score those too. A reading wins unless it fits worse than the best hearing by over a nat a letter.

What wins is what was said, for everyone. Below minus a nat a letter it ends in "(?)", which marked 14 of 18 badly misheard turns, and 7 of 126 others.

With true cuts, letters wrong fell from 12.7% to 8.2%. Unchecked, Haiku made "Ninety dollars" into "Ninety dollars, that's what we need to pay".

Tried and dropped: averaging Phones letter by letter; letting Haiku choose the language; six readings; CTC with no turns, as it drops whatever isn't in the language it settles on; and letting Haiku think, which got 7.1% wrong but changed captions five seconds after they were read.

The cost: another question each turn.
