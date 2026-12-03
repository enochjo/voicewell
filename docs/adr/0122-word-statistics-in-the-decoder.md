# 122. Word statistics in the decoder

**Status:** Today's approach, open to change by a new ADR (ADR 101). The dials are unmeasured starting values, tuned on the Bench by a later ticket of spec #400.

How the speech model's guesses become words was ADR 121's "the likeliest guess written in an allowed script at each moment". That rule is replaced here; the rest of ADR 121 holds: the speech model, its top 16 guesses kept in Recorded hearings (of which word statistics reads 8, below), the Spoken languages, and every word taken from the Grid run that heard it mid-window.

## The decision

Each Grid run's words are decoded with **word statistics**: how often words follow one another in English, read from a word list. Among the speech model's guesses at each moment, a spelling that makes a likelier word can win over one the speech model was only a little surer of. A guess it was far surer of still wins. So "morming", which is no word, becomes "morning" when the speech model nearly guessed that too, while a word the model clearly heard stays as heard, even when the word list doesn't know it.

- **The decoder is pyctcdecode 0.5.0, with KenLM reading the word list,** run on the session's own CPU, in the Transcript. No extra GPU is needed: the throwaway test measured about 30 ms of one rented core per 4 s window, about 1.1 cores for 10 people at a 0.32 s beat, 1.7 in a noisy room, of the 3.5 or so a 5-core machine has free ([#97](https://github.com/enochjo/voicewell/issues/97)).
- **It works from the kept guesses only**: at each moment, the likeliest 8 of the speech model's guesses written in the Spoken languages' scripts. Holding transcription to the Spoken languages comes first, so word statistics never brings back a word in another script. A moment with no such guess is heard as nothing, as before. The guesses' scores are log scores, which pyctcdecode reads as they are ([#94](https://github.com/enochjo/voicewell/issues/94)).
- **Each Grid run's window is decoded alone**, with no sentence starting or ending at its edges, and each word is still taken from the run that heard it mid-window (ADR 121).
- **It sits after the models.** It reads only what a Recorded hearing already keeps, every Phone's guesses at every beat, so it replays on the Mac from Recorded hearings. Changing the word list or a dial doesn't make a Recorded hearing stale (ADR 141), and costs no rental.

## The word list, pinned

The word list is **LibriSpeech's pruned 3-gram** (`3-gram.pruned.3e-7.arpa.gz`, 13.7 MB, 200,000 words), from [openslr.org/11](https://www.openslr.org/11/), pinned by its SHA-256 checksum in the code. Its licence is **public domain**, so paid use is allowed with no conditions ([#94](https://github.com/enochjo/voicewell/issues/94), `docs/research/word-statistics-decoder-facts.md`). It is all capitals and the speech model writes lowercase, so it is lowercased as it is kept. Changing the word list is a change to the code, not a setting, like a model's build.

A program fetches the word list from its publisher the first time it needs it on a machine and keeps it in that machine's cache, so a GPU fetches it as it starts, beside the models (ADR 130), and the Mac once. Reading it takes a second or two.

The other licences: pyctcdecode is Apache 2.0, and KenLM is LGPL 2.1, which allows a paid product that calls it unchanged as a library.

## The dials

Each is an unmeasured starting value, tuned on the Bench for the headline, the right words from the right person (ADR 100), on AMI meetings kept apart from the Test clips, in a later ticket of spec #400. The tuning also decides between LibriSpeech's word list and one built from meeting-like talk (FineWeb).

- **Weight 0.5**: how much the word list weighs against the speech model. The throwaway test's (#97).
- **Word bonus 1.5**: what each word earns, so the decoder doesn't leave out words it is unsure of. The throwaway test chose 0, tuning for fewest misheard words, and that turned misheard words into missed ones: misheard fell 4.4 per 100 words said and missed rose 4.6. So it starts above 0, at the next value the test tried.
- **8 kept guesses**: the throwaway test's; 8 decoded the same as 16.
- **Beam 50**: how many candidate texts the search keeps; the throwaway test's. Beam width, not kept guesses, sets the cost.

## Considered options

- **The likeliest allowed guess at each moment, with no word statistics.** Replaced. On today's Recorded hearings word statistics cut misheard words from 18.2 to 13.7 per 100 said in the Typical table, and brought Erasure on a simulated Live line from 0.17–0.21 to 0.12–0.16, under ADR 100's 0.2 limit (#97).
- **torchaudio's own decoder** (Flashlight's, in the pinned torchaudio). Not taken. It installs ready-built and is 2 to 4 times faster, but with word statistics it can only write words in its word list, so a name or any word the list lacks could never be shown.
- **A copy of pyctcdecode kept in the repository.** Not taken for now. It would drop the NumPy cap and take upstream's fixes, but the cap is lifted by one line in `pyproject.toml`, and the one fix that matters to our alphabet, a text ending on a word break scored as one more unknown word (upstream issue #120), is made where the decoder reads the word list.
- **Decoding on the GPU.** Rejected. The CPU has the cores free, and the GPU's time is what a session pays for.
- **A word list built from meeting-like talk (FineWeb).** Not yet. LibriSpeech's was enough to clear the throwaway test's bar; the tuning decides.

## Consequences

- KenLM ships only its source, so every install compiles it, about half a minute, with a C++ compiler: on the Mac once, and at every run of the Full checks on GitHub and every start of a GPU, a Bench rental's included, as neither keeps what it installed. A kept ready-built copy would take that out of a session's start, if it matters once sessions run on GPUs.
- A program that runs sessions reads the word list as it loads, a second or two, and on a fresh machine fetches it first, so no session waits for it mid-way. The Bench's clip players are forked after, so they share the one copy rather than each reading it, which cost 1.5 s a clip player.
- Every machine that runs a session, a test or a replay needs openslr.org reachable the first time, as a GPU needs the models' publishers; the Full checks on GitHub fetch it, 13.7 MB, at every run.
- Decoding runs on the session's event loop, a few tens of milliseconds per transcribed window.
- When word statistics is sure enough, a word the speech model was unsure of can be left out rather than misheard; the word bonus is the dial against it.
- The session tests decode with the real word list: the Listener's fake's speech model is as sure of its words as the real one, and a line it is scripted to be unsure of shows how word statistics chooses.
