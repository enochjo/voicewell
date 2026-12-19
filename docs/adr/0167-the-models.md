# 167. The models

Speech is heard by Meta's Omnilingual CTC 3B, turns are found by NVIDIA's Nemotron 3 Diarization, voices are compared by WeSpeaker ResNet34-LM, and Claude Haiku translates with reasoning off to keep Latency down. Omnilingual is the one family that covers every Group language and fits a 16 GB card. Decoding prefers each Source language's own scripts rather than filtering to them, so a borrowed word like "AI" in Korean survives, and it uses no word list by default, as none usable in a paid product exists for most languages.
