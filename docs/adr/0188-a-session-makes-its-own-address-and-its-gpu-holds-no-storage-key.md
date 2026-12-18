# 188. A session makes its own address, and its GPU holds no storage key

**Status:** Accepted for spec #1046. The Session address part is built for #1057, voices through the Front desk for #1056.

Several sessions now run at once, so one fixed address, session.voicewell.stream, can no longer reach "the session running now". Each session gets a **Session address** of its own:

- At each start, the Front desk makes a Cloudflare tunnel and a DNS record under voicewell.stream with a random name, through its Cloudflare port. The tunnel's token goes into that rental's environment, so the session's GPU dials out through its own tunnel only.
- Phones get that address in the way-in answer and the Invite link, as before. The Front desk makes its asks of the session there too.
- When the session ends, its tunnel and record are removed. At each start, and once an hour, any tunnel or record whose session has ended is swept up, such as one left by a Front desk that stopped between making it and noting it.
- The Front desk holds a Cloudflare token that may edit only tunnels and voicewell.stream's DNS. The hand-made "voicewell-session" tunnel, its fixed route and the account-wide tunnel-token RunPod secret are retired.

A session's GPU also holds no storage key. It loads and saves its Group's **Enrolled voices** through the Front desk, which keeps them on the **Home shelf** within that Group's folder only. The Front desk knows the Group from the session's **Shared secret**, so no ask names a Group. Each change is still made only if the voice is unchanged since read. A save the Front desk can't take, as during a deploy, is tried again until it is taken, and a session waits for its last save before it ends. The shared Session key and its RunPod secrets are retired.

## Considered options

- **RunPod's own proxy address for each GPU.** Rejected: it cuts every connection at 100 seconds, which a session's long-lived Phone connections can't live with, and delays through it have been reported.
- **A fixed pool of addresses, each with a hand-made tunnel, handed out to sessions in turn.** Rejected: the pool caps the number of sessions by hand-work, each tunnel's token is still a key every session could hold, and an address reused soon after a session could still reach a Phone of the last one.
- **A Tigris key per session, made at start, for its Group's voices only.** Rejected: Tigris can't limit a key to "only make voice keys", so the Front desk would need a key that can make keys, and that key reaches every bucket. Relaying voices through the Front desk, which already holds the Home shelf's key, adds no new key.

## Consequences

- A session's start asks Cloudflare a few times before renting, and its end a few more. A Cloudflare outage stops sessions starting; one at the end only delays the removal to the next sweep.
- Phones and Front desk asks never cross between sessions: each address leads only into its own session's tunnel.
- Nothing piles up in Cloudflare: sessions' tunnels and records are named starting "session-", and only those are swept.
