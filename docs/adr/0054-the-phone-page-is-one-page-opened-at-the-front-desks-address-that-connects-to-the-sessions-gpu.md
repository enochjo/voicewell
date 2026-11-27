# 54. The Phone page is one page opened at the Front desk's address, which connects to the session's GPU

**Status:** Fixed by the owner (ADR 61).

The Phone page is one page, always opened at the Front desk's address, whether someone is signing in, managing Groups and Credits, or in a session. The Front desk serves its built files. When a session starts, or a guest opens an invite link, the same page learns the Session address from the Front desk and opens its Phone connections there; it never moves to another address. The invite link and the Host's way in are addresses at the Front desk, which knows where each Group's live session runs. Audio and lines still go straight between the Phones and the GPU, never through the Front desk (ADR 27), and the GPU no longer serves pages at all.

We chose this because ADR 52's one floating button opens Groups, Credits and You on every screen, a session's included, and outside a session there is no GPU to serve a page. With the page on the GPU, starting a session would jump to another address, and Groups or Credits in a session's sheet would take a person out of the session.

## Considered options

- **Two pages: the Front desk's for signing in, Groups and Credits, and the GPU's for the session.** Rejected: a jump to another address when a session starts, and a session's sheet that leaves the session to show Groups or Credits.
- **The Front desk passing the session's lines through itself.** Rejected for the reasons in ADR 27: an hour of audio per Phone through a small machine, and its outage would drop live sessions.

## Consequences

- If the Front desk is down, a page already open keeps its session, but a reload can't reach the session until the Front desk is back. So the Front desk can't drop a running meeting for pages already open, but it can for reloads (ADR 27).
- The Session app accepts Phone connections from a page served at another address, the Front desk's, and from no other.
- The page is built once while the Front desk's image is built, and the Front desk serves it; Node never runs in the Front desk or on a GPU (ADR 38).
