# 81. A Card sits below every module, written down one way

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 51: outside the eleven modules are one clock, one settings reader and one Card, shared by all. The rest of ADR 51 stands.

A Card is written down in three places, all in the Bench: each Bench run's rental record, beside each Recorded hearing, and in the order a remake sends each GPU. Each wrote and read it on its own, so a change to one could leave the others reading it wrong (#317). The Card now has one way to be written and read, and it sits below every module, as the clock does, so Renting, which rents on Cards, and the Bench's Replaying, which keeps what each hearing was heard on but may not load Renting (ADR 72), both use it. Renting still offers it to its callers. What is kept on the Home shelf doesn't change.

## Considered options

- **Keep the Card inside Renting, with the Bench writing it down from its name and price.** Rejected. Replaying can't import Renting, so it would have to write the name and price without the Card, and the way of writing a Card would sit apart from the Card.
- **Leave each place writing it its own way.** Rejected. It is the duplicate #317 removes.
