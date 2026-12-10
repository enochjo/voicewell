# 132. The Host pays RunPod's price plus 10%, tested in Stripe's test mode, and the Bench rents without asking

**Absorbs:** ADRs 45, 49 and 58. They don't disagree.

**Status:** Fixed by the owner (ADR 103), all of it; the owner changed the Bench's limits section in spec #381, and ADR 144 (spec #433) replaced its Rental limit, Day limit, Rental record and rentals of several GPUs with one GPU that ends itself after an hour; spec #443 made that GPU delete itself, when done and an hour after it boots, with no Mac watching it.

**Replaced in part by ADR 161:** sessions renting from the owner's Card list, and a remake renting on "the one Card its job settings name". Every GPU, a session's or a remake's, is now on the Card the Card picker chooses by the Card rule.

## Anyone may host, and the Host pays RunPod's price plus 10% in Credits

Anyone with a Google account may sign in at the Front desk, and whoever starts a session is its Host and pays for it from their Credits; guests join by the session's invite link without signing in, as in a video meeting. Nobody, the owner included, has rules of their own: the owner tops up and pays like anyone.

A session costs exactly what RunPod charges for its Card, for every minute it holds the GPU, start-up and failed starts included, plus 10%. Each minute is charged as it begins, and a session ends when the Credits left can't cover its next minute, so Credits never go below zero and every minute on a receipt is one that was paid for. Sessions run only on Secure Cards the Card rule allows (ADR 161).

Credits are counted in dollars and bought in fixed amounts through Stripe's own checkout page. A top-up adds what was paid less Stripe's fee, and Credits are spent oldest purchase first, so any Account can refund its unspent Credits from the last 90 days itself, except while it hosts a live session. Stripe's fee is never refunded.

A session can't start on Credits that don't cover its first minute. It warns at the start when they are low and on the Host's Phone when they cover 5 more minutes, and ends when they can't cover the next minute unless the Host tops up first. The Front desk, which watches the Credits, shows that warning on the Host's Phone page itself, since the page is open at its address (ADR 110); it is not something the Front desk asks of the Session app (ADR 131). A session also ends once the Host's Phone has been gone for the Away limit; the Host signing in again within it takes their place back.

We chose this because the owner wants pricing anyone can check line by line: every figure on a receipt comes from RunPod's or Stripe's own price, and the one thing added is a stated 10% of the GPU's cost.

## Payments are tested in Stripe's test mode until launch

Until Voicewell launches as a paid service, Credits are bought through Stripe's test mode: the same code as at launch, with test keys and test cards, so no real money moves and the app has no free mode of its own. Launching swaps in the live keys. RunPod's GPUs are still paid for in real money during testing.

We chose this because a free mode would be a second set of rules, with edge cases to build and then throw away, while Stripe's test mode tests the real thing.

## The Bench rents without asking, on its own Card

A remake of Recorded hearings rents its GPU without asking, on the Card the Card picker chooses (ADR 161), one GPU per remake, which RunPod deletes when its work ends and stops two hours after it was rented, whatever happens, with no Mac watching it (ADRs 144 and 161). The Card rule's price limit is a constant in Renting's code, and the owner changes it by merging a pull request that changes it, not in a settings file; there is no typed yes. Live sessions are untouched; whoever starts one starts its GPU (ADR 130).

An agent rents only when it's needed: a Bench run stops because Recorded hearings are missing or stale, or the issue being worked on asks for a rental. What a remake reports it spent goes in that change's pull request, so the owner sees it when deciding the merge.

We chose this because the typed yes kept agents from ever renting. An agent has no keyboard, so it always declined, a Bench that couldn't play waited on the owner, and agents wrote throwaway scripts to force stale hearings to match instead. A rental costs a few cents, far less than the waiting did. A GPU within the Card rule's price limit that RunPod stops within 2 hours already caps any rental (ADRs 144 and 161).

## Considered options

- **One flat price per minute.** Rejected: an amount the owner sets is one more thing to trust, while RunPod's price plus 10% can be checked.
- **10% on Stripe's fee as well.** Rejected: a few cents per top-up for a rule that is harder to state and check.
- **Hosts not paying for start-up or failed starts.** Rejected: the owner pays RunPod for those minutes, and they belong to the session that caused them.
- **The owner's sessions free, or Credits granted by hand.** Rejected: a second set of rules for one person, and Credits that come from no payment can't be refunded automatically.
- **Choosing RunPod's Secure or cheaper Community machines per session.** Rejected: now that the Host pays for failed starts, Community's lower price is eaten by its slower, less reliable starts, and the choice cost a setting, a prompt and a remembered preference.
- **A fixed longest length for a session, or a length the Host picks at the start.** Rejected: running out of Credits already caps the Host's spending, and the Away limit ends a session its Host has left.
- **Any Group member ending or taking over a session from the Front desk.** Rejected for the Away limit, which needs no new screen.
- **Refunds only by hand from Stripe's dashboard.** Rejected: work for the owner on every request, and a power only the owner holds.
- **A free mode in the code while testing, with payments switched on at launch.** Rejected: a second set of rules to build and throw away.
- **The Bench always asks before renting.** Replaced: agents never rented, and the Bench stayed unplayable until the owner was at the keyboard.
- **A typed yes for a quote past a limit.** Removed in spec #381: no one is at the keyboard when an agent runs the Bench, so the question only ever declined, and the owner changing what the Bench rents by pull request leaves a record of what was agreed.
- **The limits in a settings file.** Rejected: a setting can be changed by whoever runs the command, while a pull request the owner merges can't.
