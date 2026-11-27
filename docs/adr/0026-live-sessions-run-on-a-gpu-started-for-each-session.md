# 26. Live sessions run on a GPU started for each session

**Status:** Fixed by the owner: a RunPod GPU is started for each session. The rest is today's approach, open to change by a new ADR (ADR 61).

A live session runs on a RunPod GPU running the GPU listener, started for that session and always ended when the session ends. The Card is chosen by things owned in two places: the GPU listener says how much memory its models need, enough for a Shared trip carrying the most Phone beats a trip may, and the owner sets the Price limit. Sessions run only on RunPod's Secure Cards (ADR 49), and only Cards that RunPod's template can run are ever offered, whatever their memory (ADR 35). Every Card that fits, in any data center, is tried, cheapest first, by one Card picker that the Bench uses too. If no Card fits, the session is refused with a plain message; it never falls back to another machine or another pair of models. What a Group keeps lives on Tigris, off RunPod, so no session is tied to a data center (ADR 50). A session can't be started anywhere else, because the GPU listener is the only Listener. We chose this because the GPU listener is what the app is tuned for (ADR 24), one Listener is one to tune, the Mac is for tuning from Recorded hearings, and a GPU billed only while a session runs costs a few cents an hour of meeting rather than about $200 a month.

## Considered options

- **A GPU that is always on.** Rejected: about $200 a month at the cheapest Card, almost all of it idle between meetings.
- **Falling back to a smaller pair of models when no Card is free.** Rejected: a different pair of models would be behind the app without anyone noticing.
- **Keeping sessions in one data center beside their storage.** Rejected: it narrowed the Cards to one data center's, and distance to the Phones turned out not to matter.
- **A fixed amount of memory in the Card picker.** Rejected: how much memory is needed belongs to the models, which the GPU listener owns, and how much to spend belongs to the owner; fixing either in the picker means changing it whenever the models change.
- **Keeping a compressed pair of models on the Mac for local sessions with a few Phones.** Replaced: it was kept only while it cost nothing beyond its own port, and it was removed once its speech model's built-in 10 s window blocked hearing each moment fewer times.
- **Choosing from a list of every Card at each start.** Rejected: the Card picker would choose the same way anyway, and a Card picked by hand often isn't there by the time it is rented, so the choice either fails in front of the Host or is overridden without the Host seeing.
- **Owner-set minimums on GPU memory, CPU or system memory.** Rejected: GPU memory belongs to the models (above), and what limits how many Phones a GPU keeps up with is the GPU's own work, not the CPU around it (ADR 36), so a minimum on the machine would only rule out cheap Cards that do fine.
- **Choosing RunPod's Secure or Community machines per session.** Replaced by Secure only (ADR 49): Community's lower price is eaten by its slower, less reliable starts now that the Host pays for them.
- **Starting the GPU with a command run from the Mac.** Rejected: the Mac is for tuning, and sessions are started at the Front desk from any device (ADR 27).

## Consequences

- A session waits while its GPU installs its software and downloads its models (ADR 35), the speech model the largest of them (ADR 37); its timed Startup steps show how long.
- Where a Card is doesn't matter. The delay from Phones to any RunPod data center is not a concern, so the Card picker chooses by Card and price alone.
- Booking a GPU ahead of time is not offered; a session is started when someone asks for it.
