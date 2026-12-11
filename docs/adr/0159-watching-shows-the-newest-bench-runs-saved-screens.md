# 159. Watching shows the newest Bench run's saved screens

**Status:** Fixed by the owner.

Every Bench run, translated or not, keeps its screens in its Watching file (ADR 160): for each Test clip, each Phone's Recording and every message it received with when, the Answer key and its Measures. `scripts/bench watch` lists the clips of the newest English run and the newest Korean run of today's build (skipping candidate runs), names each run by its start and branch, and shows a picked clip at once; it plays nothing, offers no older runs and doesn't warn if the code has changed since (run the Bench to watch new code). A Phone shows its Bubbles alone, with grey untranslated words and the words as heard beneath (ADR 165), and a Bubble a correction changes is tinted for about 2 seconds. We chose this because playing a Korean clip on demand took about 4 minutes for screens a Bench run had already made.
