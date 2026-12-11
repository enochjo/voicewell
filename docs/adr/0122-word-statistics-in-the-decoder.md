# 122. Word statistics in the decoder

**Status:** Today's approach, open to change by a new ADR (ADR 103). The dials were tuned on the Tuning clip set ([#428](https://github.com/enochjo/voicewell/issues/428)), which ADR 144 has since removed with `scripts/bench tune`.

How the speech model's guesses become words was ADR 121's "the likeliest guess written in an allowed script at each moment". That rule is replaced here; the rest of ADR 121 holds: the speech model, its top 16 guesses kept in Recorded hearings (of which word statistics reads 3, below), the Spoken languages, and every word taken from the Grid run that heard it mid-window.

## The decision

Each Grid run's words are decoded with **word statistics**: how often words follow one another in English, read from a word list. Among the speech model's guesses at each moment, a spelling that makes a likelier word can win over one the speech model was only a little surer of. A guess it was far surer of still wins. So "morming", which is no word, becomes "morning" when the speech model nearly guessed that too, while a word the model clearly heard stays as heard, even when the word list doesn't know it.

- **The decoder is pyctcdecode 0.5.0, with KenLM reading the word list,** run on the session's own CPU, in the Transcript. No extra GPU is needed: the throwaway test measured about 30 ms of one rented core per 4 s window, about 1.1 cores for 10 people at a 0.32 s beat, 1.7 in a noisy room, of the 3.5 or so a 5-core machine has free ([#97](https://github.com/enochjo/voicewell/issues/97)).
- **It works from the kept guesses only**: at each moment, the likeliest 3 of the speech model's guesses written in the Spoken languages' scripts. Holding transcription to the Spoken languages comes first, so word statistics never brings back a word in another script. A moment with no such guess is heard as nothing, as before. The guesses' scores are log scores, which pyctcdecode reads as they are ([#94](https://github.com/enochjo/voicewell/issues/94)).
- **Each Grid run's window is decoded alone**, with no sentence starting or ending at its edges, and each word is still taken from the run that heard it mid-window (ADR 121).
- **It sits after the models.** It reads only what a Recorded hearing already keeps, every Phone's guesses at every beat, so it replays on the Mac from Recorded hearings. Changing the word list or a dial doesn't make a Recorded hearing stale (ADR 141), and needs no rental.

## The word list, pinned

The word list is **LibriSpeech's 3-gram pruned at 1e-7** (`3-gram.pruned.1e-7.arpa.gz`, 34.1 MB, 200,000 words, about twice the word pairs and three times the word triples of the 3e-7 list it replaced), from [openslr.org/11](https://www.openslr.org/11/), pinned by its SHA-256 checksum in the code. Its licence is **public domain**, so paid use is allowed with no conditions ([#94](https://github.com/enochjo/voicewell/issues/94), `docs/research/word-statistics-decoder-facts.md`). It is all capitals and the speech model writes lowercase, so it is lowercased as it is kept. Changing the word list is a change to the code, not a setting, like a model's build.

It replaced the smaller `3-gram.pruned.3e-7.arpa.gz` (13.7 MB), the list the dials below were tuned with, after [#518](https://github.com/enochjo/voicewell/issues/518) measured it ([#542](https://github.com/enochjo/voicewell/issues/542)). With every dial unchanged, a Bench Quick look's words wrong went: Typical table 50.1 → 49.8%, Talking over each other 81.1 → 79.3%, Big table 61.5 → 60.4%, Short replies 55.8 → 52.3%, with Erasure still under ADR 100's limit (0.09 to 0.16). Each move is within a tie on 3 clips a Scenario (ADR 144), but all four went the same way, and it costs no rental: about 70 MB more memory, a second more to read, and a 34 MB fetch instead of 14 MB.

A program fetches the word list from its publisher the first time it needs it on a machine and keeps it in that machine's cache, so a GPU fetches it as it starts, beside the models (ADR 130), and the Mac once. Reading it takes a second or two.

The other licences: pyctcdecode is Apache 2.0, and KenLM is LGPL 2.1, which allows a paid product that calls it unchanged as a library.

## The dials

Each was tuned on the Bench for the headline, the right words from the right person (ADR 100), never on misheard words alone, which turned misheard words into missed ones (#97). They were tuned on the Tuning clip set alone, 6 clips of a typical table from AMI meetings kept apart from the Test clips (ADR 140), replayed on the Mac with `scripts/bench tune` from their Recorded hearings at today's grid setting (4 s heard twice), each value also held to ADR 100's Erasure limit. Each dial was tried a few values at a time from the starting values (weight 0.5, word bonus 1.5, 8 kept guesses, beam 50), the others held, and then in combinations around the best. Every value tried and its scores are on the pull request of [#428](https://github.com/enochjo/voicewell/issues/428). Together they took the Tuning clip set's headline from 75.0% to 72.9% of words wrong. The word list stays LibriSpeech's.

- **Weight 0.5**: how much the word list weighs against the speech model. The starting value, kept: it was best within the limits, alone and beside the other dials. 0.25 was 0.4 points better on the headline but broke the Erasure limit, at 0.21; 0.75 and up showed fewer words and missed more.
- **Word bonus 1.5**: what each word earns, so the decoder doesn't leave out words it is unsure of. The starting value, kept. Alone, 1 was a point better, but with fewer kept guesses 1.5 beat it again (72.9% against 74.0% with 3); 2 and up added extra words and gave more to the wrong person. Missed words hardly moved between 0.5 and 3.
- **3 kept guesses**: the speech model's likeliest 3 at each moment. Tuned from 8: 3 and 4 decoded best (72.9% and 73.2%), and 6 or more no better than 8, which decoded the same as 12 and 16. Fewer guesses also leave the search less to weigh.
- **Beam 50**: how many candidate texts the search keeps. The starting value, kept. Alone, it hardly moved the headline (74.6–75.3% from 10 to 100), but with 3 or 4 kept guesses, 25 was 2 to 4 points worse. Beam width, not kept guesses, sets the cost.

Six clips of one Scenario are few: neighbouring values moved the headline by up to 3 points, mostly in words credited to the wrong person, so differences under a point are not real, and a full Bench run against main is the check (ADR 142).

## Considered options

- **The likeliest allowed guess at each moment, with no word statistics.** Replaced. On today's Recorded hearings word statistics cut misheard words from 18.2 to 13.7 per 100 said in the Typical table, and brought Erasure on a simulated Live line from 0.17–0.21 to 0.12–0.16, under ADR 100's 0.2 limit (#97).
- **torchaudio's own decoder** (Flashlight's, in the pinned torchaudio). Not taken. It installs ready-built and is 2 to 4 times faster, but with word statistics it can only write words in its word list, so a name or any word the list lacks could never be shown.
- **A copy of pyctcdecode kept in the repository.** Not taken for now. It would drop the NumPy cap and take upstream's fixes, but the cap is lifted by one line in `pyproject.toml`, and the one fix that matters to our alphabet, a text ending on a word break scored as one more unknown word (upstream issue #120), is made where the decoder reads the word list.
- **Decoding on the GPU.** Rejected. The CPU has the cores free, and the GPU's time is what a session pays for.
- **A word list built from meeting-like talk (FineWeb).** Not yet. LibriSpeech's was enough to clear the throwaway test's bar, and the dials were tuned with it.

## Consequences

- KenLM ships only its source, so every install compiles it, about half a minute, with a C++ compiler: on the Mac once, and at every run of the Checks and of the Tests on GitHub and every start of a GPU, a Bench remake's included, as neither keeps what it installed. A kept ready-built copy would take that out of a session's start, if it matters once sessions run on GPUs.
- A program that runs sessions reads the word list as it loads, a second or two, and on a fresh machine fetches it first, so no session waits for it mid-way. The Bench's clip players are forked after, so they share the one copy rather than each reading it, which cost 1.5 s a clip player.
- Every machine that runs a session, a test or a replay needs openslr.org reachable the first time, as a GPU needs the models' publishers; the Tests on GitHub fetch it, 34.1 MB, at every run.
- Decoding runs on the session's event loop, a few tens of milliseconds per transcribed window.
- When word statistics is sure enough, a word the speech model was unsure of can be left out rather than misheard; the word bonus is the dial against it.
- The session tests decode with the real word list: the Listener's fake's speech model is as sure of its words as the real one, and a line it is scripted to be unsure of shows how word statistics chooses.
