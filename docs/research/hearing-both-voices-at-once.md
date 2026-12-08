# Hearing both voices when two people talk at once, with Omnilingual CTC

**Conclusion: the second voice isn't on another Phone; it has to be pulled out of the sound or the speech model taught to follow one person. Our Recorded hearings show that of words said while someone else talks, only 2 to 3 in 100 are heard right on a Phone the app didn't transcribe, so choosing Phones differently can't help; half or more are heard right on no Phone at all. Combining Phones' sound (delay-and-sum, beamforming) works well in published systems, but only offline, on devices lined up to the sample and with a real microphone array, none of which Voicewell has. Two methods fit. First, separating voices only where the Diarizer hears two people, passing one-person speech through untouched and mixing a little of the original back in: the two fixes that published work shows stop separation from hurting single-talker speech, which is how TIGER-speech-tiny failed (ADR 121). Second, a fine-tuned Omnilingual told which voice to write, which roughly halved errors on overlapped speech in a streaming wav2vec 2.0 CTC system at about 1.3–1.4 times the compute, but needs training our own model and the owner's leave. Both fit ADR 100's $1 an hour; neither can be scored from today's Recorded hearings without a GPU remake, but whether the Diarizer sees the overlaps can be measured on the Mac now. The prize: about 12 right words in 100 in the Typical table, if overlapped words came out as well as words said alone.**

Research for issue [#520](https://github.com/enochjo/voicewell/issues/520), for the map [#514](https://github.com/enochjo/voicewell/issues/514), 5 December 2026. Primary sources only: the papers' own tables, the model card, and this repo's ADRs, notes and Recorded hearings. It builds on `best-systems-for-many-microphones.md` (which systems lead, VibeVoice, Nemotron, DiCoW) and `one-person-on-several-devices-in-published-systems.md` (combining Phones' outputs), and doesn't repeat them. **[inferred]** marks a conclusion no source states. Nothing was rented and nothing was spent.

## The problem, in one paragraph

A CTC speech model like Omnilingual writes one line of letters through time: at each moment (every 20 ms, about 50 a second) it picks the likeliest letter or "nothing". It has no way to write two people at that moment. So where two talk at once, each Phone gets at most the louder voice there, and the other is lost unless some *other* Phone hears that other person louder. In the Typical table 29% of overlapped words come out right against 71% of words said alone, and in Talking over each other 239 of the 313 words no Phone heard at all were overlapped (`where-lost-words-go.md`). The ways round it are: listen to a different Phone for the second voice; mix the Phones' sound so it favours one person; pull one voice out of the sound before the speech model hears it; or teach the speech model to write only the person it is told to.

## What our own Recorded hearings already say

A Recorded hearing keeps every Phone's top 16 guesses at every beat, chosen or not, so "what if we had transcribed a different Phone" can be answered on the Mac for free. The measurement script of `where-lost-words-go.md` was rerun unchanged on main at `1038c28` (after #512 and #513), on the Quick look's first 3 clips of each played Scenario, and its split by overlapped and alone words read out. Each word said goes in the first bucket that fits (same buckets as that note):

Per 100 words said, overlapped (someone else in the Answer key talking during the word) and alone:

| Scenario | Words | Right | A nothing heard on any Phone | B misheard on every Phone | C right only on a Phone not chosen | D heard on a transcribed Phone, dropped | E kept, wrong person or late |
|---|---|---|---|---|---|---|---|
| Typical table, overlapped | 301 | 28.2 | 14.6 | 34.6 | 2.7 | 6.0 | 14.0 |
| Typical table, alone | 780 | 70.1 | 5.0 | 11.4 | 1.3 | 4.1 | 8.1 |
| Talking over each other, overlapped | 674 | 18.4 | 35.5 | 24.0 | 2.4 | 5.2 | 14.5 |
| Talking over each other, alone | 438 | 53.4 | 16.9 | 8.9 | 1.8 | 6.6 | 12.3 |
| Big table, overlapped | 262 | 22.1 | 15.3 | 38.2 | 2.7 | 3.8 | 17.9 |
| Big table, alone | 679 | 64.1 | 7.2 | 10.3 | 1.2 | 2.2 | 15.0 |
| Short replies, overlapped | 287 | 23.7 | 13.2 | 38.3 | 2.1 | 3.8 | 18.8 |
| Short replies, alone | 793 | 70.0 | 5.0 | 9.6 | 1.9 | 3.5 | 10.0 |

What it says:

- **Another Phone almost never has the second voice right.** Only 2.1 to 2.7 overlapped words in 100 were heard right on some Phone that wasn't transcribed. Transcribing every Phone during overlap would win at most that, about 0.8 words in 100 of the whole Typical table.
- **Half or more of overlapped words are heard right on no Phone at all** (A + B: 49 to 60 in 100). Every Phone's speech model wrote the other voice, a garble, or nothing. That is what a front end that hands Omnilingual one voice at a time must win.
- **The prize is large.** If overlapped words came out as often right as words said alone, the Typical table would gain about 12 right words in 100 said (28% of its words are overlapped, 70.1 − 28.2 = 42 points on each), and Talking over each other about 21. Even half that would be the biggest single gain left after Overheard copies and crediting.
- **14 to 19 overlapped words in 100 are heard right but kept under the wrong person or late** (E), about twice the rate for words alone: crediting, not hearing, and outside this ticket.
- Limits as in `where-lost-words-go.md`: 3 clips a Scenario, its own 1 s matching, and each Phone decoded alone.

## The methods

### 1. Transcribe a second Phone for the second voice

**What it is.** When the Diarizer on some Phone says two people are talking, also transcribe the Phone where the *other* person is loudest, and keep each person's words from their own Phone. ADR 120 already does half of this: each Temporary voice talking at a beat is given the Phone where it rises furthest above that Phone's noise, so two talkers by two different Phones already get two Phones. What it can't do is help two talkers who are loudest on the *same* Phone, or a second talker whose turn the Diarizer hasn't heard yet (ADR 120's Consequences: "When two people start at once by different Phones, only one is transcribed until their turns are heard").

**Published gains.** Choosing the best microphone per moment is well studied but always for one talker at a time. Microsoft's PickNet, on real conversations recorded with each speaker's own phone plus one on the table, chose channels live with 64 ms delay and cut WER from 16.4% (one table microphone) to 12.6–13.7%, but scored no overlapped speech ("Dealing with overlapped speech is left to future work") ([PickNet](https://arxiv.org/abs/2201.09586), Tables 1–2). No paper found measures choosing a different device per talker *during* overlap. **[inferred]** The physics only helps when each talker is clearly nearer a different device: at a table of 8–10 people and 6–8 Phones, two talkers beside each other share their loudest Phone.

**Live cost.** One more Grid run of Omnilingual for a beat with two talkers. The Quick look puts a room of 10 Phones at $0.13–0.16 an hour against ADR 100's $1 (`bench/runs/2026-12-04-143821-…/summary.md`), so even doubling the speech model's work stays far inside the budget **[inferred]**. No added delay.

**Can the Recorded hearings test it?** Yes, completely: every Phone's guesses are kept. The ceiling is the "only a Phone not chosen" bucket above: 2.1 to 2.7 overlapped words in 100, under 1 word in 100 of the whole Typical table. Not worth building.

### 2. Combine Phones' sound through the Clock match (delay-and-sum, beamforming)

**What it is.** Shift each Phone's audio so one person's voice lines up across Phones, then add them (delay-and-sum) or weight them so the other person cancels (MVDR, a "beamformer"). The best-known version for meetings, Guided Source Separation (GSS), is steered by who-spoke-when: it uses the diarizer's timings to tell a statistical model which person is which, then builds one beamformer per person.

**Published gains.**
- **GSS on synchronised arrays, offline.** With oracle speaker timings, GSS closed 86.8% (LibriCSS, 7 channels), 65.9% (AMI, 8 channels) and 80.4% (AliMeeting) of the gap between one far microphone and a headset; with a real diarizer, it cut cpWER by 19.5% relative on AMI. "Using more input channels was found to be the single most important factor": 7 channels against 2 cut WER by 50.4% (LibriCSS) and 21.8% (AMI) relative. It uses 15 s of context around each segment ([Raj et al. 2023](https://arxiv.org/abs/2212.05271), §6.1–6.3).
- **Real phones on a table, unsynchronised (LibriWASN).** Five smartphones and four small arrays on a table, recordings of loudspeakers playing LibriCSS. One phone alone, cut by oracle timings: 39.95% cpWER at 40% overlap. With masks from one 6-microphone array and a beamformer over all 9 devices, after sample-exact syncing: about 4.5%. But using only one channel from every device (closest to "only Phones") for the masks "degrades slightly" and gave outliers up to 10.37% ([LibriWASN](https://arxiv.org/abs/2308.10682), Table 2). Its authors: "How to achieve comparable performance with a single-channel system or with moving speakers, remains an open problem."
- **Simulated ad-hoc arrays (Paderborn).** One microphone 29.01% WER; several synchronised arrays 14.23%. Lined up only coarsely, by one cross-correlation over the meeting instead of tracking each device's clock drift, it fell back to 19.63% ([Gburrek et al. 2022](https://arxiv.org/abs/2205.00944), Table 1).
- **Delay-and-sum** is what GSS was built to beat: CHiME-5's delay-and-sum baseline lost to GSS by 21.1% relative ([Raj et al.](https://arxiv.org/abs/2212.05271), §1). NOTSOFAR-1's leading systems all used GSS or MVDR, none delay-and-sum ([NOTSOFAR-1 summary](https://arxiv.org/html/2501.17304v2), §4.3).

**Why it doesn't fit Voicewell now.**
- **Lining-up precision.** Every working system lines devices up to within a sample or so and tracks their drift. Our Clock match leaves 0.5–6 ms of scatter on clean stretches and about 10 ms around steps (`clock-match-on-real-phones.md`); at 16 kHz that is 8–160 samples. **[inferred]** Delay-and-sum adds voices in step only if they line up to a fraction of a cycle, about 0.1 ms at 2 kHz, so at our precision it mostly averages the Phones' noise rather than favouring a person. Mask-based beamformers learn the shift from the audio and tolerate more, but Paderborn's coarse case shows the cost.
- **Every success had a real microphone array** (several microphones a few cm apart on one clock) to learn whose sound is whose. Phones in a browser give one channel each.
- **Not live.** GSS enhanced a 10-minute recording in 159 s, about 0.3 × real time, *over the whole recording*, with 15 s of context around each segment and repeated passes ([Raj et al.](https://arxiv.org/abs/2212.05271), §3); ADR 100 wants words shown within 1 s.
- **Test clips flatter it.** The Bench's rooms are simulated (`composing.py`, pyroomacoustics) with still talkers, exactly where spatial methods do best **[inferred]**.

**Live cost.** Unknown for streaming; the math itself is light compared with Omnilingual, but it adds at least a beat of delay to learn the beamformer **[inferred]**.

**Can the Recorded hearings test it?** No. They keep the speech model's guesses, not audio, and a combined signal needs the speech model to hear it again: a GPU remake of the Recorded hearings.

### 3. Pull one voice out before Omnilingual hears it (separation, steered by the Diarizer)

**What it is.** A small network splits one Phone's sound into two voices (separation), or pulls out the voice of a person it is shown a sample of (target-speaker extraction), and each result goes to Omnilingual as if it were a Phone. TIGER-speech-tiny and MossFormer2 were tried this way and removed: TIGER "lost more on one person talking than it gained on overlaps", MossFormer2 was too slow live (ADR 121, Considered options).

**Published gains, and why TIGER lost.**
- **Separating everywhere hurts single-talker speech; separating only overlaps doesn't.** Microsoft's separation for real ad-hoc devices (phones and laptops) made no-overlap speech *worse* (2 speakers, test: 12.23% → 16.49%) until it added a step that counts talkers and passes one-talker stretches through untouched: then 11.67% with no overlap, and 25.08% → 15.17% at 20–30% overlap ([Wang et al. 2021](https://arxiv.org/abs/2103.02378), Table II). It works in 4 s windows moved every 2 s, the same rhythm as our beats, and its devices were lined up only by cross-correlation, with ±20 ms of shift added in training.
- **A 2026 challenge system** (SmartGlasses Track 2, 3–8 people, one microphone, offline) extracted voices only where its diarizer saw overlap, and fell back to the untouched sound when the extraction looked unreliable: tcpCER 26.64% → 22.88%. Sending the overlap to the recogniser once per talker without extraction gave duplicated words and more insertions ([tttAI](https://arxiv.org/abs/2607.17867), §III-B, Table IV).
- **Why separated sound fools a recogniser:** single-channel enhancement leaves artefacts that hurt recognition more than the leftover noise does. Mixing a little of the original back in ("observation adding", 0.3–0.8 of it) gave about 20% relative fewer errors on real recordings ([Iwamoto et al. 2022](https://arxiv.org/abs/2201.06685)).
- So **[inferred]** TIGER's result is what the literature predicts for separation applied everywhere; the published remedy is to gate it by the Diarizer's overlap and mix back some of the original, neither of which ADR 121 says was tried.

**Live cost.** The separation network runs only on beats where the Diarizer sees two talkers (about 30–40% of speaking time in Talking over each other, 10–15% in the Typical table, `scenarios.py`), and each separated voice is one more Omnilingual Grid run. TIGER-tiny was fast enough; MossFormer2 wasn't. With the GPU at $0.13–0.16 of its $1 an hour, the speech model's extra runs fit **[inferred]**.

**Can the Recorded hearings test it?** No, the separated sound must be heard again by Omnilingual: a GPU remake. Two parts can be checked free on the Mac first. Recorded hearings keep every Phone's Diarizer turns at every beat (`hearing/listener/replay.py`), so how well they flag the Answer key's overlaps, the gate, can be scored from them today. And the separator itself can be run on the Test clips' audio, which is on the Mac, and judged by ear or by a separation score before any rental.

### 4. Teach Omnilingual to write only the person it's told to (target-speaker CTC)

**What it is.** Keep Omnilingual, but fine-tune a copy that is also given who to listen for: a voiceprint, or the Diarizer's "this person is talking now" per frame. It is run once per talker in an overlap. Omnilingual CTC is a wav2vec 2.0-style encoder with a CTC head ([model card](https://huggingface.co/hf-audio/omniasr-ctc-3b-v2)), the same design as the published work below.

**Published gains.**
- **A streaming wav2vec 2.0 CTC system on real TV debates** (Czech, about 16% overlap) added a speaker-conditioned copy steered by a voiceprint (one FiLM layer in the first transformer block) and a 769-parameter overlap detector on the frozen original. Overlapped segments: 68.00% → 35.78% WER; overall 19.80% → 11.75%; single-talker segments "unaffected"; at 1.29–1.44 × the original's compute ([Pražák, Kunešová, Psutka 2025](https://arxiv.org/abs/2506.20288)). Trained only on simulated two-person mixtures.
- The diarization-conditioned line (DiCoW and successors) does the same with the Diarizer's timings instead of a voiceprint, on Whisper (`best-systems-for-many-microphones.md`); a November 2026 paper, on other recognisers (Qwen3-ASR, FireRedAudio), reports 17–18% relative fewer errors than DiCoW with a real diarizer, offline ([Wang et al. 2026](https://arxiv.org/abs/2611.16371)).

**Live cost.** About 1.3–1.4 × today's speech-model work on beats with overlap, within $1 an hour. But it means training our own Omnilingual variant (a GPU rental for training, size unmeasured), keeping it per model size, and re-proving it on every language beyond English, since the published training is one language. It changes Omnilingual's weights, which the owner's "Omnilingual CTC only" rule may or may not allow.

**Can the Recorded hearings test it?** No: training, then a GPU remake.

## Ranking for Voicewell

| Method | Published gain on overlap | Live on our GPU within $1/h | Testable from Recorded hearings | Verdict |
|---|---|---|---|---|
| 1. A second Phone for the second voice | None published during overlap | Yes, no delay | Yes: at most 2–3 overlapped words in 100 | Drop |
| 2. Combine Phones' sound (delay-and-sum, GSS) | Large, but offline, sample-exact sync, a real array | No: offline, 15 s context | No: remake | Drop for now |
| 3. Separation only where the Diarizer hears two, original mixed back | Sessions with 20–30% overlap 25 → 15% WER, no loss alone (Wang 2021); 26.6 → 22.9% tcpCER (tttAI) | Likely, if the separator is TIGER-size | No: remake; the gate yes | **Try first** |
| 4. Target-speaker Omnilingual (fine-tuned) | Overlap 68 → 36% WER, no loss alone, on wav2vec 2.0 CTC | Yes, about 1.3–1.4 × | No: training and a remake | **Second**, needs the owner |

**[inferred]** Method 3 is the cheapest real test: it re-runs a separator ADR 121 already tried, with the two published fixes it lacked (separate only where two talk; mix some of the original back in), needs no training, and fits the next Bench remake. Method 4 has the strongest published gain on almost exactly our design, but means training and keeping our own Omnilingual, and that is the owner's call under "Omnilingual CTC only". Both depend on the Diarizer seeing the overlap, so measure that gate first, free.

## What evidence is missing

- No published system hears overlapped speech live on several single-microphone phones with their own clocks. Every multi-device gain above is offline, needs sample-exact syncing, and most needed a real array.
- No paper measures choosing a different device per talker during overlap.
- The target-speaker CTC result is one language, one domain (TV debates), base-size wav2vec 2.0; nothing on a 3B or on many languages.
- ADR 121 records TIGER's result in one sentence; its numbers, and whether it was gated by overlap, aren't kept anywhere in the repo or its issues.

## Sources

- Raj, Povey, Khudanpur. *GPU-accelerated Guided Source Separation for Meeting Transcription.* 2022. https://arxiv.org/abs/2212.05271
- Gburrek et al. *A Meeting Transcription System for an Ad-Hoc Acoustic Sensor Network.* 2022. https://arxiv.org/abs/2205.00944
- Schmalenstroeer et al. *LibriWASN: a data set for meeting separation, diarization, and recognition with asynchronous recording devices.* 2023. https://arxiv.org/abs/2308.10682
- *Summary of the NOTSOFAR-1 Challenge.* 2025. https://arxiv.org/html/2501.17304v2
- Yoshioka, Wang, Wang. *PickNet: Real-Time Channel Selection for Ad Hoc Microphone Arrays.* ICASSP 2022. https://arxiv.org/abs/2201.09586
- Wang, Yoshioka, Chen et al. *Continuous Speech Separation with Ad Hoc Microphone Arrays.* 2021. https://arxiv.org/abs/2103.02378
- He et al. *The tttAI System for the TSA-ASR Task of the SmartGlasses Challenge 2026.* https://arxiv.org/abs/2607.17867
- Iwamoto et al. *How Bad Are Artifacts?: Analyzing the Impact of Speech Enhancement Errors on ASR.* Interspeech 2022. https://arxiv.org/abs/2201.06685
- Pražák, Kunešová, Psutka. *Lightweight Target-Speaker-Based Overlap Transcription for Practical Streaming ASR.* 2025. https://arxiv.org/abs/2506.20288
- Wang et al. *Structured Speaker Conditioning for Diarization-Guided Target-Speaker ASR.* 2026. https://arxiv.org/abs/2611.16371
- Omnilingual CTC 3B v2 model card. https://huggingface.co/hf-audio/omniasr-ctc-3b-v2
- This repo: ADR 100, ADR 120, ADR 121; `docs/research/where-lost-words-go.md`, `clock-match-on-real-phones.md`; `src/voicewell/bench/scenarios.py`, `src/voicewell/bench/test_clip_set_remaking/composing.py`.
