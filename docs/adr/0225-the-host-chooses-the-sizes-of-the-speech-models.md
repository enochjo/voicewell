# 225. The Host chooses the Sizes of the Speech models

The Host chooses 300M, 1B, 3B or 7B for each of the CTC and the LLM, in any mix, and the Phone remembers it. Unless they do, it is CTC 3B and LLM 1B, which fit a 16 GB Card. Start calls the CTC Live and the LLM Corrected. On three clips, each played once on a rented GPU:

| CTC + LLM | Korean letters wrong, of 61 | English words wrong, of 39 | Most memory |
| --- | --- | --- | --- |
| 300M + 300M | 8 | 1 | 6.2 GB |
| 3B + 1B | 3 | 0 | 12.8 GB |
| 7B + 7B | 0 | 0 | 32.0 GB |

`src/voicewell/shared/speech_models.py` holds each Size's pinned revision, memory and download. The same code runs all.

- **Whoever rents a GPU says how much memory and disk its job needs**, from that table.
- **A start fails after 10 minutes**, and a minute later for each 3 GB that a pair downloads beyond the usual one. The Host needs Credits for all of them.
- **Start lists the Cards that can run the pair**, cheapest first, from RunPod's live catalog and by the rule we rent by. The cheapest may have none free, and the list shows what the next ones cost. Without a catalog there is no list, and a session still starts.
- **The Host can't choose a Card.** The cheapest one free is rented.
- **The Front desk says which pairs it offers.** Where it offers none, Start has no Models.
