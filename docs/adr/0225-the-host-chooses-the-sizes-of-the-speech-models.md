# 225. The Host chooses the Sizes of the Speech models

The Host chooses 300M, 1B, 3B or 7B for each of the CTC and the LLM, in any mix, and the Phone remembers it. Unless they do, it is CTC 3B and LLM 1B, which fit a 16 GB Card. We say only that smaller ones start faster and bigger ones need a bigger Card, as we haven't measured how well each hears. LLM 3B and 7B weren't clearly better.

One table, `src/voicewell/shared/speech_models.py`, holds each Size's pinned revision, memory and download. The same code runs all, but for the smallest CTC (ADR 230), as all share a tokenizer, blank and audio token.

- **Whoever rents a GPU says how much memory and disk its job needs**, from that table. The disk is billed: 50 GB for the usual pair, 86 GB for the biggest.
- **A start fails after 10 minutes**, and a minute later for each 3 GB that a pair downloads beyond the usual one. The Host needs Credits for all of them. A pair's first start is expected to take 3 minutes, or longer in step with its download.
- **Start shows the price expected of each pair**, from RunPod's live catalog. The cheapest Card may have none free, so it also shows the most we ever rent at. Without an answer in 5 seconds, it shows no price.
- **The Front desk says which pairs it offers.** Where it offers none, Start has no Models.
