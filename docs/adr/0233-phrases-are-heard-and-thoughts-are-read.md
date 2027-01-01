# 233. Phrases are heard, and thoughts are read

The speech models need short sound, so Bubbles were once cut at 9 to 14 seconds. With three audiobook readers, 15 of 46 breaks fell in the middle of a clause.

A **Phrase** is what the models hear, once. A pause of 0.3 seconds ends it. Whoever goes on for 7 seconds is cut at the quietest moment of the last 4, inside a word in 6 of 287 tries. Phrases had as few letters wrong as whole turns: 2.2% against 2.3% of 6,000.

A **Turn** is one person's thought, one Bubble. Phrases join it until someone else speaks or its speaker rests for 1.5 seconds. After 8 seconds it ends where a sentence ends with a pause of half a second. After 20 it ends at its last finished sentence, even inside a Phrase, or between two Phrases if it has none. Each Phrase has it all read again, so longer costs more.

What follows stays in the Turn until its reading comes, or 8 seconds pass. Without one, pauses decide.

The Translator reads the whole Turn. Asked by Phrase, it ended up to 6 sentences in 14 too early. Settled words keep their letters, and what a reading leaves out stays as heard.

The cost is that a sentence may prove to be over after its speaker went on. Its newest words then move to a new Bubble, up to 18 in simulated talk.
