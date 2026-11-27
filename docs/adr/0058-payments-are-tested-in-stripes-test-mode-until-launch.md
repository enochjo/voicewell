# 58. Payments are tested in Stripe's test mode until launch

**Status:** Fixed by the owner (ADR 61).

Until Voicewell launches as a paid service, Credits are bought through Stripe's test mode: the same code as at launch, with test keys and test cards, so no real money moves and the app has no free mode of its own. Launching swaps in the live keys. RunPod's GPUs are still paid for in real money during testing.

We chose this because a free mode would be a second set of rules, with edge cases to build and then throw away, while Stripe's test mode tests the real thing (ADR 49).

## Considered options

- **A free mode in the code while testing, with payments switched on at launch.** Rejected for the reasons above.
