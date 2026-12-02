# 121. The models, and how what they heard becomes the Transcript

**Status:** Fixed by the owner: the Spoken languages limit what is transcribed; the speech model is from Meta's Omnilingual CTC family; the Diarizer is NVIDIA's Nemotron; and how Bubbles are made, as written below. The rest is today's approach, open to change by a new ADR (ADR 101).

**Absorbs:** ADRs 12, 13, 14, 18, 37, 77 and 84. ADR 18 is absorbed only in what ADR 77 left in force: the choice of Nemotron as the Diarizer, its pin and how it runs, with the reason speaker changes come from a Diarizer at all and what a Diarizer can't do. Where these ADRs disagree, the later one is kept, as noted below.

How audio reaches the models, on the Hearing grid in Shared trips, is ADR 120.

## The three models, pinned

The GPU listener has three models, each a pinned build and no other. Changing a build's revision, repository, size or precision is a change to the code, not a setting, and it remakes the Bench's Recorded hearings like any other build change. Settings are what tuning changes and what a session runs with, so a model setting would let a session hear with models the app isn't tuned for, and make the memory the Card picker asks for depend on a setting (ADR 130).

- **The speech model is Meta's Omnilingual CTC** (the family fixed by the owner), today the 3B, pinned to Hugging Face's `hf-audio/omniasr-ctc-3b-v2` at revision `e7483763385b84177e31d6c211ba6e95b3be1688`, loaded at half precision (float16). Omnilingual is the only family that covers every language the Groups speak, rare ones included. As a CTC model it gives word timings and, at each moment, its top 16 guesses, which holding transcription to the Spoken languages relies on. The 3B is published at full precision and halved as it loads, so a GPU downloads it whole. The owner chose the 3B for better words, at half precision so it runs on the cheap Cards the 1B ran on: about half the memory and twice the speed of full precision, and a 16 GB Card holds it with room for a Shared trip carrying the most Phone beats a trip may, at the longest window the Bench tries. On the 1B, half precision changed the words at a handful of spots in a long passage (`docs/research/larger-speech-models-on-one-gpu.md`). The build is today's choice; a pull request may change it with the Bench results behind it. Recording another build returns as a choice on the Bench when a question needs it.
- **The Diarizer is NVIDIA's Nemotron 3 Diarization** (fixed by the owner), with no other model to fall back on, pinned to Hugging Face's `nvidia/Nemotron-3-Diarization` at revision `52a432672732425e4c19765b9fec9b5810e6f4ba`, run at full precision (float32) in its `low_latency` streaming mode. It follows every Phone continuously, one stream per Recording, on the Recording's own clock, so who talks when never depends on a decision made after it (ADR 120).
- **The voiceprint model is WeSpeaker ResNet34-LM** (`docs/research/voiceprint-models-on-test-clips.md`), at full precision. Unlike the Diarizer's speakers, its voiceprints compare across Phones.

## Who said it: turns credited by voiceprint

The Diarizer only finds **turns**: where one speaker starts talking on a Phone and stops. Its speakers belong to one Phone's audio, so they tell the Transcript only where one turn ends and the next begins, never who is talking. (This replaces old ADR 18's linking of each Phone's Diarizer speakers into Temporary voices by when they talk, and its rule that two speakers at once on one Phone are always different voices.)

Who is talking comes from the voice. Every turn carries a voiceprint. When a word is first heard in a turn, the turn is credited to the Temporary voice whose voiceprint is likeliest its own, if they are at least 0.38 alike (the Same-voice line: the likeness at which 1 in 500 comparisons with someone else passes, measured in that note). Otherwise the turn starts a voice of its own. A voice's voiceprint is all its credited turns' voiceprints pooled, so it grows steadier the more the person talks. So one person heard by several Phones, at once or one after another, is one Temporary voice, and two people on one Phone are two. A Saved line is cut where its voice changes, so a short reply gets a Saved line of its own, and a Saved line is one Temporary voice's words. (Old ADR 18's "a Saved line's speaker is whoever spoke most of it" no longer holds: under ADR 120 lines are cut per voice.)

## Every word from the Grid run that heard it mid-window

Nothing decides in advance whether a Phone's audio holds speech worth transcribing. The speech model hears its Grid runs, silence included, and its own empty output marks silence, so a faint, far voice isn't lost to a loudness threshold. (Which Phones it transcribes at each beat is chosen as ADR 120 says.)

Each word is taken from the one Grid run that heard it in the middle of its window, never from a run that heard it near an edge. Each run owns the middle stretch of its window, one grid spacing long, so the runs' stretches follow on without gaps or overlaps. On the Live line a word becomes final once the run that owns it has heard it; words a run heard past its own stretch show as they are until a later run reaches them. A Saved line gets its words once all of them are final, and they are the same words its Live line showed as final, so text doesn't change after someone has read it. A Saved line can be any length, since nothing asks one run to hear all of it, and it is never transcribed a second time from its own audio, so cutting a line never changes what the model hears.

A word near a window's edge is heard worst: it may be cut off, or have little sound on one side. In the middle it has sound on both sides. The rule doesn't need many runs to hear each word, so it holds at two Times heard, and it is worked out after the models from what the Grid runs heard, so the Bench replays it from Recorded hearings.

The window and Times heard are settings. Together they trade how much the GPU does against how soon words show, and the Bench chooses them from Recorded hearings. Hearing each moment fewer times in shorter windows cuts the GPU's work, and taking each word from the middle of a window keeps that saving from costing words. From one rental's Recorded hearings, the Bench chose the shortest window tried, 4 s heard twice (`docs/research/windows-and-speech-models.md`).

## The Spoken languages

The speech model takes no language and picks from one vocabulary shared by about 1,600 languages, so it writes scripts nobody in the room speaks. The Host's Phone chooses one to three Spoken languages when it starts a session, pre-filled from the Group, and may change them during the session, each change applying from then on. Transcription is held to the scripts the Spoken languages use (fixed by the owner): at each moment it picks the likeliest of the speech model's top 16 guesses written in an allowed script, so the Bench keeps those guesses and applies the Spoken languages on replay. Cleanup is told the Spoken languages, and readers read and translate only into them.

## Bubbles

Fixed by the owner. A Bubble is one Temporary voice's Saved lines in a row, cleaned and translated as one piece. Translation starts when a Saved line is saved; a Live line is not cleaned or translated. The translator says where a Bubble may end in the calls it already makes, and is told who spoke by code rather than by name. Saved lines are not re-cut to fit a Bubble, since Temporary voices learn from them as cut. Someone's short words while another person talks are a Bubble of their own and don't end the other person's. Once shown, a Bubble's text is only added to, apart from the punctuation where two Saved lines meet. Cleanup and translation are slow outside work and never hold up the live session. A call that runs long times out and the session moves on without it: its Saved lines stay shown as heard, and they go with that Bubble's next call if it has one. Nothing is tried again on its own.

Someone talking without a pause still has their speech cut into Saved lines at a longest line length, because a Live line is shown without a name and isn't translated: readers wait for the Saved line to see who is talking and read it in their own language, and the longest line length bounds that wait. It is a setting, tuned for readers on the Bench, independent of the speech model's window, since a Saved line's words are stitched from many Grid runs.

## Listening: the Listener's own rules, over a Models' seam

The rules that turn what the three models put out into what the Listener answers live in one pure module, **Listening**, owned by the Listener. They are: cutting each Phone's audio into the Diarizer's streaming steps; placing each frame on the session's clock; finding where a turn starts and ends, and carrying a speaker's talking on from one step to the next; choosing the stretch of audio a turn's voiceprint is taken from; and turning the speech model's ranked tokens into Guesses. They used to live inside the GPU listener, which won't start without a GPU, so no test ran them, and the Listener's fake had a simpler copy of its own (#343).

Listening reaches the models through the **Models' seam**, a port whose answers are the models' raw outputs: each Diarizer frame's chance of each speaker talking, the speech model's ranked tokens at each moment, and a voiceprint for a stretch of audio. The Models' seam also says how the Diarizer steps through a Phone's audio, and how a Shared trip is timed.

- **The GPU listener is Listening over the real models.** The models are loaded once per machine, which also counts the CPU cores it offers. The Models' seam's adapter only calls them for one session, keeping that session's Diarizer memory of each Phone's speakers and the timing of its trips.
- **The Listener's fake is Listening over scripted models**, which read the fake's script. It also offers the sound of that script at each Phone, so one script drives both what the Phones hear and what the models say, and no test builds audio by hand.
- The Models' seam has one adapter and one fake. No test enters there: the session tests reach Listening through the session's seam. The Listener port and its Replay stay as the seams around it.
- The scripted Diarizer lags as the real one does, by a setting whose default is the real lag (#354): it steps through each Phone's audio as the real low-latency mode does, saying who talked in 10 ms frames, 0.72 s of them a step, each step heard only once a third of a second past its last frame has arrived. So it says who talks about a second behind the sound, and never in a Phone's last second, and every session test runs with the gap ADR 120's Phone for anyone starting to talk exists for.

## Considered options

- **Whisper.** Rejected. It fails on some of the Groups' languages.
- **Omnilingual's chat-style LLM variants.** Rejected. About 90 times slower, with no word timings, one language per clip and no streaming.
- **Omnilingual CTC 7B.** Rejected. Even at half precision it needs a 24 GB Card, loads slowly on some Cards, heard fewer Phones on the Card the 3B ran on, and would more than double every start's download (`docs/research/larger-speech-models-on-one-gpu.md`).
- **The 3B at full precision.** Rejected. Twice the memory and half the speed, for words half precision changes only at a few spots; the Bench recorded both once and half precision cost no words.
- **Omnilingual CTC 1B.** Replaced. The owner chose the bigger model for its words. The 300M before it was chosen only to fit the Mac, which no longer shapes the app (ADR 130).
- **A setting that chooses the speech model.** Rejected. A session could then hear with models the app isn't tuned for.
- **The 3B downloaded from a copy on Tigris, or saved at half precision to download less.** Rejected for now. Either is a packaging step of our own at every model change; reconsidered only if starts become too slow.
- **Telling speaker changes from the voiceprint model, with more small rules.** Rejected. It needs about 1.5 s of speech to be trustworthy, so a 1 to 2 s reply was never cut out, and it costs too much to run continuously.
- **Linking each Phone's Diarizer speakers into voices by timing** (old ADR 18). Replaced. It could only join a person heard by two Phones at once, so a person heard by one Phone at a time split into several voices: on the Test clips a table of 6 to 8 people became 12 to 19 voices (#107).
- **Keeping each Phone's Diarizer speaker as one voice for the session, matched across Phones by voice.** Not taken. It trusts the Diarizer's memory of who is who, which is that Phone's alone and splits or swaps speakers over a long session, and it is the job the voiceprint now does across Phones.
- **Detecting the languages from the audio.** Rejected. It needs speech before it can decide, and the person starting the session already knows.
- **The first Grid run past a Saved line's cut hearing the whole line.** Replaced. No Saved line could be longer than the window, which kept windows long and heard many times, and a line's first words, heard far from that run's middle, could differ from what the Live line had shown as final.
- **A word becoming final once enough Grid runs in a row agree on it.** Replaced. It needs each moment heard many times, agreeing runs say nothing about which run heard a word best, and their words could differ from the Saved line's.
- **A vote across every Grid run that heard a word.** Not tried. At two Times heard there is little to vote on. It could be tried as a replayable setting.
- **Transcribing each Saved line again from its own audio.** Removed. The line's edges then decided what the model heard, so cutting settings couldn't be replayed.
- **Separating overlapping voices before transcription.** Tried and removed. TIGER-speech-tiny lost more on one person talking than it gained on overlaps, and MossFormer2 was too slow live.
- **Translating each Saved line alone, with more context.** Rejected. The first half of a sentence is translated before the rest is heard.
- **The translator re-cutting Saved lines where speech naturally ends.** Rejected. Temporary voices learn from Saved lines as cut, so moving their edges changes them.
- **Translating a Live line while it is spoken.** Tried and removed. A sentence's full translation arrives at about the same time either way, in a verb-final language such as Korean the early part often lacks the point, and a Live line's speaker is an early guess, so translated text sometimes jumped between Bubbles when it was saved.
- **Keeping the Listener's rules in the GPU listener and making the fake's copy match more closely.** Rejected. Two copies of one rule drift, and the copy the tests run would still not be the one the product runs.
- **The seam at the Listener port, with scripted models answering whole turns.** Rejected. Turn edges and the voiceprint's stretch would still be decided by the fake.
- **Passing the scripted voiceprint model only the stretch's audio, so it tells voices apart by sound.** Not taken yet. A stretch carries the Diarizer speaker it is of, which the real model ignores and the scripted one reads, so each turn's voiceprint is its speaker's; realistic voiceprints come with #345.

## Consequences

- Every start downloads the 3B whole, several times the 1B's download, and the Startup steps show it; on the first start measured it added no time to downloading the models (`docs/research/gpu-start-times.md`). The Card picker asks for a 16 GB Card and offers only Cards the template's library runs on.
- On the Bench, half precision cost the 3B no words against full precision. On the English Test clips the 3B scored about the same as the 1B, so what it gains on the Groups' other languages is still to show (`docs/research/windows-and-speech-models.md`).
- The Diarizer says where the speaker changes but doesn't separate voices. Near one Phone, a short reply's Saved line holds whatever the speech model hears of both voices.
- A Live line shows no name, so a name is never shown and then taken back.
- A turn the voiceprint is unsure of starts a voice of its own, so short turns and noisy rooms can still split a person. Saying "someone near Ana" instead, and joining unnamed voices once their pooled speech clearly sounds alike, come with later tickets of spec #240. Two turns that sound alike are one voice, even when they are two speakers talking at once on one Phone.
- The 0.38 line is a measured starting value for a stretch compared with a 5 s voice sample; here a turn is compared with a voice's pooled turns. It is tuned on the Bench.
- A turn is credited, and pooled into a voice's voiceprint, only once a word is heard in it. A Phone not transcribed has no words, so its turns are only compared with the voices when choosing Phones, never pooled into them. Pooling every turn as it was heard was tried and lost badly: the turns without words, often short or faint, blurred the voices.
- A forgotten Spoken language is lost, not misspelt: its speech comes out as almost nothing. A session can't start without Spoken languages. A moment whose 16 likeliest guesses are all in other scripts is heard as silence; on the Bench's audio this never changed a word.
- A word becomes final about half a window after it is said, give or take half a grid spacing; until then it shows on the Live line as heard so far. A word the owning run missed isn't taken from a neighbouring run, so each word has exactly one source.
- Changing the window or Times heard changes what the models hear, so it means remaking the Recorded hearings. Longer windows barely lowered the word errors, and cost the GPU more and showed words later.
- A long unbroken stretch of speech reaches readers as several Saved lines in one Bubble, so its translation starts before the speaker pauses. Bubbles aren't always in spoken order on screen: an open Bubble keeps growing above someone else's short words said after it began.
- A fix to how turns are found, placed or voiceprinted reaches the product and every session test at once. Session tests run the step-by-step turns the real Diarizer gives: a speaker who talks on gives one turn per step, each with a voiceprint.
- The Listener's own rules count only in a trip's whole time and the CPU's busy share, not in the adapter's split into preparing and reading out.
