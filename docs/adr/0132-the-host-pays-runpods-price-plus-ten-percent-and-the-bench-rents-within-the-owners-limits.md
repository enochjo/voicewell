# 132. The Host pays RunPod's price plus 10%, tested in Stripe's test mode, and the Bench rents within the owner's limits

**Absorbs:** ADRs 45, 49 and 58. They don't disagree.

**Status:** Fixed by the owner (ADR 101), all of it; the owner changed the Bench's limits section in spec #381.

## Anyone may host, and the Host pays RunPod's price plus 10% in Credits

Anyone with a Google account may sign in at the Front desk, and whoever starts a session is its Host and pays for it from their Credits; guests join by the session's invite link without signing in, as in a video meeting. Nobody, the owner included, has rules of their own: the owner tops up and pays like anyone.

A session costs exactly what RunPod charges for its Card, for every minute it holds the GPU, start-up and failed starts included, plus 10%. Each minute is charged as it begins, and a session ends when the Credits left can't cover its next minute, so Credits never go below zero and every minute on a receipt is one that was paid for. Sessions run only on Secure Cards, cheapest first.

Credits are counted in dollars and bought in fixed amounts through Stripe's own checkout page. A top-up adds what was paid less Stripe's fee, and Credits are spent oldest purchase first, so any Account can refund its unspent Credits from the last 90 days itself, except while it hosts a live session. Stripe's fee is never refunded.

A session can't start on Credits that don't cover its first minute. It warns at the start when they are low and on the Host's Phone when they cover 5 more minutes, and ends when they can't cover the next minute unless the Host tops up first. The Front desk, which watches the Credits, shows that warning on the Host's Phone page itself, since the page is open at its address (ADR 110); it is not something the Front desk asks of the Session app (ADR 131). A session also ends once the Host's Phone has been gone for the Away limit; the Host signing in again within it takes their place back.

We chose this because the owner wants pricing anyone can check line by line: every figure on a receipt comes from RunPod's or Stripe's own price, and the one thing added is a stated 10% of the GPU's cost.

## Payments are tested in Stripe's test mode until launch

Until Voicewell launches as a paid service, Credits are bought through Stripe's test mode: the same code as at launch, with test keys and test cards, so no real money moves and the app has no free mode of its own. Launching swaps in the live keys. RunPod's GPUs are still paid for in real money during testing.

We chose this because a free mode would be a second set of rules, with edge cases to build and then throw away, while Stripe's test mode tests the real thing.

## The Bench rents without asking within the owner's limits

A Bench rental starts its GPUs without asking when its quote fits the owner's limits. The Rental limit caps the quoted cost of one rental. The Day limit caps what RunPod has charged the account today, by RunPod's own billing day, plus the new quote. The Bench's Price limit caps what each GPU costs an hour. A quote past any limit rents nothing and stops, saying which limit it passes and by how much; there is no typed yes. The limits are the owner's limits constant in the code, and the owner raises one by merging a pull request that changes it, not in a settings file. Every rented GPU is always ended, even on failure. This covers every Bench rental: a remake of Recorded hearings and, when they return (ADR 102), the live replay and the Phone ladder. Live sessions are untouched; whoever starts one starts its GPU (ADR 130).

An agent rents only when it's needed: the Bench refuses to play because its Recorded hearings are stale, or the issue being worked on asks for a live replay or a Phone ladder. A change that makes the Recorded hearings stale remakes them as part of the same change. The real cost the Bench reports at the end of a rental goes in that change's pull request, so the owner sees what was spent when deciding the merge.

We chose this because the typed yes kept agents from ever renting, and a quote past a limit now stops rather than asks. An agent has no keyboard, so it always declined. A Bench that couldn't play waited on the owner, and agents wrote throwaway scripts to force stale hearings to match instead. A rental costs a few cents, far less than the waiting did. The Day limit stops a run of small rentals that each fit the Rental limit. It counts all of the account's RunPod spend, sessions included, because RunPod reports spend per GPU and telling the Bench's GPUs apart would mean naming every rental and keeping track of the names. A session costs a few cents an hour, so it barely moves the total.

RunPod posts its billing hours late, so straight after a rental its figure reads low or nothing (#78, #81). So the Bench also keeps a Rental record of each run's GPUs on the Home shelf, and today's own rentals, by price and time, count toward the Day limit instead of RunPod's figure when they come to more. RunPod's billing stays what the Day limit counts; the record only covers its delay.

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
- **A typed yes for a quote past a limit.** Removed in spec #381: no one is at the keyboard when an agent runs the Bench, so the question only ever declined, and the owner raising the limit by pull request leaves a record of what was agreed.
- **The limits in a settings file.** Rejected: a setting can be changed by whoever runs the command, while a pull request the owner merges can't.
- **The agent states with each command how much it agrees to spend.** Rejected: whoever runs the command would set their own limit, so the limit would protect nothing, and nothing would cap a day of rentals.
- **A Rental limit alone.** Rejected: nothing would stop an agent that rents again and again.
- **A Day limit counting only the Bench's GPUs.** Rejected: it needs every rental named and the names checked, for a difference of a few cents.
- **A record of past rentals kept by the Bench, in place of RunPod's billing.** Rejected: RunPod's billing already holds it. The Rental record kept now only stands in while RunPod's billing is late.
