---
name: verify-voicewell
description: Drive the real Voicewell Phone page as its Host and Guests would, against the Faked Voicewell, and keep evidence. Use to prove that a change to the Phone page, the Front desk or a session works, or to reproduce what someone saw.
---

`verify` serves a Faked Voicewell of its own and plays people on phones through the steps you give it. All outside Voicewell is faked, so it needs no key and costs nothing.

- **To see one Screen**, `scripts/picture "<moment>" --on chromium` is quicker. It alone checks that the page fills the screen, and it has what `verify` can't bring about: a refused mic, a lost connection, a blocked Google, no free GPU.
- **To prove a journey**, use `verify`, and read `features/README.md` first.

Run everything from the repository's root:

```bash
verify=.claude/skills/verify-voicewell/scripts/verify
```

## Launch

```bash
$verify up my-change
```

It installs what the lock files name, builds the Phone page and starts on a free port with an empty database: seconds, or a few minutes in a fresh checkout. It is ready once it says `Run my-change is worth driving, at http://localhost:<port>.`

**One run at a time in a checkout.** Each start builds `phone_page/dist` again, which a run already up is serving, so `up` refuses a second. `scripts/picture` and the Held phone's Tests build it too: take the run down before them. For two at once, use two worktrees.

## Doctor

```bash
$verify doctor my-change
```

It only reads. It says whether the run is up, serves its Phone page and has its database, and whether the code changed or the page was built again since it started. `drive` runs it first. After any change to the code, take the run down and up again.

## Drive

```bash
$verify drive my-change host-a-session < .claude/skills/verify-voicewell/features/host-a-session.steps
```

The second name is the evidence's folder. Steps come in on stdin, one to a line; a line that starts with `#` is skipped. The first step that can't be done stops the journey, with exit 1 and what the screen has.

| Step | What it does |
| --- | --- |
| `ann opens /` | Opens a page on Ann's phone. Each name is a phone and a person of its own. |
| `ben follows ann` | Opens the Invite link that Ann last copied, on Ben's phone. |
| `ann taps Start session` | Taps the first button, link, field or switch with exactly this name. |
| `ann confirms Become a Member` | Taps the second button with this name, once there is one: a row and the button it opens often share it. |
| `ann types Book club` | Types into the field that has the focus. |
| `ann sees 2 here` | Waits up to 20 seconds for these words, or a label with them. What is folded away, or behind an open card, doesn't count. |
| `ann loses Who is this?` | Waits up to 20 seconds until they are gone. |
| `ann reloads` | Loads the page again. |
| `owner turns to the new tab` | Waits for the tab that a tap opened, as buying Credits does. The steps after it are done there. |
| `owner closes the tab` | Closes it, and comes back to the page it was opened from. |
| `ann pictures 1-start` | Keeps the screen as a picture and as its accessible names. |
| `owner runs accounts` | Runs one of `scripts/desk`'s commands on this run's own database, never the real one. |

- **Signing in** is `ann taps Continue with a fake Google`. It makes the Account `ann@voicewell.test`, with $5.00 of Credits.
- **`owner` is also a person**, the only one whose Account may buy Credits.
- **`--on webkit`**, after the journey's name, uses Safari's browser engine, not the default `chromium`. Not every cloud session has it: try it, and say so if it's missing.
- **People last as long as the run**, but their phones only as long as the journey. Give each new journey new names, or sign in again and expect their Groups to be there.
- **People talk by themselves.** From a session's start, Ann and Bob say the same four lines, over and over. A Caption in another Target language is the words in capitals after its code: `[kor_Hang] YES, I THINK WE ARE ALL NEAR.`

## Evidence

It is kept in `phone_page/pictures/verify/<run>/<journey>/`, which Git ignores:

- `steps.txt`: each step, when it was done, and what the owner's commands answered.
- `<name>.png` and `<name>.aria.txt` for each `pictures`. The second also lists what is folded away, so only the first shows what is open.
- `stuck-<person>.png` for every phone, if a step failed.

`<run>/voicewell.log` holds what the Faked Voicewell itself said. A proof must:

- **Take the path a person takes.** Set nothing up through the database. `owner runs` is the owner's real way in, for what only the owner does.
- **Show the action and what came of it**: a picture before and after, not the last screen alone.
- **Show what was kept too.** Follow a change with `owner runs accounts`, `receipts <email>`, `sessions` or `voices`, or `reloads`.
- **Show both sides** when one person's tap changes another's phone.
- **Be looked at.** Open the pictures. A step that passed says only that the words were there.

The fakes stand in for Google, Stripe, RunPod, Cloudflare, the speech models and Haiku. So this proves nothing of how well speech is heard or translated, which `scripts/bench` measures, nor that a real GPU starts.

## Cleanup

```bash
$verify down my-change
```

It stops only what `up` started, by its process group, and deletes that run's database. The evidence and the log stay. Run it after a failure too.

A journey that fails partway leaves its session live, and there may be only one: the next Start session with another Group finds every room busy. Take the run down and up again, or `owner runs sessions`, then `owner runs end <number>`.
