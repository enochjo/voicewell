# Shared trips: do they change the words, and do they save the GPU time?

**Conclusion: hearing ten Phones in one Shared trip changes about 0.2% of the words, ten times less than half precision does, but on an RTX 3090 at full precision it saves no GPU time: ten Phones' windows at a beat take about 2.1 s one trip each and 2.2 s in one trip.**

## How it was measured, 2026-11-21

One rental of an **RTX 3090, 24 GB, secure, $0.50/h**, for 40.3 minutes, about **$0.34**, the GPU ended and confirmed gone. Today's listener: the CTC 1B v2 speech model at full precision with the Diarizer.

Ten stretches of the Test clip set's audio, 35 s apart, each heard at 40 beats 0.5 s apart, the first three windows shorter than 10 s as at a Phone's start. The same windows and the same Diarizer audio were heard twice: once one Phone per trip, ten trips a beat, and once all ten Phones in one Shared trip a beat. The GPU was waited on before and after each, so the times are the whole trip, preparing the audio and reading out the words included.

| | One Phone per trip | Ten Phones per Shared trip |
|---|---|---|
| Words heard | 6,956 | 13 word edits (**0.19%**), in 11 of 400 Grid runs |
| Diarizer's chances | | identical |
| Ten Phones at one beat, median | **2,069 ms** | **2,217 ms** |

The largest change in one frame's top score was 2.96, where a word changed. Half precision changed **1.96%** of the words on the same model (`larger-speech-models-on-one-gpu.md`, section 8), so a Shared trip's change is well within half-precision noise.

## What the timing says

The overnight measurements guessed that the cost of each trip, not the work, held the GPU back (`larger-speech-models-on-one-gpu.md`, section 6). On this Card at full precision it doesn't: one 10 s window costs about 0.2 s of GPU work, so ten Phones need about 2 s for every 0.5 s beat, whether they travel together or not. At 20 Times heard, the window and Times heard, the precision and the Card set how many Phones keep up; Shared trips alone don't. **[inferred]** A faster Card or half precision, where each window's work is smaller, may leave more of each trip as overhead for sharing to save; that was not measured.

## The Phone ladder on the same rental is not a measurement of Shared trips

The same rental climbed the Phone ladder, 2 minutes a count, and reached 6 Phones with no Phone behind 1 Phone's median, then 7 fell 96 s behind. **This doesn't measure what it appears to.** The ladder plays every Phone a different stretch of audio, so the Clock match has no shared sound to place the second Phone and the rest by, and since a Phone isn't heard until it is placed, only the first Phone was heard live: the others' audio was kept and heard after the session ended. The 96 s at 7 Phones is that catching up. The ladder needs Phones that share sound before its counts mean anything again.
