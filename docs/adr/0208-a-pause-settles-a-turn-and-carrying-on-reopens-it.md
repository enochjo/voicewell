# 208. A pause settles a turn, and carrying on reopens it

A reader needs a caption soon after someone stops, but people also pause in the middle of a sentence. So a pause of 0.6 seconds, or 0.3 once the turn has lasted 6, settles the turn: it is heard whole, given to a Voice and captioned. If the same person carries on within 1.5 seconds, the turn reopens, and at the next pause all of it is heard again and its caption replaced in the same Bubble. A turn stops reopening 9 seconds after it began, and is cut at 14.

If someone else on that Phone talked for 0.25 seconds in the gap, however short it was, the turn ends where its speaker stopped and a new one begins. A turn is heard as one unbroken stretch, so otherwise it would hold the other person's words too: "tea or coffee", "tea", "and you" would all show under the first speaker.

Cutting for good at each pause was tried. It gave the speech models scraps they could not make out, such as "hunstriks triksari" for "most districts are". Waiting for a longer pause would have made every reader wait for it.

We accept two costs. A caption can change once more after it is first read. And two people talking at the same instant can't be parted on one Phone, so each one's turn may hold some of the other's words.
