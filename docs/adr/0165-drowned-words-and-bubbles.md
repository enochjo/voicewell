# 165. Drowned words show as "…", and each person's speech is its own Bubble

Where a word was said but every word heard there is unlikely, usually because two people talked at once, the word scorer marks a Drowned word, shown as a grey "…". Once its Bubble has ended, one request to Claude Haiku guesses the best word for each "…" from the conversation and the candidates. Each answer becomes a Guessed word, marked as guessed wherever it shows: the Bubble, the Saved line, and, in the reader's own language, its translation, filled in only where exactly one "…" stands for it.

Every reader sees Bubbles. A Bubble is one voice's speech, ending at that speaker's pause or at the longest Bubble length.

We chose this because guesses turned more "…" into right words than wrong ones, at little cost, and the mark keeps a guess distinct from what was heard.
