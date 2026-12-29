# 218. Only a state machine moves a state

A session's Stage could be set by whatever function a caller handed in, and a tap on the Phone page could lead from any Place to any other.

So each state that changes has one machine, in one file. Everything else says **what happened**, never what the state should now be. The types refuse any move its table lacks.

- **Front desk:** `src/voicewell/front_desk/sessions/life.py` moves the Stage, and `KeptSessions.change` alone saves it.
- **A session:** `src/voicewell/session/turn_life.py`, and the machines beside it, move what is kept of a turn.
- **Phone page:** `phone_page/page/src/core/machine.ts` puts a mark on each state that no other code can make. `PlaceLeadsTo` in `phone_page/page/src/core/place.ts` and its like say what leads where.
- **A move on the page** is sealed with what must be done, so no effect is dropped. What a state holds, such as the mic, is let go of once left.
- **A tap** that can't happen where the page is throws, as it is a bug. What may come late says so.

A word, flag or date that says how something stands is a state too.

We rejected a library, as the languages' own types refuse a wrong move before the code runs, and a check while the app runs, as only a user would meet it.

The cost: every state names each event, even one that changes nothing.
