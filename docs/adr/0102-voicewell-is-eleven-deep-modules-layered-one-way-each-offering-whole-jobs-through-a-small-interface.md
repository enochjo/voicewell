# 102. Voicewell is eleven deep modules, layered one way, each offering whole jobs through a small interface

**Changed by:** ADR 158, which gives the Bench Watching, showing the real Phone page for a Test clip played on demand, so the Bench is no longer its scoreboard only.

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Absorbs:** ADR 21, with the Bench now above the startups (spec #359); ADR 51, with the Card inside Renting again (spec #359 reversed ADR 81's amendment) and without picking, which ADR 78 removed.

## The modules

The code is written from a clean sheet. ADR 100 says what it is for and how it is judged. The app is eleven modules, each hiding a whole job behind a small interface: the Phone page; the Phone link, whose messages are written once and generated for both ends (ADR 111); Hearing; the Transcript, who said each line; Bubbles; the Session app; Group voices; Accounts and Groups; Credits; Renting; and the Bench. Each outside system's port lives inside the one module that uses it, beside its fake. Some jobs the glossary names sit inside a module: the Clock match is part of Hearing (ADR 120); the Card, the Card picker and GPU startup are part of Renting (ADR 131); and the Phone recorder is part of the Phone page. Outside the eleven are one clock and one settings reader shared by all, and two thin startups that put the app together, one for the Front desk and one for a session's GPU; the Bench is the third place the app is put together. Beside the startups, and like them outside the eleven, is the Played table, which puts a session together as every session is and plays Simulated Phones through it with Stand-in Phones, for the session tests and the Bench; no deployed program loads it. Three programs are deployed separately: the Front desk, the Session app and the Phone page. Everything off the Phone is Python, because the models and the Bench that replays the live code need it, and only the Phone page is TypeScript (ADR 110). Nothing is imported from anywhere else: every Account, Group and Remembered voice starts new.

The first version leaves out what the owner chose to drop for a simpler app: the Bench is its scoreboard only, without the live replay or the Phone ladder, which return when a question needs them; the GPU listener has its one pinned build, with no other to record on the Bench (ADR 121); Remembered voices have no photos; a name goes on a voice, never on one Saved line; and the Host's Phone shows a start-up bar moved only by real events, finding a Card, installing, the speech model's download in gigabytes and loading the models. The coding standards are written on named standard sources (ADR 103), with no lists of known breaches.

## Layered one way, with small interfaces

The modules are layered one on another, each owning its own data, Session log entries and settings and offering its jobs through its interface. A module uses only those below it. A product such as the speech model or the translator's model is named only in the module that holds its port and where the app is put together: the two startups and the Bench. The Bench enters at the same ports the products use and adds nothing to an interface but a port.

The Bench sits above the startups: it may use them, and no startup uses the Bench. That way the Bench's commands set up their logging with the startups' own setup, and there is one logging setup, not two. (Old ADR 21's layers had kept the Bench and the startups apart, neither using the other; spec #359 reversed that.)

**Each module sits where its knowledge belongs.** No module is placed, or split off, only so that some other program or process won't load it. Where code sits follows from what it knows and who needs its job. The Bench's modules were once placed by which files each side's process loaded, because that list keyed main's scores kept for reuse; that key is gone, and why it once held is in ADR 142.

We chose this because, in the earlier build, a flat package let a change break things far away, and interfaces that gained a name whenever something was blocked filled with unrelated names, and callers went around them.

## Considered options

- **The smallest possible number of modules.** Rejected: merging unrelated jobs to lower a count is how code becomes tangled; the measure is how much each module hides.
- **A second server language for the Front desk.** Rejected: two toolchains and two copies of what the Front desk and the Session app share, for a Front desk that is small.
- **Only the Host's Phone recording.** Rejected: it would remove the Clock match, but people far from that Phone would be missed, which is why every Phone is listened to (ADR 120).
- **A startup that knows only the Session app.** Rejected: the Session app would then build the Listener and the translator, and so would know every product.
- **A cap on the number of names in an interface.** Rejected: a count can be gamed; what matters is whether a caller outside needs each name.
- **The Bench keeping its own copy of the logging setup, so it needn't use the startups.** Rejected: two copies of one setup drift apart, and keeping the Bench and the startups apart bought nothing once no rule needed it.
- **The Card below every module, outside the eleven (old ADR 81's amendment).** Rejected: it sat there only because Replaying couldn't load Renting while the files a side loaded keyed main's scores kept for reuse (ADR 142). Renting owns the Card (ADR 131).
- **Placing or splitting modules by which process loads them.** Rejected: it put a module made only so Replaying would import nothing else, a lazy re-export table and two modules importing each other behind a type-checking guard into the Bench, each there for that key rather than for what it knew.
