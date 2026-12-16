# 163. Every Phone is heard, on one fixed grid

Each Phone sends raw audio, which the GPU converts to 16 kHz with one pinned converter. The Clock match places each Phone on the session's clock, and the models hear every placed Phone on a fixed Hearing grid: a 4 s window heard twice, a beat every 2 s, each beat on an exact sample of each Phone. At each beat every Phone is diarized and transcribed, and the word scorer combines every Phone's words, so a word one Phone mishears can come from another that heard it. A beat's Phones go to the models together in one Shared trip, built so the words come out the same whichever trip carried a window.

We chose this so the Benchmark can replay any setting from Stored model outputs, and the live app hears as the Benchmark does. Hearing 8 Phones together costs about the same as hearing 3.
