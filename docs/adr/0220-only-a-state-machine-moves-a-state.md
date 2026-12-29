# 220. Only a state machine moves a state

A session's Stage could be set by whatever function a caller handed in, and a tap on the Phone page could lead from any Place to any other. Rules against each shape let the next one through.

So each state that changes has one machine. Everything else says **what happened**. The rest is refused unless a list allows it.

In Python a machine is a function `after(state, happened, now)`:

- **What may change** is what a machine gave, or a fact named in `lint/facts_that_change.py`.
- **What may be saved** is in `lint/what_is_saved.py`.
- **Outside its machine** a state is matched by kind, or handed on whole. What follows from it is answered beside the machine.

On the Phone page, `phone_page/page/src/core/machine.ts` marks each state:

- **A field of a state** is an id, a record as it was told, or a machine's own part.
- **A step** is a move sealed with its effects, so none is dropped.
- **An ask that changes something**, the mic and a connection come only with entering the state that holds them.
- **`world/`** does what each effect says, and tells `core/` what happened.
- **A tap** only tells. One that can't happen there throws, as a bug.

We rejected a library, as types refuse a wrong move before the code runs.

The cost: every state names each event, even one that changes nothing, and each new fact must say why it is no state.
