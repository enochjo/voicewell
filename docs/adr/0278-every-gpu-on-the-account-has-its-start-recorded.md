# 278. Every GPU on the account has its start recorded

Some rented GPUs start slowly, and we couldn't say whether it was the Machine, the data center or chance. So the Front desk lists every GPU on the RunPod account every 15 seconds and keeps where each one is, when it was last there, and when it reached each step: running, our code installed, and the speech models loaded. The GPU says each step on its own output. One gone within a look or two may be missed, as may a GPU's last step.

It watches the account, not the code that rents, because the Benchmark and tests by hand rent without the Front desk. Recording only its own rentals would lose most of the data.

Where a GPU is comes from RunPod's older GraphQL API, as the newer one doesn't name the Machine.
