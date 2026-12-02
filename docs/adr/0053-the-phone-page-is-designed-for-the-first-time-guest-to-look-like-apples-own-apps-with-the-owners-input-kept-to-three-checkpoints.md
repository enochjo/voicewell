# 53. The Phone page is designed for the first-time guest, to look like Apple's own apps, with the owner's input kept to three checkpoints

**Status:** Fixed by the owner (ADR 61). ADR 91, also fixed by the owner, removes the journey tests while the Bench is the work: between checkpoints, nothing taps through the page.

The Phone page's goal, in order: one cohesive, beautiful page that feels like a well-made iPhone app from the first screen to the last; as little of the owner's input as possible; and only then, speed of delivery. The person every trade-off is decided for is a guest who has never seen Voicewell: they open a link someone texted them, go straight in without being asked their name, tap once to turn on the mic, and read in their own language with nothing to learn. The Host's screens come second, since Hosts are fewer and more motivated. The page looks like Apple's own apps, such as Messages, Settings and Notes, with Apple's type, colours and spacing, one accent colour, and light or dark following the phone's own setting. Voicewell's personality is kept to the session screen: its Bubbles and the mic ring. A stranger who lands at Voicewell's address without an invite sees one calm screen in the same style, with a sentence on what Voicewell does, the pricing sentence and "Sign in with Google".

The owner looks at the page at three checkpoints and no others: a feel test of the kit on their iPhone; every screen with made-up data, as one page of screenshots and a walk-through on the iPhone; and a real session in a real room. Between checkpoints, journey tests do the tapping, and whoever builds the page makes every design and technical choice within this ADR and records it. The owner is asked only about what costs money, what changes what a person can do in the product, the checkpoints, and merging to main.

We chose this because the owner is neither a designer nor an engineer, and wants the most cohesive result for the least input. Following Apple's own apps makes cohesion nearly free, since the kit already draws them, and every iPhone user already knows their gestures. A page effortless for the first-time guest is effortless for everyone. Fixed checkpoints replace a stream of small design questions.

## Considered options

- **A distinctive Voicewell brand, with its own colours, type and character.** Rejected: more memorable, but it needs design rounds where the owner reacts to options, and gives screens more ways to drift apart.
- **Designing first for the Host.** Rejected: Hosts can afford an extra tap; a guest who meets a hurdle drops out of the meeting.
- **Asking a guest's name when they join.** Rejected: a step for every guest every time, and it wouldn't say which voice is theirs, since the Phone that hears someone best is often not their own. Voices are named in the People list instead.
- **A marketing site for strangers.** Rejected: more to design and review, for people who mostly arrive by an invite.
- **The owner reviewing each screen as it is made.** Rejected: many small questions the owner can't judge, for no better result.

## Consequences

- Design choices that would need the owner's eye between checkpoints are made by following Apple's own apps.
