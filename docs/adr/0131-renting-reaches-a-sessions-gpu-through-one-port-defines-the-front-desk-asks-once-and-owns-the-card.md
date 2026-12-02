# 131. Renting reaches a session's GPU through one port, defines the Front desk asks once, and owns the Card

**Absorbs:** ADRs 42, 79, 81 and 83, and spec #359's decision that the Card is inside Renting again. Where they disagree, the later one is kept: ADR 79 moved the asks out of GPU startup into a package of their own; ADR 83 made GPU startup and the Front desk's port to a session's GPU one port, Session GPUs, and made its adapter the one that makes the asks; spec #359 (#368) reversed ADR 81's Card below every module and put it back inside Renting, keeping ADR 81's one written form.

**Status:** Today's approach, open to change by a new ADR (ADR 101).

## Session GPUs, the one port to a session's GPU

Renting reaches its sessions' GPUs through one port, Session GPUs. It gets a GPU just rented for a session running its Session app, holding that GPU's Shared secret, and then makes the Front desk asks of it. Renting is handed that port or nothing.

The port has one adapter, on the Mac, in the Mac's startup: it builds each session's program in the Mac's own program, with a fresh Shared secret per GPU, and makes the Front desk asks of it over the web at the Session address. It has one fake, handed only the RunPod port: every GPU it started and RunPod still holds answers each ask from a short script, so the fake alone owns the rule that only a started GPU answers.

**Session GPUs has no production adapter yet, and GPU startup is built as that adapter and nothing else.** GPU startup, as far as a session needs it, is getting a rented GPU running its Session app, and nothing does that in production today: there is no Boot token or Startup step yet. So the Front desk is handed no Session GPUs, and a start is answered at once with StartFailed, saying sessions can't start yet, before anything is rented. When GPU startup is built, it is built as Session GPUs' production adapter, handed in where the Front desk has none today. No separate GPU startup port comes back. That adapter brings with it the Shared secret each GPU's name derives (ADR 110), and the part of GPU startup that runs on the GPU before the app's software is installed, which needs nothing but Python's own library.

We chose one port because GPU startup and the Front desk's port to a session's GPU were only ever valid both or neither: Renting took two optional parts that had to be set together, the Mac's one object was both at once, and the asks' fake had to reach into the startup fake's test view to know which GPUs were started. One port makes half a session's GPU impossible to hand in. We chose to rent nothing without it because every start in production rented a real GPU that was never told to run a session, waited 10 minutes for it, failed, and billed the owner, and anyone could do it without signing in (#311).

## The Front desk asks are defined once, in Renting

The Front desk makes its asks of a session's Session app with the Shared secret: a Host pass, closing the session for an Ending, and how the session is going. Today only the Host pass ask is built; the others are defined the same way when they are (a note on the code, not a change to old ADR 42's three asks). Each ask is defined once, in Renting's own package for the Front desk asks, with the address and method it is asked at and the answer it gets. That package holds both ends of every ask. Its Front desk end makes an ask by the GPU's name, for Session GPUs' adapter. Its GPU end receives the asks in the session's own program, checks the Shared secret, and hands each ask to the job the Session app offers for it. The Session app hands those jobs over when the program is put together, as it hands the Phone link its one question (ADR 111), so it knows neither the asks' addresses nor the Shared secret, and the package uses nothing else of the Session app. Nothing sits between the two passing asks along. The Shared secret's header is written once there, and it is the same header as the Boot token's. The asks are built by the one mechanism every ask shares and listed in one explicit list (ADR 111).

The Front desk reads every answer through its definition; an answer it can't read as its definition is recorded and counts as no answer. A refusal of a Host pass is defined once too. The Session app holds every Ending, with the word each is kept as and how each reads to people. The close ask's definition carries the Endings the Front desk may ask for, by the same words: the Host ending the session, the Away limit, and the Host's Credits running out (ADR 132), and how long the Front desk waits for a close. Changing an Ending edits the Session app alone, and the close ask's definition too only when the Front desk may ask for it. GPU startup's command on the GPU waits for the Session app to be ready by asking how the session is going through the definition, never by an address typed out in a script, and fails when the Session app's process ends before it answers. The definitions need the app's software, so they are read only when an ask is made or answered.

We chose this because, in the earlier build, the asks' addresses and the answers' fields were typed out by hand on both sides. A field or address renamed on one side compiled and passed every check, and then, on a live GPU, the Front desk read the session as not running or never got its pass. With one definition, such a rename fails the type check on the other side before merge. This extends ADR 111, which covers the messages between the Phones and the Session app, to the Front desk asks.

## The Card is inside Renting, written down one way

A Card is one kind of GPU at one hourly price. Renting owns the Card and the one way it is written down and read back, and offers both to its callers. The Bench reaches the Card through Renting, and writes and reads it that one way wherever it keeps or sends one: each Bench run's rental record, beside each Recorded hearing, and in the order a remake sends each GPU. What is kept on the Home shelf doesn't change.

We chose one written form because each of those places once wrote and read the Card on its own, so a change to one could leave the others reading it wrong (#317). We chose to keep it inside Renting because Renting is the module that rents on Cards. It sat below every module, as the clock does, only because the Bench's Replaying was forbidden to load Renting by old ADR 72's label, the record of every file a Bench process loaded. That label is gone (its retirement is recorded in ADR 142), so nothing forbids Replaying from loading Renting, and the reason for the Card's place went with it. Old ADR 81's amendment to old ADR 51, a Card outside the eleven modules, goes too: the Card is part of Renting.

## Considered options

- **The Card below every module, shared by all like the clock (old ADR 81).** Replaced: it existed only because Replaying couldn't load Renting under old ADR 72's label, which is gone.
- **Each place writing the Card its own way.** Rejected: it is the duplicate #317 removed.
- **The Session app defines the asks.** Rejected: the Front desk's image carries none of the Session app's parts, such as the models and the GPU's software, so the Front desk can't read it.
- **A small module of the asks' own at the bottom of the layers, read by both sides.** Replaced by Renting's package for them.
- **The asks left in a package named for GPU startup (old ADR 42).** Rejected: the name promised a job the package didn't do.
- **Each side keeps its own copy of the asks, checked by a test that runs both.** Rejected: it keeps two descriptions of each answer, and the test only catches what it happens to ask.
- **A start script with the status ask's address typed out, checked against the definition.** Rejected: it keeps two copies matched by a check, where a command that reads the definition leaves one copy.
- **Keep two ports, GPU startup and the asks' port, taken as one optional pair.** Rejected: it fixes the "both or neither" rule in Renting's inputs, but the two fakes still have to share which GPUs were started, and every caller still builds two things that are one.
- **Keep the Front desk's own web-asks adapter, deriving each GPU's Shared secret from its name.** Not taken for now: only the Mac makes asks today, and the Mac never restarts its Front desk with sessions still running, so a fresh secret per GPU is enough. Production's adapter brings the derived secret.
- **Keep renting in production, and end the GPU at once.** Rejected: it still bills each start and tells the person nothing true.
- **A production adapter that refuses.** Not taken: Renting must know before renting that nothing can start, so the adapter would need a flag Renting reads first, the same switch as having none, and a start method nobody calls. Having no Session GPUs says it plainly.

## Consequences

- A deploy waits until no session is live or starting (ADR 110), so both ends of an ask always run the same code. An ask is never written to be read by an older or newer version of itself.
- The Front desk installs no machine-learning library (ADR 130): it reads only the asks' definitions, never the Session app.
- Building the missing piece is one job in one place: Session GPUs' production adapter.
