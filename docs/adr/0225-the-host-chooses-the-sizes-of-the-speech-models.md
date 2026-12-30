# 225. The Host chooses the Sizes of the Speech models

The Host chooses 300M, 1B, 3B or 7B for each of the CTC and the LLM, in any mix, and the Phone remembers it. Unless they choose, it is CTC 3B and LLM 1B, which fit a 16 GB Card. We say of Sizes only that smaller ones start faster and bigger ones need a bigger Card, as we haven't measured how well each hears. LLM 3B and 7B were not clearly better when we tried them.

One table, `src/voicewell/shared/speech_models.py`, holds each Size's pinned revision, memory and download. The code that runs them is the same for all, as every Size has the same tokenizer, blank and audio token.

- **Whoever rents a GPU says how much memory and disk its job needs**, from that table. The disk is billed, so it is only as big as needed: 50 GB for the usual pair, 86 GB for the biggest.
- **A start fails after 10 minutes**, and later only for a pair that downloads more than the usual one: a minute for each 3 GB.
- **Start shows the price expected of each pair**, from RunPod's live catalog. The GPU rented may cost more, as the cheapest Card may have none free. Without an answer in 5 seconds, a session starts without a price shown.
- **The Front desk says which pairs it offers.** Where it offers none, Start has no Models, and the page needn't know why.
