# 235. Words are heard first, and Phrases are cut from them

Sound was cut where the Diarizer changed Speaker. A word at a cut fell into both pieces or neither.

The Diarizer wasn't at fault. Given when each word was said, it named the right Speaker for 513 of 517, and for 94 in 100 where people overlapped. So CTC follows each Recording as timed words, a word goes to whoever the Diarizer finds likeliest, and a Phrase is cut between two.

A Phrase reaches into another's sound only where the Diarizer is over 90% sure that its Speaker talks there too. A word may then show twice, which we accept.

Tried and dropped:

- **Settling on the stream's words.** 24.0% of letters were wrong, against 20.9% when each Phrase is heard again.
- **Cutting where it is quietest between two Speakers.** "Scientists say" became "To say".
