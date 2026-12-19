# 181. Learned decisions are fitted on the Test set and judged by Cross-validation

The Voice decision and the word scorer are fitted on the same Clips the Benchmark plays, and each Clip's figures come from a fit made without it (leave-one-Clip-out Cross-validation). We chose this over a separate training set, which drifted from what the Benchmark measures and needed its own copy of the app's logic; the cost is noisy figures from few Clips and no untouched final test.
