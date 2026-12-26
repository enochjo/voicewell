# 171. Languages are data behind one seam

Each language is one entry in `src/voicewell/shared/languages.py`, which holds facts alone, and the rest of the code passes language codes around rather than naming languages. What is worked out from those facts sits with whoever needs it, such as telling which language a Bubble is in, or cleaning up text before it is scored, so the Front desk installs no library for either. Adding a language is then an entry plus its test Clips, not new code paths; the cost is that an entry's facts need measuring before they are trusted.
