# 57. Python 3.12 everywhere, held there by the speech model

**Status:** Superseded by ADR 62, which keeps the same versions for a different reason.

Every part of the app off the Phone runs on Python 3.12, the GPU, the Front desk and the owner's Mac alike, with PyTorch pinned to the version the speech model's library requires (2.8.0 at the time of writing). One tool installs Python and every library, pinned exactly in one lock file. Each program installs only its own group of libraries from that file: the Front desk installs no machine-learning library (ADR 42). Python 3.12 is the newest version that Omnilingual's speech model (ADR 37) and the library it is built on publish for; the Diarizer's toolkit (ADR 18) accepts any version from 3.10 up. How a GPU comes to have them as it starts is ADR 35's decision.

We chose one version for every program because the Session app and the Front desk share code, such as the Phone link's definitions, the Front desk asks and the clock. One version keeps one setup to learn and nothing that breaks on one side only. Everything moves to a newer Python together, in one change, once the speech model's library publishes for it.

## Considered options

- **A newer Python for the Front desk, which runs no models.** Rejected. Shared code would have to work on two versions, and a difference would surface only on one side.

## Consequences

- The walking skeleton installs both models together on a real GPU on day one. The speech model states its limit as "up to 3.12", which some installers read as refusing every 3.12 release after the first.
