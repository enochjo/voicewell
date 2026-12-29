# 218. Only a state machine moves a state

A session's Stage could be set by whatever function a caller handed in, and a tap on the Phone page could lead from any Place to any other. Tests held the moves that somebody had thought of.

So each state that changes has one machine, in one file. Everything else says **what happened**, never what the state should now be. The machine alone works out the next state, with one function for each state. What that function may give back is the table of allowed moves, so a type check refuses any other.

- **At the Front desk**, `front_desk/sessions/life.py` moves the Stage, and `KeptSessions.change` alone saves it.
- **On the Phone page**, `core/machine.ts` puts a mark on each state that no other code can make. `PlaceLeadsTo` in `core/place.ts`, and a table like it for each smaller machine, say what leads where.
- **A tap** that can't happen where the page is throws, as it is a bug. What may come late, such as an answer or a timer, says so by name and is left alone.

Lint finds a machine by what its code does, not from a list, and refuses a state made, copied, moved or saved anywhere else.

We rejected a library for state machines, as the two languages' own types refuse a wrong move before the code runs. We rejected a check while the app runs, as only the person using it would find the mistake.

The cost: a new event is named in every state's function, even where it changes nothing. A new way from one state to another is one line in a table, which only a reader can judge.
