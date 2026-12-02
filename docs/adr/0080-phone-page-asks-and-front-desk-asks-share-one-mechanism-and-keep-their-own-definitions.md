# 80. Phone page asks and Front desk asks share one mechanism, and keep their own definitions

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADRs 42 and 69 in one way: defining an ask no longer adds it to the asks answered. The rest of both stands.

A Phone page ask and a Front desk ask are built by one mechanism, the Phone link's Ask. It holds where an ask is asked and the job that answers it, reads an answer exactly as every message of the Phone link is read, writes one as every message is written, and makes the route that answers an ask, with an optional check, which for a Front desk ask is the Shared secret. Every answer of either kind is named by its kind, as the Phone connection's messages are.

Only the mechanism is shared. Each ask's definition stays where ADRs 42 and 69 put it: a Phone page ask in the Phone link, a Front desk ask in Renting's package for them (ADR 79). Making a Front desk ask with the Shared secret stays with the Front desk asks.

Building an ask registers it nowhere. Each kind lists its asks in one explicit list written after their definitions, the Phone page asks' in the Phone link and the Front desk asks' in Renting. The Front desk answers, and the browser half carries, the Phone page asks listed; the GPU end answers the Front desk asks listed. A new ask is its definition, its place in its list, and the job that answers it.

We chose this because the two kinds were built by two copies of one mechanism, each with its own route builder, line for line the same, and the Front desk asks with a third set of reading rules. Each copy filled its list as a side effect of building an ask, so an ask built anywhere, a test included, became a route of every later Front desk or GPU end.

## Considered options

- **One list and one place for every ask.** Rejected, as agreed with the owner. ADR 69 put the Phone page asks in the Phone link because they are what the Phone page says, and ADR 42 put the Front desk asks with Renting because only the Front desk and a session's GPU say them; moving either loses that.
- **Keep registering an ask as it is built, so none is left without a route.** Rejected. A forgotten list entry fails the tests that make the ask, which is cheaper than routes appearing from tests.
