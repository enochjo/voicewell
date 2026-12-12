# 132. The Host pays RunPod's price plus a markup

The Host pays, from prepaid Credits, RunPod's price for the session's GPU for every minute it is held, start-up and failed starts included, plus a markup set in code. Guests join free. Each minute is charged as it begins, and a session ends when Credits can't cover the next one. Credits are dollars bought through Stripe's checkout, added less Stripe's fee, and refundable by the Account within 90 days. Until launch, payments run in Stripe's test mode with the same code.

We chose this so every figure on a receipt can be checked against RunPod's or Stripe's own price.
