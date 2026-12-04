# 144. A small Bench that plays only its own checkout, compared by reading two results files, its hearings remade on a GPU that deletes itself

**Status:** Fixed by the owner (ADR 101), all of it, in spec #433 (3 December 2026); spec #443 (4 December 2026) changed how a remake's GPU ends, from the Mac watching it to the GPU deleting itself; spec #470 added the translated run and made a run one Group's meetings; on 4 December 2026 the owner removed the full run, rested three Scenarios and cut the translated run to the Typical table's 3 clips. **Supersedes** these parts of earlier ADRs, each of which points here:

- **ADR 132:** "The Bench rents without asking within the owner's limits": the Rental limit, the Day limit, the Rental record and a rental of several GPUs. The Bench's Price limit stays, at $1 an hour.
- **ADR 140:** "The Tuning clip set", main beside the branch on the scoreboard, Real moves, and a Scenario sized by the moves its clips can tell apart.
- **ADR 141:** a Bench run remaking stale Recorded hearings on rented GPUs, "within the owner's limits", clearing, and a hearing per kind of Card.
- **ADR 142:** Real moves, the per-clip average as the headline, "The branch is compared with main's newest result" and everything under it, Sides, a Bench run on main being refused, and the Quick look's six clips and its rules for main.
- **ADR 143:** First shown and Final being marked as Real moves.

## The Bench is a practice ground, and comparing is the agent's job

The Bench had grown to about 7,700 lines of its own code and 2,500 of tests, and the owner could no longer see what was in it or why. Most of it was machinery around the practice ground: playing main in a second checkout or reusing main's newest result, a Real move test the owner couldn't read, a Tuning clip set whose tuning was done, and a rental layer over up to four GPUs with day records and clearing. The owner chose a small Bench instead.

A Bench run plays **only the code of the checkout it is run in**, in its own process, **one Test clip at a time** so the 8 GB Mac stays usable, and never rents a GPU. A run on main is allowed, so main can be the "before". Runs on one Mac still take turns, and a run says when it is waiting. There is one way to run, **`scripts/bench`**, the **Quick look**: the first 3 Test clips of every Scenario played, the same 12 every time, about 6 minutes. Four Scenarios are played, the Typical table, Talking over each other, the Big table and Short replies: plain conversation first. The other three, the Noisy room, the Echoey room and No Phone nearby, are about the room's sound rather than the talk, and are **Resting Scenarios**: kept whole in the set, unplayed, until the owner brings them back once plain conversation is good.

**A translated run**, `scripts/bench --translate`, plays the Typical table's 3 Test clips alone, with every Stand-in Phone reading Korean, translated live by Claude Haiku (spec #470), and is run only when a change touches translation. Haiku's real time counts: the session's stepped clock pauses while a request is out, and the answer shows exactly as long after it was sent as Haiku took, so it takes about 7 minutes. It needs the internet and the owner's Anthropic key; before playing it makes one small Haiku call and stops, saying why, when that fails. Mid-run, a live translation that gives no answer leaves that clip's translation Unscored, and a failed translation of its Saved lines all at once leaves only its Translation closeness Unscored, each counted in the results file with its reason, so a failure never reads as a broken limit. Its results file says it translated, and it is compared only with a translated run of the same kind. Without the flag a run is exactly as before, with no Haiku and no internet.

Clips are chosen by their position in the Test clip set, which stays whole: all 30 clips of each Scenario, its recipes and its fingerprint are unchanged, and clips 11 to 30 stay on disk, unplayed, for when more are wanted.

Each run writes **one results file**, named by when it started and its branch, and never reads one back. It says which commit and branch it scored, whether the checkout had uncommitted changes, whether it was a Quick look or a full run, the Test clip set's fingerprint, the Measures scored, each Scenario's results and each Test clip's. To compare, an agent scores before changing anything, makes the change, scores again the same way, and reads the two files side by side; there is no compare command. A pull request that may move a score shows its before and after for each Scenario. Small differences in a Scenario's headline are a tie, judged by the agent and the owner, not by a test.

**Each Scenario's headline is the share of all its words that came out wrong**: tcpWER pooled over the Scenario's clips, all errors over all reference words, with ADR 142's CHiME-8 clean-up and 5-second collar unchanged, so a longer clip weighs more. The other Measures are scored as before, and each one holding an ADR 100 limit is still marked passed or broken per Scenario, with no verdict across Scenarios. The summary printed at the end words one side, Scenario by Scenario, with no Real move or confidence wording.

## Recorded hearings are remade on a GPU that deletes itself

A run whose clips lack a usable Recorded hearing stops before playing and names `scripts/bench remake-hearings`, so renting is always a deliberate step of its own. That command works out which Recorded hearings of the clips a Quick look plays are missing, and rents **one GPU** on the cheapest Card at or under **the Bench's Price limit of $1 an hour**, through the RunPod port sessions use. It hands the GPU its whole job in the one rental request: a start-up command, run as the GPU boots, and what that command needs. The code being played is too big for that request (RunPod takes up to 100 KB), so once the GPU is rented the Mac puts it in the remake's own folder on the Home shelf, named by when the remake started and its branch, and the start-up command fetches it from there, long before which the GPU is still booting. A remake that rents nothing keeps nothing there. The Mac then says which Card it rented, and the GPU's name on RunPod so the owner can always find and end it by hand, and that the GPU deletes itself when done or after an hour, and returns. It doesn't watch the GPU. The owner learns a remake is done when the next `scripts/bench` plays instead of naming the remake command. When no Card at or under $1 an hour is free, it rents nothing and says so.

The GPU's start-up command does everything else, in this order:

1. It starts a detached timer that **deletes the GPU one hour after it boots**, whatever happens, so it is deleted even if the Mac sleeps, crashes or loses its connection the moment after renting. A container restart runs the start-up command again and so re-arms the timer: "an hour after it boots" means its latest boot.
2. It checks that it can delete itself, by asking RunPod about itself, and deletes itself at once, doing no work, if it can't. A RunPod change can never silently break the safeguard again.
3. It fetches the code and remakes the missing hearings, keeping each one on the Home shelf as soon as it is heard, so a second remake carries on with only what is still missing.
4. It copies its log to the remake's folder on the Home shelf, so a failed remake can be diagnosed after the GPU is gone.
5. It **deletes itself**, whether the work succeeded or failed.

Steps 4 and 5 run however the command ends, after a failed check, fetch or work alike.

Both deletes, the timer's and step 5's, **try again about once a minute until RunPod confirms the delete**, or answers that the GPU is already gone (404), so an outage of RunPod's API at both moments can't leave the GPU billing (spec #489). Each failed try is written to the GPU's log, kept again on the Home shelf.

The GPU deletes itself through RunPod's own API (`DELETE https://api.runpod.io/v2/pods/$RUNPOD_POD_ID`) with **the key RunPod gives each GPU for itself alone**, and no other way. The owner's own RunPod key never leaves the Mac. A live check on 4 December 2026 rented two GPUs that deleted themselves through the API within about 15 seconds of failing the check in step 2. A third, with its timer set to one minute, was deleted by the timer, and RunPod answered 404 for it about 68 seconds after it started.

**Deleting, not stopping.** The GPU used to *stop* itself after an hour, with `runpodctl pod stop`. That never worked: the template's `runpodctl`, version 1.14.15, answers `unknown command "pod"`, so the Mac's own one-hour end had been the only safeguard. A stop would also have left a stopped GPU on the account, billing for its disk and unseen by the next remake. A delete leaves nothing behind, and a live test proved the GPU's own key is allowed to do it.

Two remakes started at the same moment rent two GPUs. Each still deletes itself within the hour, and hearings both make overwrite each other harmlessly, so the Bench has no check for it.

A Test clip has Recorded hearings for one kind of Card: the Hearings shelf keeps one per way of hearing and set of beats asked, whichever Card heard it first, and a remake asks only for clips with no hearing that replays. Hearings kept before this, named by their Card too, stay where they are and replay as before. ADR 141's rule for when a Recorded hearing is stale is unchanged.

We chose these two money rules alone, the $1 an hour Price limit and the one-hour delete, because together they cap any one GPU at about $1. The Day limit, the Rental limit and their shared records were more rules than the owner asked for.

## A run is one Group's meetings

A Bench run counts as **one Group's sessions**, in the order it plays its clips (spec #470). The Group starts empty, remembering nobody, at the start of every run, so two runs of the same code name voices alike; its file lives with the run alone, in memory, and no other run reads it. At the end of each clip, once heard, the Bench gives each Temporary voice the Voice name of the Answer-key person who said most of its words, through the same naming ask a Phone uses. A voice already showing that name is left alone; a wrong one is corrected. What Phones showed in the clip is scored before those names are given, so the Bench's naming never helps the clip's own scores; only recognition by sound in later clips does. Two scores are reported **once for the whole run**, not per Scenario, each counted by words and with no ADR 100 limit: **Named right**, the share of returning people's words shown under their own name at Final, the name their Saved line shows last, so a later recognition that renames lines already shown counts, a returning person being one in an earlier clip's Answer key; and **Named wrong**, the share of all words ever shown under a name not their speaker's, even if put right later. Who said a word of a Saved line is the Answer-key word said nearest its time, the same word first. Headline scores may shift with this, as voices with different Voice names are no longer joined; results files from before it don't compare with those after.

## Considered options

- **Comparing with main inside the Bench**, by a second checkout or main's newest result (ADR 142). Removed: about 1,500 lines and the most fragile part. The owner preferred agents reading two results files.
- **The Real move test**, a 95% confidence range per Scenario. Removed: the owner couldn't read it, and it needed many clips to say anything.
- **A full run of the first 10 clips of each Scenario, `scripts/bench --full`.** Removed by the owner (4 December 2026): at about 34 minutes, and 2½ hours translated, it took too long for what it added, and agents ran it by habit. Three clips of each Scenario are noisy, so a move of a few points is a tie; the Bench is for finding big gains.
- **A translated run of every Scenario played.** Replaced by the Typical table's 3 clips: translation is judged on plain talk, and Haiku's real time made it slow.
- **Deleting the Resting Scenarios.** Rejected: their clips and hearings cost money to make, and they come back once plain conversation is good.
- **Playing all 30 clips of each Scenario.** Rejected: a few per Scenario show any move worth acting on, and 210 clips took far longer.
- **Deleting clips 11 to 30.** Rejected: they cost money to compose and hear, and may be played later.
- **The Tuning clip set and `scripts/bench tune`** (ADR 140). Removed: milestone 2's tuning, its one job, is done. Its folder is deleted from the owner's Mac by hand, never by the Bench.
- **Up to four GPUs per remake, the Day limit, the Rental limit and the Rental record** (ADR 132). Removed: one GPU per remake under the one-hour delete and the Price limit caps the spend more simply.
- **Clearing hearings after 30 days, and a hearing per kind of Card** (ADR 141). Removed: one Card's hearings are enough, and nothing needs clearing.
- **Playing four clips at once.** Rejected: on the 8 GB Mac it used about 5.6 GB and made the Mac unusable during a run.
- **Putting the owner's RunPod key on the GPU so it can surely delete itself.** Rejected: a key on a rented machine can be read by what runs there, and the GPU's own key is enough to delete itself.
- **The Mac watching the GPU for its hour** (spec #433): polling it, ending it from the Mac an hour after renting, a lock so one remake ran at a time, sweeping left-over GPUs, a deadline in the GPU's name, ending it on Ctrl-C, reading RunPod's log before ending it and reporting what it cost. Removed in spec #443: all of it existed only because the Mac, not the GPU, ended the GPU, and it tied the Mac up for up to an hour.
- **The GPU stopping itself instead of deleting itself.** Rejected: it never worked on the template's `runpodctl`, and a stopped GPU stays on the account.

## Consequences

- A translated run is never compared with one read as heard. Results files from before the Resting Scenarios still compare Scenario by Scenario for the four played; a full run's never compare with a Quick look's.
- Nothing is left on the RunPod account after a remake. If the GPU's delete ever failed, RunPod would keep billing it until deleted by hand; the check before any work exists so that a broken delete is found within seconds, not after an hour.
- A remake's progress is seen only on the Home shelf: its hearings as they are kept, and its GPU's log once it is done.
- Comparing two runs that scored different commits on the same clips is the agent's judgment; the Bench doesn't check that the "before" is the right one.
