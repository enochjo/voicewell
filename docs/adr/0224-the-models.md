# 224. The models

Meta's Omnilingual family alone turns speech into words, in every language, so a new language never needs another speech model. It hears twice. The CTC writes the words while someone talks. As each Phrase ends it writes a draft of that Phrase alone, the LLM corrects it, and both then judge what the Translator makes of it (ADRs 214 and 233).

The LLM never writes a turn by itself. That took 1.1 seconds, and rambled in the wrong languages. Correcting CTC's draft takes a few passes. LLM 1B needs 0.4 seconds, for the same words. It is stopped after 12 corrections, which only a draft in the wrong language needs. If CTC wrote nothing, it isn't asked (ADR 230).

The Host chooses a Size for each of the two (ADR 225). The times above are those of the usual pair, CTC 3B and LLM 1B, with which CTC takes about 0.05 seconds while someone talks.

While someone talks, CTC may write only the letters of the languages a session hears (ADR 171). Before that, short Khmer turns came out in Thai or Vietnamese letters.

NVIDIA's Nemotron 3 Diarization tells who talks when, on an NVIDIA GPU half a second at a time. Three quarters of a second at a time cut turns no better and later. WeSpeaker ResNet34-LM says how a voice sounds, and on voicewell.stream Claude Haiku 5.5 is the Translator, with reasoning off to keep the wait down.
