# 144. A small Bench that plays only its own checkout, compared by reading two results files, on one GPU at a time that ends itself

**Status:** Fixed by the owner (ADR 101), all of it, in spec #433 (3 December 2026). **Supersedes** these parts of earlier ADRs, each of which points here:

- **ADR 132:** "The Bench rents without asking within the owner's limits": the Rental limit, the Day limit, the Rental record and a rental of several GPUs. The Bench's Price limit stays, at $1 an hour.
- **ADR 140:** "The Tuning clip set", main beside the branch on the scoreboard, Real moves, and a Scenario sized by the moves its clips can tell apart.
- **ADR 141:** a Bench run remaking stale Recorded hearings on rented GPUs, "within the owner's limits", clearing, and a hearing per kind of Card.
- **ADR 142:** Real moves, the per-clip average as the headline, "The branch is compared with main's newest result" and everything under it, Sides, a Bench run on main being refused, and the Quick look's six clips and its rules for main.
- **ADR 143:** First shown and Final being marked as Real moves.

## The Bench is a practice ground, and comparing is the agent's job

The Bench had grown to about 7,700 lines of its own code and 2,500 of tests, and the owner could no longer see what was in it or why. Most of it was machinery around the practice ground: playing main in a second checkout or reusing main's newest result, a Real move test the owner couldn't read, a Tuning clip set whose tuning was done, and a rental layer over up to four GPUs with day records and clearing. The owner chose a small Bench instead.

A Bench run plays **only the code of the checkout it is run in**, in its own process, **one Test clip at a time** so the 8 GB Mac stays usable, and never rents a GPU. A run on main is allowed, so main can be the "before". Runs on one Mac still take turns, and a run says when it is waiting. There are two ways to run:

- **`scripts/bench`**, the **Quick look**: the first 3 Test clips of every Scenario, the same 21 every time.
- **`scripts/bench --full`**: the first 10 of every Scenario, 70 clips, which include the Quick look's.

Clips are chosen by their position in the Test clip set, which stays whole: all 30 clips of each Scenario, its recipes and its fingerprint are unchanged, and clips 11 to 30 stay on disk, unplayed, for when more are wanted.

Each run writes **one results file**, named by when it started and its branch, and never reads one back. It says which commit and branch it scored, whether the checkout had uncommitted changes, whether it was a Quick look or a full run, the Test clip set's fingerprint, the Measures scored, each Scenario's results and each Test clip's. To compare, an agent scores before changing anything, makes the change, scores again the same way, and reads the two files side by side; there is no compare command. A pull request that may move a score shows its before and after for each Scenario. Small differences in a Scenario's headline are a tie, judged by the agent and the owner, not by a test.

**Each Scenario's headline is the share of all its words that came out wrong**: tcpWER pooled over the Scenario's clips, all errors over all reference words, with ADR 142's CHiME-8 clean-up and 5-second collar unchanged, so a longer clip weighs more. The other Measures are scored as before, and each one holding an ADR 100 limit is still marked passed or broken per Scenario, with no verdict across Scenarios. The summary printed at the end words one side, Scenario by Scenario, with no Real move or confidence wording.

## Recorded hearings are remade on one GPU at a time that ends itself

A run whose clips lack a usable Recorded hearing stops before playing and names `scripts/bench remake-hearings`, so renting is always a deliberate step of its own. That command remakes only the missing Recorded hearings of the clips a full run plays, keeps each as soon as it is made, and on a second call carries on with what is still missing. It rents **one GPU at a time**, two remakes started together on one Mac taking turns to check and rent, on the cheapest Card at or under **the Bench's Price limit of $1 an hour**, through the RunPod port sessions use. Every GPU it rents:

- **ends after one hour**, whatever happens. The Mac ends it an hour after asking for it, and that is the guaranteed safeguard. The GPU also stops itself an hour after its work starts, from its own side, so it stops even if the Mac sleeps, crashes or loses its connection: a detached timer on it runs RunPod's own stop command with the key RunPod gives each GPU for itself. The owner's own RunPod key is never placed on a GPU. Whether that GPU's own key is allowed to stop it has **not yet been confirmed by a real test**; if it isn't, the Mac's end is the only end and nothing else changes.
- **has its Runpod log kept before it is ended**, whether its work succeeds, fails or is interrupted, so a failed remake can always be diagnosed.
- is ended when its work is done, when it fails, when RunPod can't run it, and on Ctrl-C, even one landing while the GPU is being rented, and the remake says what it rented, for how long and what it cost.

A Test clip has Recorded hearings for one kind of Card: the Hearings shelf keeps one per way of hearing and set of beats asked, whichever Card heard it first, and a remake asks only for clips with no hearing that replays. Hearings kept before this, named by their Card too, stay where they are and replay as before. ADR 141's rule for when a Recorded hearing is stale is unchanged.

We chose these two money rules alone, the $1 an hour Price limit and the one-hour end, because together they cap any one GPU at about $1, and only one is rented at a time. The Day limit, the Rental limit and their shared records were more rules than the owner asked for.

## Considered options

- **Comparing with main inside the Bench**, by a second checkout or main's newest result (ADR 142). Removed: about 1,500 lines and the most fragile part. The owner preferred agents reading two results files.
- **The Real move test**, a 95% confidence range per Scenario. Removed: the owner couldn't read it, and it needed many clips to say anything.
- **Playing all 30 clips of each Scenario.** Rejected: a few per Scenario show any move worth acting on, and 210 clips took far longer.
- **Deleting clips 11 to 30.** Rejected: they cost money to compose and hear, and may be played later.
- **The Tuning clip set and `scripts/bench tune`** (ADR 140). Removed: milestone 2's tuning, its one job, is done. Its folder is deleted from the owner's Mac by hand, never by the Bench.
- **Up to four GPUs per remake, the Day limit, the Rental limit and the Rental record** (ADR 132). Removed: one GPU at a time under the one-hour end and the Price limit caps the spend more simply.
- **Clearing hearings after 30 days, and a hearing per kind of Card** (ADR 141). Removed: one Card's hearings are enough, and nothing needs clearing.
- **Playing four clips at once.** Rejected: on the 8 GB Mac it used about 5.6 GB and made the Mac unusable during a run.
- **Putting the owner's RunPod key on the GPU so it can surely stop itself.** Rejected: a key on a rented machine can be read by what runs there; the Mac's own one-hour end already bounds the cost.

## Consequences

- A Quick look and a full run are never compared with each other: their results files say which they were.
- A GPU that stopped itself is not listed by RunPod as running, so the next remake doesn't see it, and it bills for its disk, about $0.007 an hour, until deleted by hand.
- Comparing two runs that scored different commits on the same clips is the agent's judgment; the Bench doesn't check that the "before" is the right one.
