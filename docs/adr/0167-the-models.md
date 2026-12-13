# 167. The models

The GPU listener runs three pinned models: Meta's Omnilingual CTC 3B at half precision for speech, NVIDIA's Nemotron 3 Diarization in low-latency streaming mode (one stream per Phone) to find turns, and WeSpeaker ResNet34-LM for the voiceprints that decide who is talking. Transcription keeps only guesses written in the scripts of the session's Spoken languages. Claude Haiku, through Anthropic's API, with reasoning off, translates only final words into finished clauses, each answer used whole. Reasoning stays off because no early draft is on screen to cover its wait, which would land on Understood at. The Bench's yardsticks, its reference translations and judge, come from Claude Opus, asked through Claude Code on the owner's Claude subscription, never with the API key, which Haiku alone uses.

We chose Omnilingual because it is the one family covering every Group language, and the 3B fits a 16 GB Card.
