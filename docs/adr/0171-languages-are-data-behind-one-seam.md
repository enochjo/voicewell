# 171. Languages are data behind one seam

Each language is one entry in `src/voicewell/shared/languages.py`: its code and its names. People may also speak a language whose letters that file lists. The rest of the code passes codes around and names no language. Which language a turn is in is worked out from its sound and its Voice's habit (ADR 214).

To let people read in another, add it to `LanguageCode` and `_OFFERED`, in the order shown, then run `scripts/check write phone-page-types`.

To stop offering one, move its entry to `_NO_LONGER_OFFERED`. Pages already open may still ask for it, and sessions still caption in it. A phone set to it, or remembering it, asks for a choice.

To let people speak a language already listed:

1. In that file, add its letters to `_LETTERS_WHEN_SPOKEN`. That lets both speech models write them.
2. Write a conversation that speaks it, `<room>.txt`, laid out like `src/voicewell/benchmark/rooms/quick.txt`. ADR 212 says how to choose its voices.
3. Run `scripts/bench make-and-play-on-gpu <room>.txt`. It rents a GPU, makes the Room, plays it, and deletes the GPU.
4. Run `scripts/bench read benchmark-data/rooms/<room>`, and compare the table with that of `quick`.

Do this before shipping it. Each language made speakable is one more that every turn is heard in, and one more that a short reply can be mistaken for.
