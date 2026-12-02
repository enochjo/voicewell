# 42. The Front desk's asks of the Session app are defined once, in GPU startup, which runs at both ends

**Status:** Today's approach, open to change by a new ADR (ADR 61). ADR 79 amends where the asks live: in Renting's own package for them, apart from GPU startup, which isn't built yet. The rest stands. ADR 80 amends how its asks are built and listed: by the one mechanism every ask shares, and in an explicit list, not by being defined. ADR 83 amends who makes them: Session GPUs' adapter, which on the Mac holds a fresh Shared secret per GPU; deriving it, as here, comes back with production's adapter.

There are three Front desk asks of the Session app, made with the Shared secret: a Host pass, closing the session for an Ending, and how the session is going. Each is defined once, with the address and method it is asked at and the answer it gets. How the close ask carries its Ending, and the refusal of a Host pass, are defined once too. The definitions live in GPU startup, a part of Renting (ADR 51) that both ends read. Its Front desk end makes the three asks by the GPU's name, with the Shared secret it derives itself. Its GPU end receives them in the session's own program, checks the Shared secret, and hands each ask to the job the Session app offers for it: giving a Host pass, closing the session for an Ending, and saying how the session is going. The Session app hands GPU startup those three jobs when the program is put together, as it hands the Phone link its one question (ADR 40). So GPU startup holds both ends of every ask and uses nothing else of the Session app, and the Session app knows neither the asks' addresses nor the Shared secret. Nothing sits between the two passing asks along. The Shared secret's header is written once there, beside the Boot token's, which is the same header. The Front desk reads every answer through its definition; an answer it can't read as its definition is recorded and counts as no answer. This extends ADR 40, which covers the messages between the Phones and the Session app, to the Front desk asks.

The Session app holds every Ending, with the word each is kept as and how each reads to people. The close ask's definition carries the Endings the Front desk may ask for, by the same words: the Host ending the session, the Away limit, and the Host's Credits running out (ADR 49). It also carries how long the Front desk waits for a close. Changing an Ending edits the Session app alone, and the close ask's definition too only when the Front desk may ask for it.

GPU startup's command on the GPU also waits for the Session app to be ready. It asks how the session is going through the definition, never by an address typed out in a script, and it fails when the Session app's process ends before it answers. The definitions need the app's software, so they are read only when an ask is made or answered, and the part of GPU startup that runs before that software is installed needs nothing but Python's own library.

We chose this because, in the earlier build, the asks' addresses and the answers' fields were typed out by hand on both sides. A field or address renamed on one side compiled and passed every check, and then, on a live GPU, the Front desk read the session as not running or never got its pass. With one definition, such a rename fails the type check on the other side before merge.

## Considered options

- **The Session app defines the asks.** Rejected. The Front desk's image carries none of the Session app's parts, such as the models and the GPU's software, so the Front desk can't read it.
- **A small module of their own at the bottom of the layers, read by both sides.** Replaced. GPU startup already runs at both ends and already carries the Boot token between them, so the asks sit with it.
- **Each side keeps its own copy, checked by a test that runs both.** Rejected. It keeps two descriptions of each answer, and the test only catches what it happens to ask.
- **A start script with the status ask's address typed out, checked against the definition.** Rejected. It keeps two copies matched by a check, where a command that reads the definition leaves one copy.

## Consequences

- A deploy waits until no session is live or starting (ADR 28), so both ends of an ask always run the same code. An ask is never written to be read by an older or newer version of itself.
