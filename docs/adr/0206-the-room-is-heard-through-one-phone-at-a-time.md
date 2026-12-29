# 206. The room is heard through one Phone at a time

A session listens through the Ear, the Phone on which speech stands out most from the quiet over the last 15 seconds. It changes only for one that is 4 dB clearer, or when the Ear falls silent or falls behind.

Every Recording has its own Diarizer. A turn that ends on another Phone counts unless other Phones' turns already cover a fifth of it with the same speech. If the speech differs, only time in which the other Phone heard two people at once counts as covered.

As Phones may be half a second late, the turn's sound is slid up to 0.6 seconds along the other Phone's, comparing how loud 20 bands are. Where they are at least 0.5 alike, both heard the same speech.

The words and the voice are then taken through up to three Phones, those the turn stood out most on, and the clearest judges what fits (ADR 214).

Blending the Phones into one sound was tried first. It gave 83% of turns to the right voice, against 100% through one Phone.

We accept three costs. When people talk at once, a turn may show twice or be lost. When a Phone hears only part of a sentence, that part may show twice. Speech that no Diarizer marks gets no caption.
