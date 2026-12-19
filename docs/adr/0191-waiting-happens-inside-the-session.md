# 191. Waiting happens inside the session

**Status:** Accepted for spec #1079, built for #1084, #1085 and #1088, written for #1089.

There is no loading screen. Tapping Start session takes the Host straight to the session place, where a start-up bar spans the page where the first Bubble will appear. It fills in a neutral colour, since it can't be tapped yet, and says each real step in plain words: "Finding a computer…", then "Setting up…". Once the session is ready, it turns teal and becomes **Start session**; that one tap starts the session and the Host's mic, so there is no separate Record step. iPhone lets a page use the mic only after a tap, and this tap is it.

The wait is useful time:

- The Front desk's start answer carries the Session address and Invite link from the first moment, so the Host can invite people while waiting.
- A Guest who opens the Invite link before the session is ready waits on the same bar, saying "The session is starting…", which becomes their **Join**. If the Host ends it first, they see that the session ended before it started.
- The Host can End session from the menu while waiting, which stops the start-up and its rental, so billing stops.

The bar fills against how long start-ups have recently taken: the Front desk works out the expected length from the start-up minutes of the last ten Receipts of sessions that got ready, or three minutes when there are none, and hands it over with each progress answer. The fill runs straight to 80%, then keeps creeping toward full without reaching it, so a slow start-up never looks frozen.

We chose this because the old start-up was its own screens ("Starting the session…", a bar that sat empty while a GPU was found, filled on an untimed two-minute guess and froze at 95%, then a separate "The session is ready. [Record]" step) and looked stuck or broken. Waiting where the captions will be shows where they will come, lets the wait be used for inviting, and ends in the one tap the mic needs anyway.

## Considered options

- **A loading screen, then the session.** We had this and dropped it: a screen with nothing to do but wait, and an extra Record tap after it.
- **Starting the mic as soon as the session is ready, with no tap.** Not possible: iPhone needs a tap before a page may use the mic.
- **A spinner with no fill.** Rejected: it says nothing about how long is left.
- **A fill on a fixed guess.** We had this and dropped it: real start-ups vary with the GPU found, so a fixed guess either froze or finished early.
- **Making the bar teal from the start.** Rejected: teal marks what can be tapped, and the bar can't be until it is ready (#1077).

## Consequences

- The Host is billed from the moment the GPU is rented: each start-up minute begun, then the session's, including the seconds before they tap Start session, with no warning. Ending while waiting charges only the start-up minutes begun.
- An Invite link carries the start's Guests' mark, so it works before the session is ready; the Front desk answers it with the start-up's progress until it is.
- A Guest whose Host's start fails is sent to Ended, told the session couldn't start, since there is nothing for them to start.
