# 28. Merging to main deploys the Front desk

**Status:** Today's approach, open to change by a new ADR (ADR 61).

Every merge to main puts the Front desk on its host again, from GitHub. The deploy waits for a moment when no session is live or starting, then goes, so no session ever runs across two versions of the code. A session's GPU gets its code from the Front desk, which serves the pack made while its own image was built (ADRs 26, 27), so the code on main reaches the next session without anyone remembering a step. The Front desk's settings live on its host beside its secrets, and the owner's Mac keeps both up to date. GitHub holds only a key that can deploy the Front desk. Nothing is built there for a GPU, since a GPU installs its software as it starts (ADR 35). We chose this because, in the earlier build, a change that made the GPU listener four times faster was merged and the next real session still ran the old listener. The Front desk had last been put on its host before the merge.

## Considered options

- **Each GPU pulls main itself.** Rejected: the repository is private, so every rented GPU would hold a GitHub credential, and a GPU running newer code than the Front desk could disagree with it about how a session starts and ends.
- **Keep deploying by hand from the Mac.** Rejected: it is the step that was forgotten.
- **Deploying at once, whatever is running.** Replaced. A reload during a meeting fetched a newer Phone page than the code on that meeting's GPU, and the Front desk asked a GPU running older code, so every change to a message or an ask needed code that reads both versions. A session still starting when the merge landed was cancelled.
- **A copy of the Front desk's settings in GitHub, or in the repository.** Rejected: a second copy drifts from the one the owner edits.

## Consequences

- A merge made during a meeting reaches the Front desk once that meeting has ended, not at once. That wait is the price of one version at a time: the Phone page a reload fetches, the Front desk asks and the code on the session's GPU always come from the same merge, so nothing in the app is written to read an older or newer version of a message (ADRs 40, 42).
- A deploy restarts the Front desk for about a minute, during which nobody can start or join a session.
- A Front desk that restarts for any other reason, such as its host moving it, finds every GPU it rented and carries on with that GPU's session the same way, whether it is running or still starting. A meeting already running carries on meanwhile, because audio never goes through the Front desk. A start that can't be carried on fails like any other failed start.
- A Front desk that won't come up fails the deploy on GitHub and leaves the Front desk down until a fix is merged; the old and new Front desks never run side by side, because both would manage the same GPUs.
- Each release on the host is labelled with the commit it came from.
- Changing the Front desk's settings or secrets is still done from the Mac.
- A merge that changes the software or the models a GPU runs reaches the next session like any other, since every GPU installs and downloads them as it starts (ADR 35).
