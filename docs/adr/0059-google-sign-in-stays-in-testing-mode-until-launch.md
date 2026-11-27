# 59. Google sign-in stays in Testing mode until launch

**Status:** Fixed by the owner (ADR 61).

Until Voicewell launches, its Google sign-in stays in Google's Testing mode: only people on the test list can sign in, and Google refuses everyone else before they reach the Front desk. A refused stranger is expected, not a fault. The owner adds and removes testers in Google's console; the app keeps no list of its own. Launching publishes the sign-in, and from then on anyone may sign in (ADR 27).

We chose this because Google's own list keeps strangers out with no code of ours, the same way Stripe's test mode keeps real money out (ADR 58). An invite or waiting list in the app would be rules to build and then throw away at launch.

## Considered options

- **Publishing the sign-in now and keeping strangers out in the app.** Rejected for the reasons above.
