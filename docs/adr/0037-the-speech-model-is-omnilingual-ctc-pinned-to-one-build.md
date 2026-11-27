# 37. The speech model is Omnilingual CTC, pinned to one build

**Status:** Fixed by the owner: the speech model is from Meta's Omnilingual CTC family. The rest is today's approach, open to change by a new ADR (ADR 61).

The GPU listener's speech model is Meta's Omnilingual CTC, today the 3B run at half precision; its Diarizer stays at full precision. Omnilingual is the only family that covers every language the Groups speak, rare ones included. As a CTC model it gives word timings and, at each moment, its top 16 guesses, which holding transcription to the Spoken languages' scripts relies on (ADR 12). The 3B is published at full precision and halved as it loads, so a GPU downloads it whole.

The build is pinned: Hugging Face's `hf-audio/omniasr-ctc-3b-v2` at revision `e7483763385b84177e31d6c211ba6e95b3be1688`, loaded at half precision (float16). Moving to another revision, repository, size or precision is a change of build, which remakes the Bench's Recorded hearings like any other. The family is fixed by the owner; the build is today's choice, and a pull request may change it with the Bench results behind it.

The owner chose the 3B for better words, at half precision so that it runs on the cheap Cards the smaller 1B ran on. At half precision the 3B needs about half the memory and hears about twice as fast as at full precision. A 16 GB Card holds it with room for a Shared trip carrying the most Phone beats a trip may, at the longest window the Bench tries. On the 1B, half precision changed the words at a handful of spots in a long passage (`docs/research/larger-speech-models-on-one-gpu.md`).

The GPU listener has the one pinned build and no other. The 1B and the 3B at full precision were recorded once on the Bench to see what size and precision cost or gain (`docs/research/windows-and-speech-models.md`). Recording another build returns as a choice on the Bench when a question needs it (ADR 51); it is not part of the first version. Changing the build is a change to the code, not a setting. Settings are what tuning changes and what a session runs with, so a speech model setting would let a session hear with a pair of models the app isn't tuned for, and make the memory the Card picker asks for depend on a setting (ADR 24, 26).

## Considered options

- **Whisper.** Rejected. It fails on some of the Groups' languages.
- **Omnilingual's chat-style LLM variants.** Rejected. They are about 90 times slower, with no word timings, one language per clip and no streaming.
- **Omnilingual CTC 7B.** Rejected. Even at half precision it needs a 24 GB Card, loads slowly on some Cards and heard fewer Phones on the Card the 3B ran on (`docs/research/larger-speech-models-on-one-gpu.md`). It would more than double every start's download.
- **The 3B at full precision.** Rejected. It needs twice the memory and runs at half the speed, for words that half precision changes only at a few spots. The Bench recorded both once, and half precision cost no words.
- **Omnilingual CTC 1B.** Replaced. The owner chose the bigger model for its words, and the Bench recorded both once to compare.
- **Omnilingual CTC 300M.** Replaced earlier. It was chosen only to fit the Mac, which no longer shapes the app (ADR 24).
- **A setting that chooses the speech model.** Rejected. A session could then hear with a pair of models the app isn't tuned for.
- **The 3B downloaded from a copy on Tigris, or saved at half precision to download less.** Rejected for now, as in ADR 35. Either is a packaging step of our own at every model change. Reconsidered only if starts become too slow.

## Consequences

- Every start downloads the 3B whole, several times the 1B's download, and the Startup steps show it. On the first start measured it added no time to downloading the models (`docs/research/gpu-start-times.md`).
- The Card picker asks for a 16 GB Card, which held the 3B with the largest trip measured to spare, and offers only Cards the template's library runs on (ADR 26, `docs/research/larger-speech-models-on-one-gpu.md`).
- Hearing at half precision rounds differently from full precision, so the Bench's Recorded hearings are remade with the 3B, and the 1B's no longer describe the app.
- On the Bench, half precision cost the 3B no words against full precision. On the English Test clips, the 3B scored about the same as the 1B, so what it gains on the Groups' other languages is still to show (`docs/research/windows-and-speech-models.md`).
