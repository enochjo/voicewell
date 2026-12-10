# 161. Every GPU is rented by one Card rule, read from RunPod's live catalog, and nothing waits

**Status:** Fixed by the owner (ADR 103): the Card rule's four conditions, its one price limit, one Card picker for sessions and Bench remakes, and no waiting line. Today's approach: how Renting's interface is shaped to offer it.

**Replaces:** ADR 130's named Card list, kept cheapest first and compared by no price, and its rejection of "the cheapest free Card, by price alone"; ADR 132's and ADR 144's Bench remake on "the one Card its job settings name"; ADR 155's `CARD`.

**Absorbs:** ADR 153, except its waiting in RunPod's line (`WAIT`), its email notice and its named Cards, which this ADR replaces; what is kept is a time limit on a remake's GPU, now RunPod's scheduled stop set by Renting for every GPU (below), and its rejection of dstack and SkyPilot.

Every GPU, a session's or a Bench remake's, is rented by one **Card picker** in Renting: the cheapest Card that meets the **Card rule** and has one free, as RunPod's live catalog offers them at that moment. The Card rule has four conditions and no others:

1. On RunPod's Secure machines.
2. At most $1 an hour, the disk included: one owner-set price limit in Renting.
3. At least the memory the build of hearing it will run needs. The build says how much (16 GB for today's, 24 GB for the 7B candidate); the Front desk gives Renting today's build's need once, when it starts, and a Bench remake gives the need of the build it hears.
4. Made by NVIDIA. The GPUs' PyTorch runs on NVIDIA from Turing on and on no AMD Card; RunPod's catalog names each Card's maker but not its generation, and offered nothing older than Ampere on Secure machines on 10 December 2026, so the maker is the whole test.

When no Card meets the rule with one free, nothing is rented and nothing waits: a session doesn't start and the Host is told why, and a Bench remake stops, saying so, keeping nothing. Nobody is told to try again.

A Bench remake asks Renting, never RunPod: it gives the memory its build needs, the start-up command the GPU runs, and the settings that command reads, and gets back the Card rented, or that none was free. `scripts/bench remake-hearings` prints the request as sent, secrets hidden, and says which Card it rented and at what hourly price.

Every GPU, a session's or a Bench remake's, has one time limit: Renting's longest run, 2 hours, an owner-set setting beside the price limit and the maker, changed by a reviewed code change (spec #684; it was a remake's own job setting, 1 hour until map #674's fitting clips, about 1.1 GPU hours, needed one GPU to finish them, then 2). Renting rents every GPU with RunPod's scheduled stop at its clock's now plus that setting, so callers give no time and can't forget it. RunPod stops the GPU from its own servers, usually within about 90 seconds of that time, with the Mac asleep, the Front desk down or the GPU's own program hung. A stopped GPU bills no compute and stays on the account as stopped until it is ended; a stopped session's GPU is never taken for a live session. A remake's GPU is rented to be deleted by RunPod as soon as its start-up command ends (spec #684); it no longer deletes itself.

We chose this because the named list went stale both ways: a Card RunPod added was never used, and a listed Card whose price rose was still rented, since nothing compared prices. A rule read from the live catalog is never stale and actually enforces the price. The Bench had its own one Card only because RunPod's line takes one Card per request (ADR 155); with every Card the rule allows to choose from, all of them sold out at once is rare, and that is the only case the line helped, by waiting on one Card. One picker and no line leaves one way to rent in the app.

## Considered options

- **dstack, or SkyPilot,** to rent and end the Bench's GPUs (#571). Rejected: each deletes the GPU from its own server, so a sleeping Mac leaves the GPU billing, and a hosted server or an always-on machine costs extra.
- **One named list for sessions and the Bench.** Rejected: one list instead of two, but still stale the day RunPod adds or reprices a Card.
- **Keep RunPod's line as the Bench's fallback when nothing is free.** Rejected: it waits on one Card only, keeps a second way to rent for a rare case, and needs the email notice and its account check. If "nothing free" turns out common, it comes back as a contained change.
- **A fixed 24 GB minimum for everything.** Rejected: it would put every session on dearer Cards for a build still being tested.
- **A named list of Cards never to rent, or a check of each Card's generation.** Rejected: the catalog gives no generation, no old Card is offered, and old Cards are not added, so "made by NVIDIA" is enough.

## Consequences

- A Card RunPod adds that meets the rule is rented without review; on 10 December 2026 one did, a 24 GB share of an RTX PRO 6000 at $0.69 an hour. A session whose GPU fails to start is ended as any failed start is (ADR 130).
- Recorded hearings may be made on any Card the rule allows; ADR 141 already holds Cards to within its 8-sample limit.
