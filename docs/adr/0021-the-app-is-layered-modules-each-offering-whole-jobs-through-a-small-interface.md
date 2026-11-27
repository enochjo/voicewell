# 21. The app is layered modules, each offering whole jobs through a small interface

**Status:** Today's approach, open to change by a new ADR (ADR 61).

The app is built as modules layered one on another, each owning its own data, Session log entries and settings and offering its jobs through its interface. A product such as the speech model or the translator's model is named only in the module that holds its port and wherever the app is put together, which is the two startups and the Bench (ADR 51). The Bench enters at the same ports the products use and adds nothing to an interface but a port. We chose this because, in the earlier build, a flat package let a change break things far away, and interfaces that gained a name whenever something was blocked filled with unrelated names, and callers went around them.

## Considered options

- **A startup that knows only the Session app.** Rejected: the Session app would then build the Listener and the translator, and so would know every product.
- **A cap on the number of names in an interface.** Rejected: a count can be gamed; what matters is whether a caller outside needs each name.
