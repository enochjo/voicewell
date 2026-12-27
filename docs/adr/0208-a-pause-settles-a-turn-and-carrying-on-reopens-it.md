# 208. A pause settles a turn, and carrying on reopens it

A reader needs a caption soon after someone stops, but people also pause in the middle of a sentence. So a pause of 0.6 seconds settles the turn: it is heard whole, given to a Voice and captioned. If the same person carries on within 1.5 seconds, the turn reopens, and at the next pause all of it is heard again and its caption replaced in the same Bubble. A turn stops reopening 9 seconds after it began, and is cut at 14.

Cutting for good at each pause was tried. It gave the speech models scraps they could not make out, such as "hunstriks triksari" for "most districts are". Waiting for a longer pause would have made every reader wait for it.

The cost is that a caption can change once more after it is first read.
