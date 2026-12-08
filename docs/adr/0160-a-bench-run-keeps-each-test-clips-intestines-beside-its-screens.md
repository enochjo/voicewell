# 160. A Bench run keeps each Test clip's Intestines beside its screens

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Amends:** ADR 159's account of what a run keeps: its screens file now also holds each Test clip's Intestines.

Watching showed only the surface, the Phone page's screen beside the Answer key. The owner wants to see what happens inside the app in between, in slow motion: the Intestines.

**A session is handed one Recorder.** Each key moment is said, as it happens, by the module that decides it, to the one Recorder the session is handed, as it is handed its clock. A moment carries its time in seconds on the session's clock (as a Phone's Received times are), its lane (Hearing, Who said it, Lines, Cleanup or Translation), its Phone's name or none for the whole session, a short label and a plain explanation. The Recorder times each moment itself, so a module only says what happened. A Bench run's Recorder keeps them; a real session's startup hands in one that keeps nothing, so the product neither slows nor changes. There is no process-wide state. Sent to Phone is never said: Watching draws it from what each Phone received.

**A run keeps them beside its screens.** Every Bench run, `scripts/bench` and `scripts/bench --translate` alike, keeps each Test clip's Intestines in its screens file, beside that clip's screens, unless run with `--no-intestines`, when it keeps none and Watching says "This run didn't keep its Intestines". The results file is unchanged, so comparing two runs' results files is as before. Keeping them changes no decision the app makes, so no score moves, and costs nothing but a larger screens file.

The first moment kept is the Saved line: the Transcript says one each time it cuts a Live line, with why (a pause, a change of speaker, the longest line length, a late Phone's earlier word, Missing audio, voices joined, or the Recording's end). Later tickets add the rest of spec #625's moments the same way.

We chose this because the Bench has already played every clip, so it can keep what happened inside as cheaply as it keeps the screens.

## Considered options

- **A process-wide log the modules write to.** Rejected: a real session would carry it too, and tests would share it.
- **Keeping the Intestines in the results file.** Rejected: agents compare results files, and the Intestines would make every comparison noisy.
- **Playing a clip on demand to see its Intestines.** Rejected, as ADR 159 rejected it for screens: minutes and money for what a run already played.
