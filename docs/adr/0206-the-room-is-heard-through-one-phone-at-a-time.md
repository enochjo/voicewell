# 206. The room is heard through one Phone at a time

A session listens through the Ear, the Phone on which speech stands out most from the quiet over the last 15 seconds. It changes only for one that is 4 dB clearer, or when the Ear falls silent or falls behind. So people may move, mute, leave, or have no phone at all.

Every Phone is still followed by its own Diarizer. When a turn ends on another Phone, it counts only if no turn already counted covers a fifth of it, so a remark only that Phone heard still shows. That one rule also handles a change of Ear in the middle of a turn.

Blending the Phones into one sound was tried first. With three people it gave 83% of turns to the right voice, against 100% for each Phone alone. Hearing every Phone and merging the words needed their clocks matched to the millisecond, a fixed grid and a learned word scorer. All of that is gone.

We accept two costs. When two people talk at once near different Phones, the quieter one may be lost. When the Ear hears only part of a sentence, that part may show twice.
