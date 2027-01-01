# 235. Words are heard first, and Phrases are cut from them

Sound was cut where the Diarizer changed Speaker, and each piece written down alone. A word at a cut fell into both pieces or neither.

The Diarizer wasn't at fault. Given when each word was said, it named the right Speaker for 513 of 517. So CTC follows each Recording as one stream of timed words, a word goes to whoever the Diarizer finds likeliest, and a Phrase is cut between two words.

A Phrase reaches into another's sound only where the Diarizer is over 90% sure that its Speaker talks there too. A word may then show twice, which we accept.

Tried and dropped:

- **Settling on the stream's words.** 24.0% of letters were wrong, against 20.9% when each Phrase is heard again.
- **Cutting where it is quietest between two Speakers.** "Scientists say" became "To say".
