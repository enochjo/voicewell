# 208. A pause settles a turn, and carrying on reopens it

A reader needs a caption soon after someone stops, but people also pause in the middle of a sentence. So a pause of 0.3 seconds settles the turn: it is heard whole, given to a Voice and captioned. If the same person carries on within 1.5 seconds, the turn reopens, and at the next pause all of it is heard again and its caption replaced in the same Bubble. It stops reopening after 9 seconds, and is cut at 14.

If someone else on that Phone talked for 0.15 seconds in the gap, the turn ends where its speaker stopped and a new one begins. Otherwise it would hold the other person's words too, and the speech models drop whatever isn't in the language they settle on. So "Twenty?" was lost inside a Khmer sentence.

Somebody talks when the Diarizer's chances together say so, even if it can't tell who. In a short reply it often can't, which looked like silence. This gave 218 of 240 turns a cut of their own, against 198.

On a machine that has fallen behind, a pause whose speaker has already carried on isn't settled, as the next one settles all of it.

Cutting for good at each pause was tried. That gave scraps.

We accept three costs. Short pieces tell voices apart less well: two alike were shown as one in a made Room. A caption can change once more after it is first read. And two people talking at the same instant can't be parted on one Phone.
