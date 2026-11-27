# 13. Every Phone is transcribed continuously, and each word comes from the Grid run that heard it in the middle of its window

**Status:** Today's approach, open to change by a new ADR (ADR 61).

Nothing decides in advance whether a Phone's audio holds speech worth transcribing. The speech model hears all of it in Grid runs on the Hearing grid (ADR 23), silence included. Its own empty output marks silence, so a faint, far voice isn't lost to a loudness threshold.

Each word is taken from the one Grid run that heard it in the middle of its window, never from a run that heard it near an edge. Each run owns the middle stretch of its window, one grid spacing long, so the runs' stretches follow on without gaps or overlaps. On the Live line a word becomes final once the run that owns it has heard it. The words a run heard past its own stretch show as they are until a later run reaches them. A Saved line gets its words once all of them are final, and they are the same words its Live line showed as final, so text doesn't change after someone has read it. A Saved line can be any length, since nothing asks one run to hear all of it. A Saved line is not transcribed a second time from its own audio, so cutting a line never changes what the model hears.

The window and Times heard are settings. Together they trade how much the GPU does against how soon words show, and the Bench chooses them from Recorded hearings. Where a Shared trip's time goes isn't yet known (ADR 36). Hearing each moment fewer times in shorter windows cuts the GPU's work whatever else costs. Taking each word from the middle of a window keeps that saving from costing words.

We chose this because a word near a window's edge is heard worst. It may be cut off, or have little sound on one side of it. In the middle of a window it has sound on both sides. The rule doesn't need many runs to hear each word, so it holds at two Times heard. It is worked out after the models, from what the Grid runs heard, so the Bench replays it from Recorded hearings.

## Considered options

- **The first Grid run past a Saved line's cut hearing the whole line.** Replaced: no Saved line could be longer than the window, which kept windows long and heard many times. A line's first words were also heard far from the middle of that run's window. They could differ from the words the Live line had shown as final, so text changed after it was read.
- **A word becoming final once enough Grid runs in a row agree on it.** Replaced: it needs each moment heard many times, which costs GPU work. Agreeing runs say nothing about which run heard a word best, and their words could differ from the Saved line's.
- **A vote across every Grid run that heard a word.** Not tried: at two Times heard there is little to vote on. It could be tried as a replayable setting.
- **Transcribing each Saved line again from its own audio.** Done until the Hearing grid, and removed: the line's edges then decided what the model heard, so cutting settings couldn't be replayed.
- **Separating overlapping voices before transcription.** Tried and removed: TIGER-speech-tiny lost more on one person talking than it gained on overlaps, and MossFormer2 was too slow live.

## Consequences

- A word becomes final about half a window after it is said, give or take half a grid spacing. Until then it shows on the Live line as heard so far.
- A word the owning run missed isn't taken from a neighbouring run that heard it near its edge, so each word has exactly one source.
- Changing the window or Times heard changes what the models hear, so it means remaking the Recorded hearings.
- From one rental's Recorded hearings, the Bench chose the shortest window tried, 4 s heard twice (measured). Longer windows barely lowered the word errors, and they cost the GPU more and showed words later (`docs/research/windows-and-speech-models.md`).
