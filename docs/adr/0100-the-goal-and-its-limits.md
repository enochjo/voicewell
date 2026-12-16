# 100. The goal: the right words from the right person, within limits

Voicewell lets a small group in one room, speaking different languages, follow what is said and who said it, each in their own language, from Phones on the table. It is designed for the reader who doesn't know the speaker's language and wants what was meant, in time to reply.

A design is judged by one score: a word is right when it was said and is given to the Voice of whoever said it. A design is also held to these limits on what a reader sees, Live lines included:

- **Latency:** 1 s for a reader of the spoken language
- **Final:** 3 s for that reader
- **Erasure:** under 0.2 for that reader
- **Latency in translation, to a clause understood rightly:** 3 s median and 6 s for the slowest clause in ten, for a reader in translation
- **Misleading shown:** under 5 Judged clauses in 100, for a reader in translation
- **Room:** 10 Phones

A reader in translation follows the meaning, not each word, so they are held to when they understood each clause rightly and how often their screen told them wrongly, rather than to when each word appeared. The first design to read this way does not yet meet them: about 4.5 s, 6.3–7.4 s and 13–16 in 100, mostly because hearing takes about 2 s to settle words and mishears.

We chose limits over a single ranking because readers value words and speaker together, and latency about as much as errors.
