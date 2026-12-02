# How meeting-transcription benchmarks build and judge their tests

Researched November 2026 to design the Bench's Scenarios (ADR 140): how the established distant, many-speaker meeting benchmarks build their test sets, which hard factors they find cause errors, how credible simulated rooms are, how big a test set must be to tell two systems apart, and what they score. Primary sources only: challenge and dataset papers, official dataset pages and official repositories. Every claim carries its source. **[Inference]** marks conclusions drawn for Voicewell that no source states.

Words used below:
- **Overlap ratio**: the share of speech time when more than one person talks.
- **RIR (room impulse response)**: how a room echoes a sound from one spot to one mic. Convolving clean speech with it makes the speech sound as if it were in that room. NOTSOFAR calls the same thing an ATF (acoustic transfer function).
- **Diarization**: deciding who spoke when.
- **cpWER / tcpWER**: word error rate where words must also go to the right speaker (defined in §5).

## 1. How the benchmarks are built

| Benchmark | Real or simulated | Speakers | Devices | Dev / eval size | Reported by |
|---|---|---|---|---|---|
| **AMI** | Real, 3 rooms, about two-thirds role-played design meetings | 4 per meeting | Headset and lapel per person; 8-mic circular arrays (10 cm radius) | 100 h total. Full-corpus-ASR partition: about 9 h dev and 9 h eval, 81 h train | Mic condition (IHM headset, SDM one distant mic, MDM array) |
| **CHiME-6** | Real dinner parties in 20 homes (kitchen, dining, living phases) | 4 | 6 Kinects, each a 4-mic linear array, unsynchronised | As used in CHiME-7: dev 2 sessions, 4 h 27 min; eval 4 sessions, 10 h 21 min | Session and location in the home |
| **DiPCo** | Real dinner parties, one room | 4 | 5 far-field 7-mic arrays and a close-talk mic each | 10 sessions of 15–47 min. Dev 2 h 43 min (5 sessions), eval 2 h 36 min (5 sessions) | Close-talk vs far-field, per session. Music playback starts partway through each session |
| **Mixer 6** (in CHiME-7/8) | Real interviews | 2 | 10 heterogeneous devices | Dev about 15 h (59 sessions), eval 5 h 45 min (23 sessions) | Per scenario. The eval set is in a room unseen in dev |
| **CHiME-7 DASR** | The three above, as three scenarios | 2–4 | 5–10 devices, any geometry | As above | **Each scenario separately, ranked by the plain average across scenarios** |
| **CHiME-8 DASR** | Adds NOTSOFAR-1 as a fourth scenario | 2–8 | As above, plus one array | As above | Per scenario plus the plain average. Also speaker-counting errors per scenario |
| **NOTSOFAR-1** | Real office meetings, 30 rooms | 4–8 (35 people in all; eval speakers and rooms unseen) | About 5 single-channel commercial devices and 4 seven-mic arrays per meeting | Train 110 meetings, dev 35, eval 170, all about 6 min | Overall plus "data verticals" from per-meeting tags (§6) |
| **AliMeeting / M2MeT** | Real, Mandarin, 13 rooms of 8–55 m² | 2–4 | One 8-mic array on the table, 0.3–5.0 m from speakers | Eval 4 h (8 sessions), test 10 h | **Number of speakers** (2/3/4) with each group's overlap |
| **LibriCSS** | Semi-real: LibriSpeech read speech played from loudspeakers in a real meeting room | 8 per 10-min mini-session | One 7-mic circular array, 33–409 cm from the loudspeakers | 10 h: 10 sessions of 6 mini-sessions | **Overlap ratio**: 0S, 0L (no overlap, short or long pauses), then 10, 20, 30, 40% |
| **SMS-WSJ** | Fully simulated (image method), WSJ read speech | 2 | 6-mic circular array, randomly placed | Separate train, dev and test speaker sets | Overall. Signal metrics and WER |
| **MMS-MSG** | Generator of simulated meetings from any speech corpus | 5–8 in its WSJ meeting example | Any; anechoic or reverberant | 16 meetings of about 2 min per scenario: 64 meetings, 2 h | **No, normal and high overlap**, with everything else held the same |
| **NOTSOFAR simulated training set** | Simulated mixtures convolved with **15,000 measured ATFs** from real rooms | Up to 3 per mixture | Same 7-mic geometry as the real arrays | About 1,000 h, training only | (not a test set) |

Sources:
- AMI: [overview](https://groups.inf.ed.ac.uk/ami/corpus/overview.shtml), [partitions](https://groups.inf.ed.ac.uk/ami/corpus/datasets.shtml), [rooms and mics](https://groups.inf.ed.ac.uk/ami/corpus/meetingrooms.shtml).
- CHiME-6: [Watanabe et al. 2020](https://arxiv.org/abs/2004.09249).
- CHiME-7 DASR, including its Table 1 of hours and sessions: [Cornell et al. 2023](https://arxiv.org/abs/2306.13734).
- CHiME-8 DASR: [Cornell et al. 2024](https://arxiv.org/abs/2407.16447).
- DiPCo: [Van Segbroeck et al. 2019](https://arxiv.org/abs/1909.13447).
- NOTSOFAR-1: [Vinnikov et al. 2024](https://arxiv.org/abs/2401.08887).
- AliMeeting: [Yu et al. 2022](https://arxiv.org/abs/2110.07393).
- LibriCSS: [Chen et al. 2020](https://arxiv.org/abs/2001.11482).
- SMS-WSJ: [Drude et al. 2019](https://arxiv.org/abs/1910.13934).
- MMS-MSG: [Cord-Landwehr et al. 2022](https://arxiv.org/abs/2209.11494), [code](https://github.com/fgnt/mms_msg).

What stands out:
- **Every real benchmark has 2–8 speakers. None has 8–12 people heard by 6–8 unsynchronised consumer devices spread over a table.** The closest are CHiME-6 and DiPCo, which have several devices spread around a room, and NOTSOFAR, which has up to 8 speakers. [Inference]
- **Clock drift between devices is a known real-data problem.** In CHiME-6, the organisers had to correct the CHiME-5 audio afterwards for dropped frames and for "clock-drift (which affects all devices)". They estimated delays by cross-correlation at regular intervals and fitted a straight line through them, the same idea as Voicewell's Clock match ([Watanabe et al. 2020, §3.2](https://arxiv.org/abs/2004.09249)).
- **Processed device audio is not raw mic audio.** NOTSOFAR distinguishes "single-channel" from "single-microphone". Commercial devices output audio already processed by echo cancellation, dereverberation, beamforming and noise suppression, which "significantly differs" from one raw mic ([Vinnikov et al. 2024, §4.1](https://arxiv.org/abs/2401.08887)). Phones do the same. [Inference: the simulated Phones hear raw, unprocessed sound, so the Bench may misjudge how much noise and echo reach the models.]

## 2. Which hard factors cause errors, ranked by evidence

Ranked by how many independent primary sources show the effect, and whether they measure it or only state it.

1. **Overlapping speech.** Strongest evidence: measured in several benchmarks.
   - LibriCSS, same audio and mics, only the overlap changing: with no separation, WER rises 11.8 → 18.8 → 27.2 → 35.6 → 43.3% from 0% to 40% overlap. Even the best 7-channel system goes 8.4 → 21.7% ([Chen et al. 2020, Table 1](https://arxiv.org/abs/2001.11482)).
   - MMS-MSG: ORC-WER is higher in its high-overlap scenario than its normal one under every training setup ([Cord-Landwehr et al. 2022, Tables 2–3](https://arxiv.org/abs/2209.11494)).
   - CHiME-7 calls overlap "a crucial challenge", amounting to "more than 15% of total conversation" ([Cornell et al. 2023](https://arxiv.org/abs/2306.13734)).
   - Natural levels: LibriCSS cites 10–15% between adjacent utterances, and MMS-MSG cites 5–20% of the time. AliMeeting's eval overlap ratio is 16% with 2 speakers, 27% with 3 and 50% with 4 ([Yu et al. 2022, Table 2](https://arxiv.org/abs/2110.07393)).
2. **Number of speakers, and speaker counting in diarization.** Strong evidence, and the most important factor for "the right person".
   - AliMeeting: DER grows with the number of speakers, 4.8% → 10.9% → 23.2% for 2, 3 and 4 speakers ([Yu et al. 2022, Table 3](https://arxiv.org/abs/2110.07393)).
   - CHiME-8 found that adding NOTSOFAR (up to 8 speakers, 6-min meetings) "significantly increases the task's difficulty due to its high number of speakers and very short duration" ([Cornell et al. 2024](https://arxiv.org/abs/2407.16447)).
   - The CHiME-7/8 review: miscounting speakers in the first diarization pass makes errors "propagate catastrophically" through separation and recognition. That makes counting errors "more impactful than other types of diarization errors, even when those speakers have relatively short speech duration" ([Cornell et al. 2025, §5.1](https://arxiv.org/abs/2507.18161)).
   - In NOTSOFAR, the winner's speaker-attributed score (tcpWER) was 22.2% against 17.7% for words alone (tcorcWER). Giving words to the wrong person is a large share of the error ([Abramovski et al. 2025, Table 2](https://arxiv.org/abs/2501.17304)).
3. **Distance and far-field echo.** Strong evidence, but mostly measured as close-talk against far-field rather than metre by metre.
   - DiPCo eval: 42% WER on close-talk mics against 78% far-field, same model ([Van Segbroeck et al. 2019, Table 5](https://arxiv.org/abs/1909.13447)).
   - NOTSOFAR names distance from the device as "the primary challenge" in far-field transcription. It tags far, quiet talkers (`#FarLowTalker`, `#LowTalkers`) for separate analysis ([Vinnikov et al. 2024](https://arxiv.org/abs/2401.08887); [CHiME-8 NOTSOFAR data page](https://www.chimechallenge.org/challenges/chime8/task2/data)).
   - NOTSOFAR's simulated data separates late echo because "late reverberations are known to be a major cause of ASR performance degradation" ([Vinnikov et al. 2024, §4.2](https://arxiv.org/abs/2401.08887)).
4. **How many mics hear a speaker.** Good evidence.
   - LibriCSS at 40% overlap: 21.9% WER with 7 channels against 36.1% with 1 ([Chen et al. 2020, Table 3](https://arxiv.org/abs/2001.11482)).
   - In CHiME-3/4, of all the mismatches studied, "only the number of microphones has a significant impact" ([Vincent et al. 2017](https://merl.com/publications/docs/TR2016-172.pdf)).
   - [Inference: for Voicewell, the counterpart is a person with no Phone near them.]
5. **Noise and low SNR.** Moderate evidence; usually described rather than measured on a sweep.
   - CHiME-6 is characterised by "low signal-to-noise ratio (SNR)" and real domestic noise ([Watanabe et al. 2020](https://arxiv.org/abs/2004.09249)).
   - DiPCo plays music from a set point in every session ([Van Segbroeck et al. 2019](https://arxiv.org/abs/1909.13447)).
   - NOTSOFAR tags `#TransientNoise` (low and high), `#Music`, `#Coughing` and `#Laughing` ([data page](https://www.chimechallenge.org/challenges/chime8/task2/data)).
   - The CHiME-7/8 review notes that a separation front-end introduced speaker-confusion errors with "fast turn-taking dynamics and low SNR" ([Cornell et al. 2025, §4.1](https://arxiv.org/abs/2507.18161)).
6. **Fast turn-taking, short utterances and backchannels.** Moderate evidence.
   - In all four CHiME-8 scenarios, utterances average about 2–4 s, with frequent short interruptions and backchannels that add up to a "nonnegligible" share of overlap ([Cornell et al. 2025](https://arxiv.org/abs/2507.18161)).
   - Segmentation errors "can severely affect ASR performance" (same source).
   - NOTSOFAR tags `#ShortTurnsOverlap`, `#DebateOverlaps` and `#YesOkHmm`.
7. **Movement and changing acoustics** (turning the head, standing up, walking, near a whiteboard). Recognised but little measured.
   - NOTSOFAR built meetings around these on purpose and calls its simulated set's fixed, unchanging ATFs "a notable limitation" ([Vinnikov et al. 2024](https://arxiv.org/abs/2401.08887)).
   - Its data page warns that one person's effect, such as standing near a whiteboard, is diluted when WER is computed over the whole meeting.
8. **Room change, domain and wording.** Evidence of a generalisation gap rather than a single factor.
   - Mixer 6's eval room is new, to test robustness to an unseen room ([Cornell et al. 2023](https://arxiv.org/abs/2306.13734)).
   - Systems tuned for CHiME-6 got worse on Mixer 6 and the reverse ([Cornell et al. 2025](https://arxiv.org/abs/2507.18161)). For Voicewell this argues for scoring each Scenario on its own (§6).

## 3. How simulated rooms are made credibly

**Ways of making room echo**
- **Image method** (simulated rooms): pyroomacoustics has a C implementation of the image-source model for any polyhedral room ([Scheibler et al. 2018](https://arxiv.org/abs/1710.04196)). gpuRIR runs the same image method on GPUs, for speed ([Diaz-Guerra et al. 2020](https://arxiv.org/abs/1810.11359)). SMS-WSJ uses the image method with random room size, array placement and speaker positions ([Drude et al. 2019](https://arxiv.org/abs/1910.13934)).
- **Measured RIRs**:
  - NOTSOFAR measured 15,000 ATFs in real conference rooms, played from a mouth simulator ([Vinnikov et al. 2024](https://arxiv.org/abs/2401.08887)).
  - BUT ReverbDB: real RIRs, background noise and re-recorded speech from 8 rooms ([Szöke et al. 2019](https://arxiv.org/abs/1811.06795)).
  - Ko et al. used 325 real RIRs from RWCP, REVERB and Aachen ([Ko et al. 2017](https://www.danielpovey.com/files/2017_icassp_reverberation.pdf)).

**Sources of noise**
- MUSAN: about 109 h of music, speech and noise under open licences ([Snyder et al. 2015](https://arxiv.org/abs/1510.08484)).
- WHAM!: real café, restaurant and bar ambience recorded on a fixed binaural setup ([Wichern et al. 2019](https://arxiv.org/abs/1907.01160)).
- CHiME-7 trained on MUSAN noise with SLR26 simulated RIRs ([Cornell et al. 2023](https://arxiv.org/abs/2306.13734)).
- NOTSOFAR added transient and steady noise recorded in real rooms with the matching mic geometry.
- SMS-WSJ used only white sensor noise at 20–30 dB SNR, because "a spatially realistic simulation of background noise is still an unsolved problem". Recorded multi-mic noise does not match other geometries or simulated RIRs ([Drude et al. 2019](https://arxiv.org/abs/1910.13934)).

**Known gaps between simulated and real**
- The image method ignores room layout, how reflection depends on frequency and angle, reflections off nearby people, speaker directivity and the device's casing ([Vinnikov et al. 2024, §4.2](https://arxiv.org/abs/2401.08887)).
- LibriCSS records real replays because "simulated data tend to oversimplify room acoustics especially in multi-channel scenarios". NOTSOFAR adds that loudspeaker replay still lacks natural conversation and time-varying acoustics ([Chen et al. 2020](https://arxiv.org/abs/2001.11482); [Vinnikov et al. 2024](https://arxiv.org/abs/2401.08887)).
- CHiME-3/4: "with the exception of MVDR beamforming, most algorithms perform consistently on real and simulated data" ([Vincent et al. 2017](https://merl.com/publications/docs/TR2016-172.pdf)). Multi-mic beamforming is exactly where simulation misleads.
- For training data, the gap between simulated and real RIRs "can be eliminated when point-source noises are added" ([Ko et al. 2017](https://www.danielpovey.com/files/2017_icassp_reverberation.pdf)). A few real RIRs chosen to match the target room did as well as many simulated ones, and the two combined did best ([Szöke et al. 2019](https://arxiv.org/abs/1811.06795)). These findings are about training models, not about judging them.
- [Inference: for a Bench that compares main against a branch, the question is whether the simulation ranks changes the same way real rooms would, not whether its absolute WER matches. The CHiME-3 result suggests it mostly does, except for steps that rely on fine detail of how sound differs between mics. For Voicewell that means the Clock match, which places Phones by their shared sound, and picking which Phone heard someone best by loudness.]

## 4. Test set sizes, and judging whether a difference is real

**Sizes**
- Real dev/eval sets run from about 2.5 h (DiPCo, 5 sessions each) to about 10 h (CHiME-6 eval, AMI, AliMeeting test), and 35 / 170 meetings for NOTSOFAR (§1).
- The simulated MMS-MSG test uses 2 h (64 two-minute meetings) per overlap scenario.

**What sets precision**
- NOTSOFAR argues that **the number of independent meetings, not hours, sets how precise a score is**: "prolonged recordings from the same meeting offer diminishing returns". It treats each meeting as an independent sample so that confidence intervals mean something, and notes that "the narrowness of these confidence intervals is determined by the number of meetings rather than the total recorded hours" ([Vinnikov et al. 2024, §4.1](https://arxiv.org/abs/2401.08887)).
- It criticises AMI's 18/16 dev/eval sessions and AliMeeting's 20 test sessions as small samples, where "a severe diarization error in just one session could significantly impact the overall score" (same source).

**Matched-pair comparison**
- NOTSOFAR's official analysis code computes a 95% confidence interval for the **per-meeting difference** between two systems, using a Student's t or bootstrap interval. It recommends comparing the difference rather than each system's own interval, because pairing "leads to smaller variance (for the difference) and hence tighter confidence intervals". To claim one system is better, "the CI of the difference should not contain 0". It computes intervals over meetings rather than device streams, "which are more likely to be i.i.d." ([`utils/results_analysis.py`](https://github.com/microsoft/NOTSOFAR1-Challenge/blob/main/utils/results_analysis.py)).
- NIST's SCTK `sc_stats` provides the Matched Pairs Sentence-Segment Word Error test (MAPSSWE) alongside McNemar, sign and Wilcoxon signed-rank tests ([SCTK `st_opt.htm`](https://github.com/usnistgov/SCTK/blob/master/doc/st_opt.htm)).

**Bootstrap pitfalls**
- Resampling single utterances gives confidence intervals that are too narrow when errors are correlated, for example by speaker or topic. Resampling whole blocks fixes this ([Liu & Peng 2020](https://arxiv.org/abs/1912.09508), building on Bisani & Ney 2004).
- [Inference for Voicewell: one Test clip is one block, because its speakers and room are shared.]

**How much data detects a 1–2 point change.** No source gives a rule. [Inference] For a matched-pair comparison, take the spread (standard deviation) of the per-clip difference between branch and main as σ_d. To detect a true change Δ at 95% confidence with 80% power, you need about n ≈ (2.8 · σ_d / Δ)² clips.
- If clips disagree by σ_d = 4 points: Δ = 2 needs about 31 clips and Δ = 1 about 125.
- If σ_d = 8 points: about 125 and 500.
- σ_d must be measured on the Bench's own clips. Because the Bench replays Recorded hearings, main against main has no run-to-run noise, so σ_d comes only from how differently a change affects different clips.

## 5. Metrics, briefly

- **cpWER**: concatenate each speaker's words, try every pairing of output speakers with true speakers, and keep the pairing with the lowest WER. Words given to the wrong person count as errors ([MeetEval, von Neumann et al. 2023](https://arxiv.org/abs/2307.11394)).
- **tcpWER**: cpWER where a word only counts as correct if its time is plausible, within a collar. Needs times on the words; faster to compute than cpWER (same source).
- **ORC-WER / tcORC-WER**: finds the best assignment of the true lines to the output streams, ignoring who said it. It measures words alone.
- **DER / JER**: diarization error rate and Jaccard error rate, on time segments rather than words. CHiME-6/7 and M2MeT used a 0.25 s collar. NOTSOFAR found DER "a less reliable predictor of the final ASR accuracy" than expected ([Abramovski et al. 2025](https://arxiv.org/abs/2501.17304)).
- **MeetEval** ([github.com/fgnt/meeteval](https://github.com/fgnt/meeteval)) implements cpWER, tcpWER, ORC-WER, tcORC-WER and MIMO-WER behind one interface. The CHiME-8 tooling scores through it.
- **Headline metrics:**
  - **CHiME-8 DASR** ranks by **tcpWER with a 5 s collar, averaged across its four scenarios**, after Whisper-style text normalisation ([Cornell et al. 2024](https://arxiv.org/abs/2407.16447)).
  - **NOTSOFAR-1** ranks by **tcpWER**, speaker-attributed, with **tcORC-WER** as a second, words-only ranking. Both are computed per session and then averaged ([Vinnikov et al. 2024](https://arxiv.org/abs/2401.08887); [Abramovski et al. 2025](https://arxiv.org/abs/2501.17304)).
  - CHiME-7 used DA-WER, a cpWER variant with speakers matched by DER, averaged across scenarios.

## 6. A balanced baseline plus stress conditions: published practice

All directly sourced:
- **LibriCSS** reports a no-overlap baseline (0S and 0L) beside stress levels of 10–40% overlap, on the same speakers, room and mics ([Chen et al. 2020](https://arxiv.org/abs/2001.11482)).
- **MMS-MSG** builds "no", "normal" and "high" overlap scenarios that use "the same configuration except for the overlap sampling … so that the scenarios only differ in the amount of overlap", "to accurately determine the impact an increasing overlap has" ([Cord-Landwehr et al. 2022](https://arxiv.org/abs/2209.11494)). This is the closest published match to one-hard-factor-per-Scenario.
- **NOTSOFAR** says that "to truly evaluate a system's accuracy, it is essential to test it not only in typical scenarios but also in rare events". It makes some meetings "purposefully dominated by rare events … for testing algorithms under those conditions in an isolated manner", and reports results "both averaged across all meetings and within each data vertical" ([Vinnikov et al. 2024](https://arxiv.org/abs/2401.08887)). Its tags include a baseline (`#NaturalMeeting`, `#TurnsNoOverlap`) and stress tags (`#DebateOverlaps`, `#Crowded`, `#FarLowTalker`, `#TransientNoise`, `#WalkAndTalk`, `#TalkNearWhiteboard`, `#LeaveAndJoin`, …) ([data page](https://www.chimechallenge.org/challenges/chime8/task2/data)).
- **CHiME-7/8** score each scenario separately and rank by their plain average, "to encourage participants to develop a model whose performance is consistent across all three scenarios" ([Cornell et al. 2023](https://arxiv.org/abs/2306.13734)). The review describes this as "stress-testing" robustness ([Cornell et al. 2025](https://arxiv.org/abs/2507.18161)). This matches ADR 140's equal weighting of Scenarios.

## What this means for Voicewell's Bench

Everything in this section is **[Inference]** built on the sourced points above. Section numbers say which.

**Recommended Scenarios.** Each holds the others at the "typical meeting" settings and turns up one factor, as MMS-MSG and LibriCSS do (§6). The first four have the strongest evidence (§2).

1. **Typical meeting (baseline).** 8–10 speakers and 6–8 Phones spread over the table. About 10–15% overlap, mild room echo, quiet background, every speaker within reach of some Phone. It anchors the others, and a change that helps a stress Scenario but hurts this one shows up as a trade.
2. **Talking over each other.** About 30–40% overlap, quick turns, backchannels ("yeah", "mm") and interruptions. This is the strongest single factor (§2.1), and LibriCSS shows WER climbing steadily with each step up in overlap.
3. **Many people, some rarely speaking.** 12 speakers, including two or three who say only a few short lines. This tests speaker counting, which the CHiME-8 results show does the most damage to "the right person" (§2.2).
4. **No Phone nearby.** Speakers seated 1.5–3 m from the nearest Phone, plus a quiet talker. This covers distance (§2.3) and Voicewell's version of "fewer mics" (§2.4), and stresses picking the Phone that heard someone best.
5. **Noisy room.** Café-style babble plus transient sounds such as cutlery, a door or a laugh, at low SNR (§2.5). Draw the noise from MUSAN or WHAM!-type recordings, and place it as a point source in the simulated room so each Phone hears it differently (§3).
6. **Echoey room.** A large or hard-walled room with long reverberation (§2.3, §3).
- *Optional later:* people moving or turning (§2.7). Fixed RIRs cannot model this well, and NOTSOFAR names fixed acoustics as its simulation's main limit. Phone clock offsets and drift already belong in every Test clip (ADR 140) rather than a Scenario of their own, since CHiME-6 shows they are always present on real devices.

**Credibility of the simulated room**
- Mix a set of **measured** RIRs into the image-method rooms, for example BUT ReverbDB. A few matched real RIRs perform as well as many simulated ones (§3).
- Put noise in as a source placed in the room, not as the same noise added to every Phone.
- Remember that the Clock match and the choice of the best Phone depend on fine detail of how the sound differs between Phones, which is where simulation is weakest (Vincent et al., MVDR).
- Phones also clean up their own audio. Consider an optional automatic-gain and noise-suppression step on each simulated Phone (§1, NOTSOFAR "single-channel").

**Clip length and amount of speech**
- **Clip length: about 1.5–3 min.** That is long enough for every speaker in a 12-person clip to talk several times, which speaker counting needs. Real utterances average 2–4 s (§2.6). It also gives the Clock match far more than the 6 s it needs to settle (`clock-match-on-test-clips.md`). It stays short enough to make many independent clips. NOTSOFAR's meetings are 6 min and MMS-MSG's 2 min.
- **About 30–40 clips per Scenario**, each with its own seed: different AMI speakers, seating and room, so clips are close to independent. That is about 1–2 h of audio per Scenario. It matches MMS-MSG's 2 h per scenario and DiPCo's dev set, and is about the count needed to see a 2-point move if clips disagree by about 4 points (§4).
- **Clip count matters more than clip length** (NOTSOFAR, §4). For 1-point moves, add clips, not minutes.
- Mixing in speakers from several AMI meetings is needed to reach 8–12 voices, because AMI meetings have 4 people. This mixes topics within a clip, which matters little for word scoring.

**Scoring**
- Headline per Scenario: **tcpWER** (the right words from the right person), with **tcORC-WER** beside it to show whether a move came from the words or from who they were credited to. This follows NOTSOFAR and CHiME-8 (§5); the metrics ticket decides.
- Compute both with MeetEval, per clip.

**Deciding whether a move is real**
- For each Scenario, compute branch minus main **per Test clip**, using the same clips and the same Recorded hearings.
- Report the mean difference with a 95% confidence interval: Student's t, or a bootstrap that resamples **whole clips**, never single lines (NOTSOFAR code; Liu & Peng).
- A move is "beyond what the Test clips can tell apart" only when the interval excludes 0. Otherwise it is "within" (ADR 140's wording).
- Record σ_d from the first few comparisons and use it to resize Scenarios that cannot resolve the moves people care about (§4).
