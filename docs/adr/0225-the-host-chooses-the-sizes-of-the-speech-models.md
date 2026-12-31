# 225. The Host chooses the Sizes of the Speech models

The Host chooses 300M, 1B, 3B or 7B for each of the CTC and the LLM, in any mix, and the Phone remembers it. Unless they do, it is CTC 3B and LLM 1B, which fit a 16 GB Card. Start says only which start faster and which need a bigger Card, as we have heard too little to say more. On three clips, each played once on a rented GPU:

| CTC + LLM | Korean letters wrong, of 61 | English words wrong, of 39 | Most memory |
| --- | --- | --- | --- |
| 300M + 300M | 8 | 1 | 6.2 GB |
| 3B + 1B | 3 | 0 | 12.8 GB |
| 7B + 7B | 0 | 0 | 32.0 GB |

`src/voicewell/shared/speech_models.py` holds each Size's pinned revision, memory and download, and what each Precision saves (ADR 232). The same code runs all.

- **Whoever rents a GPU says how much memory and disk its job needs**, from that table.
- **A start fails after 10 minutes**, and a minute later for each 3 GB that a pair downloads beyond the usual one. The Host needs Credits for all of them.
- **Start shows the price expected of each pair**, from RunPod's live catalog. The cheapest Card may have none free, so it also shows the most we ever rent at.
- **The Front desk says which pairs it offers.** Where it offers none, Start has no Models.
