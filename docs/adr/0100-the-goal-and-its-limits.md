# 100. The goal: the right words from the right person, within limits

Voicewell lets a small group in one room, speaking different languages, follow what is said and who said it, each in their own language, from Phones on the table. It is designed for the reader who doesn't know the speaker's language and wants what was meant, in time to reply.

A design is judged by one score: a word is right when it was said and is given to the Voice of whoever said it. A design is also held to these limits on what a reader sees, Live lines included:

- **Latency:** 1 s for a reader whose Target language is the Source language
- **Final:** 3 s for that reader
- **Normalized erasure (NE):** under 0.2 for that reader
- **Latency in translation:** 3 s median and 6 s for the slowest Clause in ten, for a reader in translation
- **Normalized erasure (NE) in translation:** under 0.2, for a reader in translation
- **Room:** 10 Phones

A reader in translation follows the meaning, not each word, so their Latency is counted per Clause, not per word. Translation quality has no limit: the Quality estimate means different things in different Target languages, so it is read before → after on the Benchmark rather than held to one bar. The 0.2 is research's own line for low-revision translation. These translation limits are not yet measured on the 2×2 Clips.

We chose limits over a single ranking because readers value words and speaker together, and latency about as much as errors.
