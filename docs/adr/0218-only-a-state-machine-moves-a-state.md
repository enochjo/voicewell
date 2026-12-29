# 218. Only a state machine moves a state

A session's Stage could be set by whatever function a caller handed in, and a tap on the Phone page could lead from any Place to any other.

So each state that changes has one machine, in one file. Everything else says **what happened**, never what the state should now be. The machine works out the next state, with one function for each state. What that function may give back is the table of allowed moves, so a type check refuses any other.

- **Front desk:** `src/voicewell/front_desk/sessions/life.py` moves the Stage, and `KeptSessions.change` alone saves it.
- **A session:** `src/voicewell/session/turn_life.py`, and the machines beside it, move what is kept of a turn.
- **Phone page:** `phone_page/page/src/core/machine.ts` puts a mark on each state that no other code can make. `PlaceLeadsTo`, and tables like it, say what leads where.
- **A tap** that can't happen where the page is throws, as it is a bug. What may come late says so by name and is left alone.

A word, flag or date that says how something stands is a state too.

We rejected a library, as the languages' own types refuse a wrong move before the code runs, and a check while the app runs, as only the person using it would meet the mistake.

The cost: a new event is named in every state's function, even where it changes nothing.
