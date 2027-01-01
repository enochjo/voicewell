# 214. Haiku suggests what was said, and the sound decides

The Translator knows what people say, and the speech models know what a turn sounded like. So it suggests readings, and one wins only if it fits the sound. With true cuts, letters wrong fell from 12.7% to 8.2%. Unchecked, Haiku made "Ninety dollars" into "Ninety dollars, that's what we need to pay".

Tried and dropped:

- Averaging Phones letter by letter.
- Letting Haiku choose the language.
- Six readings.
- CTC with no turns, as it drops what isn't in the language it settles on.
- Letting Haiku think, which got 7.1% wrong but changed captions five seconds after they were read.
