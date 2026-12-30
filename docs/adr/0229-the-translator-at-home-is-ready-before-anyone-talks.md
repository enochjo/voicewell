# 229. The Translator at home is ready before anyone talks

A local model loads when first asked, which took over 50 s on a real GPU. Questions are dropped after 60 (ADR 226), so a short session went untranslated. Ending it cut the question off, and Ollama gave up the load.

So Voicewell has a short sentence translated before it says it is on, waiting up to 15 minutes. The answer is read as a Caption's is. If it holds none, Voicewell stops and says which setting to correct. The speech models load first, as Ollama fits into the memory left.

Unasked, Ollama unloads a model after 5 minutes and LM Studio after 60. vLLM and llama.cpp usually keep theirs. So a server at home is asked again after 4 minutes without an answer, during a session and for 30 minutes after a start, a session or the Host's visit. Ending a session never cuts this off.

A server elsewhere may be paid for, so it is asked at most hourly. Haiku is asked once. voicewell.stream never asks.

We rejected:

- **Going on untranslated.** Nobody there reads the terminal.
- **Listing models or counting tokens**, though free. One loads nothing, and the other misses an account without credit.
- **`keep_alive` in each question.** Only new versions of Ollama read it there, and it holds memory after Voicewell stops.

The cost: with a Translator on the internet, Voicewell doesn't start offline. A slow model let go can miss a session's first turns.
