# 228. Anyone can run Voicewell on their own machine

`src/voicewell/own_machine/` is a program beside the Front desk. It loads the models once, serves the same Phone page, and runs one session at a time. What both share is in `src/voicewell/hosting/`.

- **The Host link signs in.** Its secret becomes the page's sign-in, so the page needs no second way to host. A new link shuts out the old.
- **An Account's money and Members are each there or not**, and the page draws from that. It never asks where it runs. The server says where sound goes.
- **The machine is its own certificate authority**, as phones give the mic only over HTTPS. The authority can vouch only for home networks' addresses. We send no HSTS, which would forbid passing the warning.
- **Someone with an HTTPS address uses that instead.** Voicewell then listens only on the machine itself.
- **All it keeps is in one folder**, `own-machine/`.
- **Later starts ask the internet for nothing.**
- **Phones get the home network's address**, never a VPN's.
- **Enter alone chooses no Translator.**

We rejected:

- **The whole Front desk, with RunPod and Stripe switched off.** Most of it is rented GPUs and money.
- **An "at home" flag on the page**.
- **A tunnel**, as the sound passes through someone else.
- **Plain HTTP**, as no phone gives it the mic.

The cost: phones show a warning, and some iPhones must trust the certificate first. A Group can't be deleted there yet, only its voices.
