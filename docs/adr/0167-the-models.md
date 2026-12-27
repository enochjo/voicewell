# 167. The models

Meta's Omnilingual family alone turns speech into words, in every language, so adding a language never means looking for another speech model. It hears twice. CTC 3B writes the words while someone talks, in about 0.05 seconds, and LLM 1B hears the whole turn once more at each pause. Haiku reads both. In four rooms, readers of a translation got the gist of 80, 82, 81 and 65% of turns from CTC 3B alone, and of 95, 90, 96 and 82% from both. LLM 3B and 7B were not clearly better and need a 24 GB card.

Neither is told the language. A right hint changed the errors of LLM 1B by under a point in English and Korean and by half a point in Khmer, while a wrong one ruined the words. Instead, both may write only the letters of the languages a session hears, as each language's entry lists them. Before that, short Khmer turns came out in Thai or Vietnamese letters.

NVIDIA's Nemotron 3 Diarization tells who talks when, WeSpeaker ResNet34-LM says how a voice sounds, and Claude Haiku 5.5 writes the captions, with reasoning off to keep the wait down.
