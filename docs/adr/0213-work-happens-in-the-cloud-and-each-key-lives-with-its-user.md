# 213. Work happens in the cloud, and each key lives with its user

Claude works in a cloud session. The owner's Mac is a side machine that shows the simulated iPhone, and work goes on without it.

Each key lives only with the program that uses it: the live server's at Fly, a GPU's at RunPod, a deploy's at GitHub, and Claude's in its cloud environment. `docs/accounts.md` says what each must allow. Claude's keys are its own, so one can be cancelled without touching the live server. The Benchmark has its own bucket, as the key to the Home shelf also opens the copy of the database, with people's Accounts and voices.

The cloud adds a network secret to a request as it leaves, so Claude can use it but not read it. A program run by Claude therefore sends no key of its own to RunPod or Fly, and goes through the cloud's proxy.

We rejected a set-up wizard that kept every key in the Mac's Keychain and copied it to where it was used. The accounts are made once, and the copies drifted apart.
