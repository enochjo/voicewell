# 218. Only a state machine moves a state

A session's Stage could be set by whatever function a caller handed in, and a tap on the Phone page could lead from any Place to any other.

So each state that changes has one machine, in one file. Everything else says **what happened**, never what the state should now be. The types refuse any move its table lacks.

- **Front desk:** `src/voicewell/front_desk/sessions/life.py` moves the Stage, and `KeptSessions.change` alone saves it.
- **Phone page:** `phone_page/page/src/core/machine.ts` puts a mark on each state that no other code can make. `PlaceLeadsTo` in `phone_page/page/src/core/place.ts` and its like say what leads where.
- **A move carries what must be done with it**, sealed as a `StepTo`. So no effect is dropped, and one happening can't move a machine twice. What a state holds, such as the mic, is let go of once it is left.
- **A tap** that can't happen where the page is throws, as it is a bug. What may come late, such as an answer, says so by name.

Lint refuses a state made, copied, kept or saved elsewhere, or hidden in a plain field.

We rejected a library, as the languages' own types refuse a wrong move before the code runs, and a check while the app runs, as only the person using it would meet the mistake.

The cost: a new event is named in every state's function, even where it changes nothing.
