# 211. A turn is heard through up to three Phones

Once a turn ends, both speech models hear it through up to three Phones, those on which it stood out most from the quiet, and Haiku is given every hearing. So more Phones in a room mean better captions, though none of them has to be in the right place.

One Phone per turn was tried first, chosen by how loud the turn was, then by how sure the live model was. The loudest is often not the best: one sentence was gibberish on three Phones and nearly perfect on a quieter fourth. No rule we tried picked the best Phone reliably, but Haiku can tell sense from noise. In three rooms, given where each turn truly began and ended, readers of a translation got the gist of 94% of turns this way, against 87% through one Phone, and of 80% against 57% where Khmer was spoken.

Phones are lined up only by when their sound arrives, so each hearing takes in 0.2 seconds more on both sides. The cost is up to three times the work for the GPU at each pause.
