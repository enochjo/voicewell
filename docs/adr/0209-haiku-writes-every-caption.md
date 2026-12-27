# 209. Haiku writes every caption

Haiku writes each turn once for each language being read, including the one it was spoken in. It is given both hearings and the last 12 turns, and told that the speech models mishear. It works out what was really said, puts it into English, and then writes the caption from that. So one request mends the words, punctuates and translates, and nothing else has to know the language.

English first was measured on the same hearings. Readers of a translation got every fact in 86 and 91% of turns, against 75 and 82% without it, with no longer wait. It also stopped Haiku repeating an earlier Korean caption.

Where the two hearings are less than 70% alike, the caption ends in "(?)". Of 16 translated turns whose hearings differed, 4 misled the reader, against 1 of 82 whose hearings agreed. Asking Haiku to admit doubt changed little.

The costs are that Anthropic now receives the words of every session that is read, even when everyone speaks one language, which the privacy page says, and that when Haiku can't be reached readers see only the words as heard.
