# 24. The app's home is a GPU on RunPod; the Mac is a reduced development machine

**Status:** Fixed by the owner: the models run on a RunPod GPU. The rest is today's approach, open to change by a new ADR (ADR 61).

The app is designed for, and tuned against, a GPU on RunPod running the GPU listener, whose speech model is chosen in ADR 37 and whose Diarizer is the full-size NVIDIA Nemotron 3 Diarization (ADR 18). A Listener is always a whole pair, one speech model and one Diarizer that belong together, never mixed. The Mac is a reduced development machine. It runs no live session and never listens. The Bench's Recorded hearings are made on a RunPod GPU and brought home, and all tuning happens on the Mac from them (ADR 22). Only the small model that tells voices apart runs there. The speech model and the Diarizer run only on the GPU: a GPU listener that finds no working GPU refuses to start and says why, and never falls back to the CPU. Tuning means changing the app's settings or logic after listening; retraining a model is never part of it.

We chose this because designing for the Mac was distorting the app. Only picked Phones were heard, because the Mac couldn't hear more, which kept sessions with several Phones from being replayed (ADR 23). The models were compressed copies chosen to fit the Mac rather than the ones the app should use. The owner tested the delay from Phones to a RunPod data center and it is not a concern.

## Considered options

- **Falling back to the CPU when the GPU can't be used.** Rejected: a session would hear many times slower with nothing saying why. Failing at start names the fault, and tests use the models' fakes, so nothing needs a CPU path.

- **Keeping the Mac as the app's home.** Rejected: its limits decided which Phones were heard and which models were used, and every Bench run waited minutes for the models.
- **Listening for the Bench on the Mac.** Rejected: it costs minutes on every try for hearing that hasn't changed, and the Mac can't run the models the app uses.
- **Tuning on RunPod as well as listening there.** Rejected: every try of a setting would be billed, while trying settings after listening needs no GPU.
- **A second full-size listener beside the GPU listener, such as one with the 300M speech model.** Rejected by the owner, together with the comparison it was for. Tuning describes one GPU listener. Recording with another build of the speech model, to see what the choice costs, returns to the Bench when a question needs it, and nothing is tuned against it (ADR 37).
- **A mixed Listener, such as the full-size speech model with a compressed Diarizer.** Rejected: scores must always describe one known pair of models.

## Consequences

- Every way the Bench starts a paid GPU quotes the price and an estimate and always ends the GPU, even on failure. When it starts without a yes is ADR 45's decision.
- Live sessions run on a GPU started for each session (ADR 26), and every Phone comes in through the Front desk (ADR 27).
