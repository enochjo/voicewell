# 167. The models

The GPU listener runs three pinned models: Meta's Omnilingual CTC 3B at half precision for speech, NVIDIA's Nemotron 3 Diarization in low-latency streaming mode (one stream per Phone) to find turns, and WeSpeaker ResNet34-LM for the voiceprints that decide who is talking. Transcription keeps only guesses written in the scripts of the session's Spoken languages. Claude Haiku, through Anthropic's API, translates each Bubble as it unfolds, re-translating as words arrive. The Bench's yardsticks, its reference translations and judge, come from Claude Opus, asked through Claude Code on the owner's Claude subscription, never with the API key, which Haiku alone uses.

We chose Omnilingual because it is the one family covering every Group language, and the 3B fits a 16 GB Card.
