# 211. A turn is heard through up to three Phones

Once a turn ends, both speech models hear it through up to three Phones, those on which it stood out most from the quiet, and Haiku is given every hearing. So more Phones mean better captions.

One Phone per turn was tried first, chosen by loudness, then by how sure the live model was. No rule picked the best Phone reliably, but Haiku can tell sense from noise. In three rooms, given where each turn truly lay, readers of a translation got the gist of 94% of turns this way, against 87% through one Phone, and of 80% against 57% where Khmer was spoken.

Phones' sounds may arrive half a second apart. So the turn's sound is slid up to 0.6 seconds either way along the other Phone's, comparing how loud 20 bands are, 50 times a second. Where they are at least 0.5 alike, both heard the same speech, and the other hearing is cut there. Otherwise it isn't used. In the recorded rooms, 2262 of 2264 pairs of Phones passed, and the lag was right to 0.02 seconds in 99%. Of different speech, 1% passed in two-second turns, 4% in one second and 14% in half a second. Overall loudness and the raw waveform did worse.

The cost is up to three times the work for the GPU at each pause, and about a millisecond of a CPU core for each pair compared.
