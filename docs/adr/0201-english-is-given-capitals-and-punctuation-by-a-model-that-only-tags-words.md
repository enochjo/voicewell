# 201. English is given capitals and punctuation by a model that only tags words

The speech model writes English as bare lowercase words. A small model on the session's own GPU, `Horizon-Labs/multilingual-punctuation-truecase-small`, now says how each word is written: its case, and the mark after it, if any. It can't add, drop or reword a word. The word that starts a sentence is capitalised even where the model missed it, and the last word of a Bubble gets its mark only once the Bubble has ended, as until then the mark is a guess that would flicker. A Bubble that goes on from one cut for length is read together with it.

Only readers see this. Translation is still asked for with the bare words, because its quality was measured with them. The Benchmark doesn't measure capitals or punctuation: it scores and translates the bare words.

Haiku was rejected: it adds seconds of wait, costs the Host for each use, and could reword what was said. Two other models did worse on 800 Bubble-sized stretches of AMI meeting speech. The chosen one, with the sentence-start rule, scored an F1 of 0.79 for capitals and 0.57 for marks, against 0.73 and 0.52 for 1-800-BAD-CODE's English model and 0.77 and 0.41 for felflare/bert-restore-punctuation. Those were human transcripts, so real use may do worse.
