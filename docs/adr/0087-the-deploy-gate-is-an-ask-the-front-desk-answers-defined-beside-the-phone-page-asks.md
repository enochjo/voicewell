# 87. The deploy gate is an ask the Front desk answers, defined beside the Phone page asks

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 69 in one way: the deploy gate's ask is no longer left as written by hand. The rest of ADR 69, and all of ADRs 28 and 80, stand.

The deploy gate (ADR 28) is an ask like every other: built by the Phone link's Ask (ADR 80), defined in the Phone link beside the Phone page asks, since those are the asks the Front desk answers, at an address of its own. Its answer is one of two kinds, each named by its kind: a session is live or starting, or none is. The Front desk answers it through the job Renting offers for it, as it answers starting a session, and `deploy-gate` makes it and reads its answer through the same definition, printing yes or no and exiting 0, or exiting 1 when no Front desk answers or its answer can't be read.

It is not a Phone page ask: the Phone page never makes it, so it is not in the Phone page asks' list and the browser half doesn't carry it. The Front desk answers the Phone page asks listed and the deploy gate.

The Phone link has no yes/no field type in either half. No message or answer has one, and the Python half never read one, so the browser half no longer offers it either.

We chose this because the deploy gate was the last ask built outside the one mechanism: a hand-built route at the same address as starting a session, with its own answer of one yes/no field, its own reader and its own error handling, and an answer the Phone link's reader would have refused. ADR 80 removed the other copy of the mechanism.

## Considered options

- **Define the deploy gate in the Front desk's startup, answered by the one mechanism.** Rejected. The Front desk's asks would then be defined in two places, and the startup would hold a definition rather than only putting the Front desk together.
- **A Phone page ask in the Phone page asks' list.** Rejected. The browser half would carry an ask the Phone page never makes.
- **Keep the yes/no field, as one answer with a field `live_or_starting`.** Rejected. Two kinds of answer say the same with no field type the reader must agree on, and are told apart by name as every answer is (ADR 69).

## Consequences

- The deploy gate is asked as every ask is, by POST, at its own address, not at starting a session's.
- The first deploy after this change asks the old Front desk at the new address, which it doesn't answer, so the deploy waits as it does for a Front desk that can't say. Until GPU startup is built, no session can be live or starting in production (ADR 79), so that one deploy can be made by hand without cutting anyone off.
