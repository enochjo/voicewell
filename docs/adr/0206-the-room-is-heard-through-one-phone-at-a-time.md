# 206. The room is heard through one Phone at a time

A session listens through the Ear, the Phone on which speech stands out most from the quiet over the last 15 seconds. It changes only for one 4 dB clearer and 2 seconds old, or when it stops or falls behind.

Every Recording has its own Diarizer, and cuts the same talk into Phrases at its own moments. So what others cover with the same speech is taken off, and the rest counts if it lasts half a second. It waits while the Ear still hears all of it. If the speech differs, it is dropped only when the other Phone heard two people at once for a fifth of it.

As Phones may be half a second late, the Phrase's sound is slid up to 0.6 seconds along the other's, comparing how loud 20 bands are, where both have sound. Where they are at least 0.5 alike, both heard the same speech.

The words and the voice are taken through the three Phones it stood out most on, and the clearest judges what fits (ADR 214).

Blending the Phones into one sound gave 83% of turns to the right voice, against 100% through one Phone.

We accept three costs. When people talk at once, a Phrase may show twice or be lost. So may a word cut short as a Phone joins or stops. Speech that no Diarizer marks gets no caption.
