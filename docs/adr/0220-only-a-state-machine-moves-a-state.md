# 220. Only a state machine moves a state

A session's Stage could be set by whatever function a caller handed in, and a tap on the Phone page could lead from any Place to any other. Rules against each shape of a hidden state let the next shape through.

So each state that changes has one machine: a function `after(state, happened, now)`. Everything else says **what happened**, never what the state should now be. The rest is refused unless a short list allows it:

- **What may change:** a place that keeps what a machine gave, or a fact named in `lint/facts_that_change.py`.
- **What may be saved:** the tables and columns in `lint/what_is_saved.py`.
- **What may be done with a state** outside its machine: name its kind in a match, or hand it on whole. What follows from it is answered beside the machine.

The Stage is `src/voicewell/front_desk/sessions/life/`, and `KeptSessions.change` alone saves it. A Session doesn't hold its Stage, so nobody can use an old one.

On the Phone page, `phone_page/page/src/core/machine.ts` puts a mark on each state that no other code can make. A move is sealed with what must be done, so no effect is dropped.

We rejected a library, as types refuse a wrong move before the code runs.

The cost: every state names each event, even one that changes nothing, and each new fact must say why it is no state.
