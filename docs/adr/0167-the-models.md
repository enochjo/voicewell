# 167. The models

Meta's Omnilingual family alone turns speech into words, in every language, so adding a language never means looking for another speech model. It hears twice. CTC 3B writes the words while someone talks, in about 0.05 seconds. At each pause it writes a draft of the whole turn, LLM 1B corrects it, and both then judge what the Translator makes of it (ADR 214).

The LLM never writes a turn by itself. Doing so letter by letter took 1.1 seconds, and rambled in the wrong languages. Correcting CTC's draft takes a few passes over all of it at once: 0.4 seconds, for the same words. It is stopped after 12 corrections, which only a draft in the wrong language needs.

LLM 3B and 7B were not clearly better, and need a 24 GB card.

While someone talks, CTC may write only the letters of the languages a session hears (ADR 171). Before that, short Khmer turns came out in Thai or Vietnamese letters.

NVIDIA's Nemotron 3 Diarization tells who talks when, half a second at a time. Three quarters of a second at a time cut turns no better and later. WeSpeaker ResNet34-LM says how a voice sounds, and on voicewell.stream Claude Haiku 5.5 is the Translator, with reasoning off to keep the wait down.
