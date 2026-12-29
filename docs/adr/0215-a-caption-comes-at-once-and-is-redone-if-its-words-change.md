# 215. A caption comes at once, and is redone if its words change

Finding what was said takes Haiku a second (ADR 214), and translating it takes another. In 49 of 72 turns the first only confirmed the best hearing. So a turn is captioned from its best hearing straight away, and again only if a word turns out different. Readers of a translation got every fact in 74% of turns this way, against 72% when it waited.

Whoever reads the language spoken sees the words themselves, with no translation, so they have captions even when Haiku can't be reached.

Haiku translates for each other language being read. It is given the words, what else was made out of the same sound, and the last 12 turns, and puts them into English first. Leaving out what else was heard cost 4 points of facts, and leaving out the English 3 more, most of both in Khmer. It writes numbers in digits, as it got Khmer number words wrong, and "…" where the words make no sense, because it otherwise invented a sentence.

Before, Haiku worked out what was said anew for each language. Two readers could be told different things, and nothing compared either with the sound.

We accept that a caption may change a second after it is first read, in about a third of turns, and that Anthropic receives the words of every session, even when everyone speaks one language.
