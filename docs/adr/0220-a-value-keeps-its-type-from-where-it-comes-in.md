# 220. A value keeps its type from where it comes in

An account's number could be handed over as a Group's, and any function could give a session any Stage. Rules against each way of doing so never end.

So a wrong value has no way in:

- **An id, a key or a language has a type of its own**, in Python and on the Phone page, whose types are printed from Python's. It gets that type once, where it comes in.
- **A session's Stage changes only by what happened.** `KeptSessions.change` takes one of the events in `src/voicewell/front_desk/sessions/life.py`, and each says what it changes.
- **What a view remembers is in a hook.** What the page knows is in `core/`.

A new rule is first run on all the code. It stays if mending what it finds makes the code better, and goes if it needs a list of exceptions.

By that test we rejected these:

- **A type for cents.** Python's sums give back plain numbers, so the ledger needed about 20 unchecked conversions.
- **A ban on yes-or-no inputs, or on two fields that may be missing.** Most finds were right.
- **A ban on `assert all(...)`.** Each test it found was sound, and harder to read once mended.

We also rejected rules that follow a value through the code to close every way round, as each one closed shows the next.

The cost: a value from outside must be named first.
