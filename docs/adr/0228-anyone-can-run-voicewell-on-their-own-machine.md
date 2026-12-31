# 228. Anyone can run Voicewell on their own machine

`src/voicewell/own_machine/` is a program beside the Front desk. It serves the same Phone page and runs one session at a time. What both share is in `src/voicewell/hosting/`.

- **The Host link signs in**, once the server says so. The Front desk never does, so a crafted link does nothing there. A new link shuts out the old.
- **An Account's money and Members are each there or not**, and the page draws from that. The server says where sound goes.
- **The machine is its own certificate authority**, and can vouch only for home networks' addresses. We send no HSTS, which would forbid passing the warning.
- **API keys are in the Keychain** or Linux's password store, never a file. Without one, each start asks.
- **All else it keeps is in one folder**, `own-machine/`.
- **Later starts need no internet**, bar a Translator (ADR 229).
- **Phones get the home network's address**, no VPN's.
- **Each start asks**. Enter takes the last answer, each kept at once, even for another Translator. It gives no advice.

We rejected:

- **The whole Front desk, with RunPod and Stripe switched off.** Most of it is rented GPUs and money.
- **An "at home" flag on the page**.
- **A tunnel**, as the sound passes through someone else.
- **Plain HTTP**, as no phone gives it the mic.

The cost: phones show a warning, and some iPhones must trust the certificate. A Group can't be deleted there yet, only its voices.
