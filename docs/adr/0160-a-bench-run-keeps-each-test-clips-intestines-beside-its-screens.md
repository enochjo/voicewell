# 160. A Bench run keeps each Test clip's Intestines beside its screens

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Amends:** ADR 159's account of what a run keeps: its one Watching file holds each Test clip's screens and its Intestines.

Watching showed only the surface, the Phone page's screen beside the Answer key. The owner wants to see what happens inside the app in between, in slow motion: the Intestines.

**A session is handed one Recorder.** Each key moment is said, as it happens, by the module that decides it, to the one Recorder the session is handed, as it is handed its clock. A moment carries its time in seconds on the session's clock (as a Phone's Received times are), its lane (Hearing, Who said it, Lines, Cleanup or Translation), its Phone's name or none for the whole session, a short label and a plain explanation. The Recorder times each moment itself, so a module only says what happened. A Bench run's Recorder keeps them; a real session's startup hands in one that keeps nothing, so the product neither slows nor changes. There is no process-wide state. Sent to Phone is never said: Watching draws it from what each Phone received.

**A run keeps them beside its screens.** Every Bench run, `scripts/bench` and `scripts/bench --translate` alike, keeps each Test clip's Intestines in its Watching file, beside that clip's screens. The results file is unchanged, so comparing two runs' results files is as before. Keeping them changes no decision the app makes, so no score moves, and costs nothing but a larger Watching file.

The first moment kept is the Saved line: the Transcript says one each time it cuts a Live line, with why (a pause, a change of speaker, the longest line length, a late Phone's earlier word, Missing audio, voices joined, or the Recording's end). Later tickets add the rest of spec #625's moments the same way.

We chose this because the Bench has already played every clip, so it can keep what happened inside as cheaply as it keeps the screens.

**One Watching file, defined once** (spec #639). A run keeps one Watching file, `watching.json`. It names its own run (when it started, its branch, its language and its candidate build), so Watching finds the newest run of a language without the results file, and holds each Test clip's Phones, Answer key, Measures and Intestines. Its shape, Moment and Lane included, is defined once in Python, in the Report's `watching_file`, as the typed records the Bench writes and reads it through. Watching's TypeScript types are generated from that definition by `scripts/watching_file_types.py`, as the Phone link's browser half is (ADR 111), and `scripts/check` fails when they differ, so Python and Watching can't drift apart. A module says a moment by handing its Recorder one `Saying`, whose fields are defined once; the Recorder adds the time and keeps it as a Moment. Runs kept before the Watching file aren't read: run `scripts/bench` and `scripts/bench --translate` once to see them again.

**Every run keeps its Intestines** (spec #639). `--no-intestines` is gone, and with it the "This run didn't keep its Intestines" message and any run without Intestines: timed on a Quick look, keeping them added about 2.6% to a run (175.5 s on average over 3 runs kept, 171.0 s over 2 without; `docs/research/what-keeping-the-intestines-costs-a-bench-run.md`), too little to be worth an option. The played table always keeps them, timed from the one session start the Stand-in Phones time what each Phone received from, so the layers between starting a run and the played table carry no Intestines choice, and a played clip hands its Moments up inside its played table.

## Considered options

- **A process-wide log the modules write to.** Rejected: a real session would carry it too, and tests would share it.
- **Keeping the Intestines in the results file.** Rejected: agents compare results files, and the Intestines would make every comparison noisy.
- **Playing a clip on demand to see its Intestines.** Rejected, as ADR 159 rejected it for screens: minutes and money for what a run already played.
