# 230. CTC hears each sound once

CTC 300M can lose a whole clear sentence. The cause is in the model, which can't decide which language it hears. It writes a letter only where that beats writing nothing. When it wavers between English and Arabic, each letter's chance is split between two scripts, and nothing wins moment after moment. Meta's own code does the same.

It used to hear each sound twice, once with a faint hiss, and the fuller hearing counted. On ordinary speech that did harm: 7.5% of letters wrong in 193 whole sentences, against 6.6% when it hears once. It also doubled the work.

We also tried reading an earlier layer of the model. It brought most lost sentences back, but wrote words for Arabic, which no session hears.

Where CTC writes nothing, the LLM isn't asked and the turn goes. From an empty draft LLM 300M made up words for silence, noise and coughs. That holds for every Size now. For CTC 1B and larger it is inferred, not tried. There the LLM could write only about 12 letters before it was stopped, so at most a short reply is lost.

The cost is that sentences sometimes go missing. That was 21 of 55 cuts of one 1961 broadcast, 0 of 193 whole ordinary sentences, and 2 of 100 openings of 1 to 2 seconds. These figures are for CTC 300M's draft in 8 bits on a Mac, before the LLM. Strong accents weren't tried.
