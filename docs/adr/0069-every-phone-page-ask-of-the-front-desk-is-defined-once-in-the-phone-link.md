# 69. Every Phone page ask of the Front desk is defined once, in the Phone link, and generated for the Phone page

**Status:** Today's approach, open to change by a new ADR (ADR 61). ADR 80 amends how its asks are built and listed: by the one mechanism every ask shares, and in an explicit list, not by being defined. ADR 87 amends its last consequence: the deploy gate is an ask built by that mechanism, defined beside the Phone page asks. The rest stands.

Every Phone page ask, one thing the Phone page asks the Front desk, is defined once, in the Phone link, which holds both ends of everything the Phone page says to anyone. An ask's definition gives where on the Front desk it is asked, how, and every answer it may get. Each answer carries its name, its kind, as the Session app's messages to a Phone carry theirs (ADR 40), and the Phone page chooses what to show by that name. Today there is one ask, starting a session, with two answers: the Host's way in, `way_in`, with the Session address and a Host pass, and that the session couldn't start, `start_failed`, with why in words for the Host.

Both ends follow from the definition, as the Front desk asks do in GPU startup (ADR 42). Defining an ask is what has the Front desk answer it: the Phone link gives the Front desk's routes for every Phone page ask, each answered through the job its definition names, from the jobs the Front desk's startup hands it, so the Phone link uses nothing of Renting and the Front desk writes no answer by hand. Defining an ask is also what has the Phone page carry it: the Phone link's browser half, the one generated file that already holds the Phone connection's messages, gains where each ask is made, a type for each of its answers, and the data the page checks an arriving answer against. The one check command fails when that file differs from the definitions. The Phone page reads each arriving answer against that data, and one it can't read as one of its ask's answers is treated as the Front desk not being reached, so a bad answer never becomes a wrong screen. The Front desk's tests read each answer through the same definition. A new ask, such as signing in, is its definition and the job that answers it, and nothing else.

Every answer to an ask is sent the same way, as a success, and is told apart only by its name. A session that couldn't start is an ordinary answer from Renting, not an error the Front desk translates, so there is no second signal, such as an error status, to keep in step with the name.

We chose this because the answer to starting a session, and the address it was asked at, were written twice by hand, in Python where the Front desk answered and in TypeScript where the Phone page read it, and a third time in the Front desk's tests. Renaming a field, or changing how "couldn't start" was told apart from "started", on one side failed no check; only the slower journeys or a Host in a real session would notice. That is the drift ADR 40 stopped for the Phone connection and ADR 42 stopped for the Front desk asks, and this follows their pattern. Signing in, Groups, Credits and the Invite link are all asks still to come, and each would have been another hand-written pair.

## Considered options

- **A separate definition beside the Front desk, with its own generator.** Rejected. It makes a second generated file and a second check beside the Phone link's, and splits what the Phone page says across two places to read.
- **Each ask defined by the module that answers it, such as Renting for starting a session.** Rejected. The Phone page's asks would be spread over as many modules as answer them, each with its own copy for the page, and each of those modules would need to know the Phone page.
- **Hand-written copies on both sides, kept matching by review and the journeys.** Rejected. That is what drifted, and the journeys are too slow to be what catches it.

## Consequences

- The Front desk's answer to whether any session is live or starting is not a Phone page ask. Only the deploy workflow and the account scripts read it (ADR 28), so it stays as written.
