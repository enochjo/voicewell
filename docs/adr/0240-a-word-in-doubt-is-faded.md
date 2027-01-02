# 240. A word in doubt is faded

A Caption in doubt once ended in "(?)", which never said what was wrong. Now each word is judged by its own letters, half by CTC and half by the LLM. Below -0.7 a letter it is faded, and so are the words that say it in a translation.

The line was drawn on 883 FLEURS sentences, clean and spoilt, and tried on 714 by other people:

| | Faded words that were wrong | Wrong words that were faded | By the "(?)" |
|---|---|---|---|
| English | 60% | 55% | 38%, 29% |
| Korean | 64% | 63% | 51%, 55% |
| Khmer | 58% | 53% | 35%, 27% |

We accept that nearly half of the wrong words stay solid.

Haiku never sees marks inside a sentence: half a Khmer word marked turned "nine o'clock" into "five four". It copies out which of its words say what was hard to hear.
