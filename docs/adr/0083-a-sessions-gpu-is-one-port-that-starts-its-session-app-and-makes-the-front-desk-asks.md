# 83. A session's GPU is one port, which starts its Session app and makes the Front desk asks of it

**Status:** Today's approach, open to change by a new ADR (ADR 61). It amends ADR 79: GPU startup, as far as a session needs it, and the Front desk's port to a session's GPU are one port, not two. The rest of ADR 79 stands, sessions still can't start in production until GPU startup is built, and so does ADR 80.

Renting reaches its sessions' GPUs through one port, Session GPUs. It gets a GPU just rented for a session running its Session app, holding that GPU's Shared secret, and then makes the Front desk asks of it. Renting is handed that port or nothing. Nothing still means sessions can't start yet: a start is answered at once with StartFailed, renting nothing, as ADR 79 promises.

The port has one adapter, on the Mac, in the Mac's startup: it builds each session's program in the Mac's own, with a fresh Shared secret, and makes the Front desk asks of it over the web at the Session address. It has one fake, handed only the RunPod port: every GPU it started and RunPod still holds answers each ask from a short script. When GPU startup is built, it is built as this port's production adapter, and no separate GPU startup port comes back.

The Front desk asks' definitions, making one at the Front desk's end, and their GPU end stay in Renting's package for them (ADRs 79, 80). Only the port and its fake moved.

We chose this because the two ports were only ever valid both or neither: Renting took two optional parts that had to be set together, the Mac's one object was both at once, and the asks' fake had to reach into the startup fake's test view to know which GPUs were started. One port makes half a session's GPU impossible to hand in, and one fake owns the rule that only a started GPU answers.

## Considered options

- **Keep two ports, and take them as one optional pair.** Rejected. It fixes the "both or neither" rule in Renting's inputs, but the two fakes still have to share which GPUs were started, and every caller still builds two things that are one.
- **Keep the Front desk's own web-asks adapter, deriving each GPU's Shared secret from its name, beside the asks.** Not taken. Only the Mac makes asks today, and the Mac never restarts its Front desk with sessions still running, so a fresh secret per GPU, as the glossary says, is enough. Production's adapter brings the derived secret (ADRs 28, 42) when GPU startup is built.
