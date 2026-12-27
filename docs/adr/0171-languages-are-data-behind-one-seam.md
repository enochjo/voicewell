# 171. Languages are data behind one seam

Each language is one entry in `src/voicewell/shared/languages.py`: its code, its names, its letters, and whether people may read it or also speak it. The rest of the code passes codes around and names no language. Nothing tells which language a turn is in, as neither the speech models nor Haiku need to know.

To let people speak a language already listed:

1. In that file, change its entry from `_READABLE` to `_SPEAKABLE`. That lets both speech models write its letters.
2. Write a conversation that speaks it, `<room>.txt`, laid out like `src/voicewell/benchmark/rooms/quick.txt`. ADR 212 says how to choose its voices.
3. Run `scripts/bench make-and-play-on-gpu <room>.txt`. It rents a GPU, makes the Room, plays it, and deletes the GPU.
4. Run `scripts/bench read benchmark-data/rooms/<room>`, and compare the table with that of `quick`, which steps 3 and 4 make too.

Do this before shipping it. The cost of each language made speakable is that it gives the speech models more letters to go wrong with, in every language.
