# 240. A word in doubt is faded

The "(?)" that ended a Caption never said what was wrong. Each word is judged by its letters, half by CTC and half by the LLM. Below -0.7 a letter it is faded, and so are the words that say it in a translation.

The line was drawn on 883 FLEURS sentences, and tried on 714 others:

| | Faded words that were wrong | Wrong words that were faded | By the "(?)" |
|---|---|---|---|
| English | 60% | 55% | 38%, 29% |
| Korean | 64% | 63% | 51%, 55% |
| Khmer | 58% | 53% | 35%, 27% |

Nearly half of the wrong words stay solid.

Khmer has no spaces, so its syllables are judged, and a word fades if more than half of it is in doubt. One syllable would fade too much that is right.

Haiku copies out which of its words say what was hard to hear. Marks inside the sentence spoilt its translations.
