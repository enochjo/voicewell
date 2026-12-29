# 210. The Benchmark asks fresh readers

The goal is that people understand each other, so that is what is measured. `scripts/bench play` plays a recorded room through a real session in real time, over real connections. `scripts/bench read` then shows one language's captions to a fresh reader, a Haiku that sees nothing else and says of each line who said it and what they said.

A second Haiku, given what was truly said, answers two things about each turn: which of the reader's lines hold it, and whether those have every fact, the gist, or neither. Code works out from the whole room which Voice is which person. A turn has the right person only if every line that holds it is credited to who said it and holds nobody else's words. We rejected judging that by timing, which passed one person's words shown under another.

The headline is what and by whom: the share with every fact and the right person, out of all turns and all stray captions, those holding nothing anyone said. A stray is counted beside the turn nearest in time. Every reading is saved beside its room, and the worst are printed.

It replaces scores of word errors, speaker errors and estimated translation quality, whose parts no longer exist.

The cost is noise: Haiku writes and grades differently each time, by up to about 10 points on a room of 20 turns. Compare designs over several rooms.
