# 214. Haiku suggests what was said, and the sound decides

The speech models know what a turn sounded like, and the Translator knows what people say. Here it was Haiku (ADR 226). At the end of each Phrase (ADR 233):

1. CTC writes it down through up to three Phones, once in each language's letters. The LLM corrects the clearest Phone's drafts that fit within 100 nats of the best.
2. Both models score how well each hearing fits the sound. The best-fitting language is taken, counting how each fitted what that Voice said before, up to 50 nats.
3. The Translator suggests three readings of the turn so far, or none for a cough.
4. Both models score their newest Phrase. A reading wins unless it fits worse than the best hearing by over a nat a letter.

What wins is what was said, for everyone. Below minus a nat a letter it ends in "(?)", which marked 14 of 18 badly misheard turns, and 7 of 126 others.

With true cuts, letters wrong fell from 12.7% to 8.2%. Unchecked, Haiku made "Ninety dollars" into "Ninety dollars, that's what we need to pay".

Tried and dropped:

- Averaging Phones letter by letter.
- Letting Haiku choose the language.
- Six readings.
- CTC with no turns, as it drops what isn't in the language it settles on.
- Letting Haiku think, which got 7.1% wrong but changed captions five seconds after they were read.

It costs another question each turn.
