# 171. Languages are data behind one seam

Each language is one entry in `src/voicewell/shared/languages.py`: its code, its names, its letters, and whether people may read it or also speak it. The rest of the code passes codes around and names no language. To let people speak a language already listed, change its entry to speakable, which lets both speech models write its letters.

Nothing tells which language a turn is in, as neither the speech models nor Haiku need to know. The cost is that every language made speakable gives the speech models more letters to go wrong with, so play a room that speaks it before shipping it.
