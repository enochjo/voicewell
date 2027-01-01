# 239. CTC and the LLM judge half each

The Fit is half CTC's judgement and half the LLM's, whatever their Sizes.

Eleven ratios were tried on 294 phrases in three languages, 116 of them kept out of the tuning, with the 300M models in 4 bits. The Translator's Readings took part, and a number in digits counted as wrong. None was reliably better than half:

| The LLM's share | Letters wrong in the tuning | Outside it |
|---|---|---|
| None | 11.1% | 11.3% |
| Half | 10.4% | 10.1% |
| 70% | 10.4% | 10.3% |
| All | 10.7% | 11.0% |

For larger Sizes this is inferred, not tried.
