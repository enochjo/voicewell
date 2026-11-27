# 45. The Bench rents without asking within the owner's limits

**Status:** Fixed by the owner (ADR 61).

A paid Bench job starts a GPU without asking when its quote fits two limits the owner sets in the Bench section of the settings file. The Rental limit caps the quoted cost of one rental. The Day limit caps what RunPod has charged the account today, by RunPod's own billing day, plus the new quote. A quote that fits neither waits for a typed yes as before, and every rented GPU is always ended, even on failure. This covers every paid Bench job: making Recorded hearings and, when they return (ADR 51), the live replay and the Phone ladder. Live sessions are untouched; whoever starts one starts its GPU (ADR 26).

An agent rents only when it's needed. That means the Bench refuses to play because its Recorded hearings are stale, or the issue being worked on asks for a live replay or a Phone ladder. A change that makes the Recorded hearings stale remakes them as part of the same change. The real cost the Bench reports at the end of a rental goes in that change's pull request, so the owner sees what was spent when deciding the merge.

We chose this because the typed yes kept agents from ever renting. An agent has no keyboard, so it always declined. A Bench that couldn't play waited on the owner, and agents wrote throwaway scripts to force stale hearings to match instead. A rental now costs a few cents, far less than the waiting did. The Day limit stops a run of small rentals that each fit the Rental limit. It counts all of the account's RunPod spend, sessions included, because RunPod reports spend per GPU and telling the Bench's GPUs apart would mean naming every rental and keeping track of the names. A session costs a few cents an hour, so it barely moves the total.

## Considered options

- **Always ask.** Replaced. Agents never rented, and the Bench stayed unplayable until the owner was at the keyboard.
- **The agent states with each command how much it agrees to spend.** Rejected. Whoever runs the command would set their own limit, so the limit would protect nothing, and nothing would cap a day of rentals.
- **A Rental limit alone.** Rejected. Nothing would stop an agent that rents again and again.
- **A Day limit counting only the Bench's GPUs.** Rejected. It needs every rental named and the names checked, for a difference of a few cents.
- **A record of past rentals kept by the Bench.** Rejected. RunPod's billing already holds it.
