# 230. CTC hears each sound once

CTC 300M can lose a whole clear sentence, when it wavers between two scripts and neither beats writing nothing. Meta's own code does the same. That was 21 of 55 cuts of one 1961 broadcast, and 0 of 193 whole ordinary sentences. We accept it.

Tried and dropped:

- **Hearing each sound twice, once with a faint hiss.** On ordinary speech 7.5% of letters were wrong, against 6.6% when it hears once, for double the work.
- **Reading an earlier layer of the model.** It brought most lost sentences back, but wrote words for Arabic, which no session hears.
- **Asking the LLM when CTC writes nothing.** LLM 300M made up words for silence, noise and coughs. For CTC 1B and larger this is inferred, not tried.
