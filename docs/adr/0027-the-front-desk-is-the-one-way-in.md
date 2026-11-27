# 27. The Front desk is the one way in

**Status:** Fixed by the owner: the Front desk runs on Fly.io. The rest is today's approach, open to change by a new ADR (ADR 61).

Every Phone comes in through the Front desk. The Front desk is an always-on website at a fixed address on the owner's own domain, run on Fly.io, a small hosted service apart from any GPU. People sign in with Google and nothing else; the app keeps no passwords and has no screens for making an account. Anyone may sign in once Voicewell launches; until then only Google's listed testers can (ADR 59). Whoever starts a session is its Host (ADR 49). The Front desk serves the Phone page to every Phone, guests included, and the page opens its Phone connections at the Session address (ADR 54). Only a Phone the session let in opens an audio connection, and a Phone that sends too much loses only its own connection. The Front desk holds the RunPod key, starts and ends each session's GPU (ADR 26), and tells each Phone's page where that GPU is; the GPU opens its own address under the owner's domain by dialing out. Audio and lines go between the Phones and the GPU and never through the Front desk. We chose this because a session's GPU is new every time, so Phones need one place that always knows where the session is, and because a Front desk that only signs people in, starts machines and points Phones onward stays small, cheap and unable to drop a meeting on pages already open (ADR 54).

The GPU dials out through Cloudflare Tunnel, because it needs only one token to do so, it gives a fixed address while each GPU is new, and the owner's domain and the tunnel sit in one Cloudflare account.

## Considered options

- **Tailscale for the Host's Phone and Funnel for the Session address.** Replaced: each session's GPU is a new machine that would have to join the owner's Tailscale network, which hasn't been shown to work inside RunPod.
- **RunPod's own public web address for each GPU.** Rejected: it changes with every GPU, and RunPod documents a 100 s limit on connections through it.
- **A password or a secret link for signing in.** Rejected: a password is one more thing to type, store and leak, and sign-in with Google proves who someone is without the app keeping anything.
- **Hosting the Front desk on an old MacBook at home.** Rejected: it no longer gets security updates while holding the key that spends the owner's money, and a home power or internet cut would stop anyone starting a session.
- **The Front desk carrying audio between Phones and the GPU.** Rejected: an hour of audio per Phone would flow through a machine chosen to be small and cheap, and its outage would drop live sessions.

## Consequences

- The Session app knows nothing of the Front desk beyond the pass a Phone arrives with and the three jobs it offers, which GPU startup calls to answer the Front desk asks (ADR 42).
- Google's sign-in token comes straight from Google's token endpoint over TLS, so its signature isn't checked, as the sign-in standard permits (OpenID Connect Core 3.1.3.7). Its audience, issuer, expiry and verified email are checked, and no sign-in library is added.
