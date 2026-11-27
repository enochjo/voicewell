# 49. Anyone may host a session, and the Host pays RunPod's price plus 10% in Credits

**Status:** Fixed by the owner (ADR 61).

Anyone with a Google account may sign in at the Front desk, and whoever starts a session is its Host and pays for it from their Credits; guests join by the session's invite link without signing in, as in a video meeting. A session costs exactly what RunPod charges for its Card, for every minute it holds the GPU, start-up and failed starts included, plus 10%. Each minute is charged as it begins, and a session ends when the Credits left can't cover its next minute, so Credits never go below zero and every minute on a receipt is one that was paid for. Credits are counted in dollars and bought in fixed amounts through Stripe's own checkout page. A top-up adds what was paid less Stripe's fee, and Credits are spent oldest purchase first, so any Account can refund its unspent Credits from the last 90 days itself, except while it hosts a live session, and Stripe's fee is never refunded. Nobody, the owner included, has rules of their own: the owner tops up and pays like anyone. We chose this because the owner wants pricing anyone can check line by line: every figure on a receipt comes from RunPod's or Stripe's own price, and the one thing added is a stated 10% of the GPU's cost.

A session can't start on Credits that don't cover its first minute, warns at the start when they are low and on the Host's Phone when they cover 5 more minutes, and ends when they can't cover the next minute unless the Host tops up first. The Front desk, which watches the Credits, shows that warning on the Host's Phone page itself, since the page is open at its address (ADR 54); it is not something the Front desk asks of the Session app (ADR 42). It also ends once the Host's Phone has been gone for the Away limit; the Host signing in again within it takes their place back. Sessions run only on Secure Cards, cheapest first.

## Considered options

- **One flat price per minute.** Rejected: an amount the owner sets is one more thing to trust, while RunPod's price plus 10% can be checked.
- **10% on Stripe's fee as well.** Rejected: a few cents per top-up for a rule that is harder to state and check.
- **Hosts not paying for start-up or failed starts.** Rejected: the owner pays RunPod for those minutes, and they belong to the session that caused them.
- **The owner's sessions free, or Credits granted by hand.** Rejected: a second set of rules for one person, and Credits that come from no payment can't be refunded automatically.
- **Choosing RunPod's Secure or cheaper Community machines per session.** Rejected: now that the Host pays for failed starts, Community's lower price is eaten by its slower, less reliable starts, and the choice cost a setting, a prompt and a remembered preference.
- **A fixed longest length for a session, or a length the Host picks at the start.** Rejected: running out of Credits already caps the Host's spending, and the Away limit ends a session its Host has left.
- **Any Group member ending or taking over a session from the Front desk.** Rejected for the Away limit, which needs no new screen.
- **Refunds only by hand from Stripe's dashboard.** Rejected: work for the owner on every request, and a power only the owner holds.
