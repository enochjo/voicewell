# One person on several devices, in published systems

**Conclusion: no published system does what Voicewell does: hear each Phone on its own, follow each Phone's speakers on their own, and link them across Phones within about 2 s. The systems that make one person one voice do it in one of two ways. Most decide who speaks once, over every device's audio together, after the meeting is over. The one streaming system (Microsoft's Project Denmark) had every attendee record their voice beforehand. So nothing can be copied whole. Three ideas do carry over, and the first two are free on the Mac: (1) a word kept from one Phone drops the same words kept from another Phone at the same moment, compared by their text (Hitachi, 2020); (2) link two Phones' speakers on all the evidence so far and let a link change later, as DOVER-Lap does over a whole meeting, instead of deciding at a speaker's first word; (3) compare voices by sound, with a small model whose licence allows paid use, which costs a GPU remake and fits a link made after about 1.5 s of speech, not at the first word.**

Research for issue #110, for the map #106 and the problem #91, 29 November 2026. Primary sources only: papers and official repositories. No commercial app was looked into.

## Why Voicewell's problem is bigger than the papers'

- Voicewell has two layers of "who": each Phone's Diarizer speakers, then Temporary voices linked across Phones by timing alone (`LINKED_SHARE` 0.5, decided at a speaker's first word, `src/voicewell/transcript/__init__.py`). Words are then kept only from the Phone that hears their voice best (ADR 120). When a link is missed, every Phone that hears the person keeps their words, and those are the Overheard extra words: 51–81 in 100 words said (`the-full-remake-on-two-cards.md`).
- The published systems mostly never meet this. They combine devices **before** deciding who speaks: by joining the audio into one beam (beamforming), or by one diarization fed with features from every device. One person then gets one label from the start. **[inferred]** This is why duplicate words are a footnote in the papers and the main problem here.
- The systems that combine devices **after** hearing (Project Denmark's word vote, Hitachi's duplicate removal, STCON's diarization fusion) are the ones that transfer.

## What each system does

| System | How one person becomes one speaker | Which device's words are kept | Streaming? | Gain |
|---|---|---|---|---|
| **Project Denmark**, Microsoft (Yoshioka et al. 2019) | Voiceprints: every attendee recorded about 30 s beforehand; each stretch of words goes to the closest voiceprint (d-vectors, 128 numbers, every 320 ms) | All devices vote word by word (ROVER), speaker labels too; "a simple filter" removes words that still appear twice | Words in real time; the vote runs online in a sliding window; the better vote (CNC) only after the meeting | 7 phones and laptops, own data: speaker-attributed WER 34.4% one device → 28.5% online vote → 26.7% offline best |
| **Hitachi** (Horiguchi et al. 2020) | One clustering over every mic: each mic's voiceprint (x-vector) **plus each mic's loudness relative to the others**, because voiceprints weaken with distance | Duplicate removal: two results that overlap in time, read alike (edit distance) and have different speakers are one; the speaker who talked longest keeps it | No, after the meeting; known number of people | 11 mics: CER 38.2% one mic → 28.7%; without duplicate removal 31.9% |
| **CHiME-8 winner, STCON** (Mitrofanov et al. 2024) | Diarization per channel by 12 pipelines, fused with DOVER-Lap per channel and then across channels | Best 80% of channels kept (MicRank); separation (GSS) and lattice fusion pick the words | No, whole sessions | Dev macro tcpWER 20.2% over four datasets |
| **NTT, CHiME-8** (Kamo et al. 2025) | Neural diarization (EEND-VC, TS-VAD) over all arrays | A rule chooses the relevant mics, then beamforming | Not stated **[inferred: offline]** | 63% better than the challenge baseline |
| **DOVER-Lap** (Raj et al. 2021) | Matches speakers across outputs by how much their talking times overlap, over the whole recording, then votes region by region | Not a word step | Offline | AMI test DER 21.5% → 20.5%; on 7-channel LibriCSS, beats beamforming (9.02% vs 9.33%) |
| **Crosstalk detection**, Sheffield/Edinburgh (Wrigley et al. 2005) | Not speakers: per channel, is this the wearer, someone else bleeding in, or both | Frames labelled "crosstalk" are not transcribed; cross-correlation between channels was among the best features | Frame by frame, 10 ms | ICSI meetings: "speaker alone" found 76.5% of the time on average, up to 96%; ASR near hand-cut segments |
| **NOTSOFAR-1** (Vinnikov et al. 2024) | One device per meeting, known geometry | n/a | n/a | Not relevant to several devices |

Sources for each row are listed at the end.

### Points worth knowing

- **Denmark's vote is the closest thing to Voicewell**, as it heard each device separately. Without joining the audio, voting across 7 devices cut speaker-attributed errors by 17% against one device, and most of that came from voting the speaker, not the words (WER only 27.0% → 25.3%). Its speaker errors fell 44% from pooling every device's speaker evidence.
- **But Denmark found the vote fails when devices differ a lot in quality.** On RT-07, adding a second, worse mic made the result worse than one mic; joining the audio first evened the devices out. This is what ADR 120 found when merging a near and a far Phone's text.
- **Denmark leaned on enrolment.** Without voiceprints recorded beforehand its speaker step does not work as published. Voicewell has none in a first session (Remembered voices are milestone 7).
- **Hitachi is the cheapest gain on record:** duplicate removal alone was worth 3.2 points of CER, about a tenth of its errors, at the cost of string comparisons.
- **Hitachi avoided timing-based (phase) features across devices** because unsynchronised devices run at slightly different rates, and used loudness ratios instead. Voicewell's Clock match leaves 0.5–6 ms of scatter (`clock-match-on-real-phones.md`), so the same caution applies.
- **DOVER-Lap links speakers across outputs by overlapping talking time**, which is what `LINKED_SHARE` does, but with the whole recording's evidence and one best matching over all speakers at once, not a decision at each speaker's first word.
- **No AMI number exists for several unsynchronised devices.** AMI's distant recordings are one synchronised 8-mic array. The best streaming AMI result found (VarArray with t-SOT, Microsoft 2022: WER 13.7% dev, 15.5% eval) needs that synchronised array and attributes no speakers.
- **Joining the audio is out of reach.** Beamforming, separation (GSS, CSS) and VarArray need the devices lined up to about a sample. ADR 120 already rejected this.

## What fits Voicewell's limits

| Limit | What passes |
|---|---|
| About 2 s to a final word | Duplicate removal on final words; a voiceprint compare added later; a link revisited. Not: whole-session fusion, offline vote (CNC), enrolment |
| Phones anywhere on the table, own clocks | Anything after hearing. Not: beamforming, separation, phase features |
| One small rented GPU | A speaker-embedding model of 6–25M weights **[inferred: a small share of a trip]**. Not: CHiME-8 stacks (12 diarization pipelines, separation, lattice fusion) |
| Paid use | DOVER-Lap (MIT), meeteval (MIT), NOTSOFAR-1 code (MIT), diart (MIT), SpeechBrain ECAPA-TDNN (Apache-2.0), WeSpeaker ResNet34 via pyannote (CC-BY-4.0), NVIDIA TitaNet-large (CC-BY-4.0, about 23M weights). These voiceprint models are trained on VoxCeleb; their model cards give the licence above |

## Recommendation for #91, ranked

1. **Drop duplicates by text, after linking** (Hitachi). When a word kept from one Phone overlaps in time a word kept from another, the two read alike, and they are under different Temporary voices, keep only the one from the Phone where the speaker rises further, and, **[inferred]** better still, merge the two voices from then on. It goes straight at the Overheard extra words and needs no change to hearing. **Cost:** free on the Mac and replayable on the Bench; a few days' work. **Risk:** two people saying the same short word at once ("yeah") lose one; holding it to words of three or more letters, or to runs of several words, would limit that **[inferred]**. Near and far Phones spell differently (ADR 120), so the match must allow some difference. A word can only be dropped once both Phones have reached it, which waits on the slower Phone.
2. **Link on more evidence, and let a link change** (DOVER-Lap's idea, done as the session runs). Keep scoring every pair of speakers across Phones by shared talking time as the session goes, and merge two voices when the evidence becomes clear, rather than deciding for good from about 1 s. **Cost:** free on the Mac; needs a new ADR, because Saved lines already shown could change voice (ADR 121). **Risk:** lines shown under one voice move to another. **[inferred]** Showing the merge as "these two are one person" rather than rewriting lines may be acceptable to readers.
3. **Add each Phone's loudness to linking** (Hitachi's loudness ratios). Voicewell already measures each speaker's rise on each Phone (ADR 120). **[inferred]** Two Phones' speakers who rise and fall together at the same moments are likely one person, even with little shared talking time yet. **Cost:** free on the Mac. **Risk:** untested anywhere in this form; ADR 140 warns simulated rooms are weakest at fine differences between Phones, so the Bench may flatter it.
4. **Compare voices by sound** (Denmark, Hitachi, every CHiME-8 entry). A small voiceprint model (ECAPA-TDNN, Apache-2.0, first choice for its licence) checks linked and unlinked voices. It needs about 1.5 s of speech to be trusted (ADR 121), so it fits idea 2's later merge, not the first word. Far Phones give weaker voiceprints (the reason Hitachi added loudness). **Cost:** one remake of the Recorded hearings, about $0.82 on RTX 2000 Adas, plus a measurement of its GPU time; a week or more of work. Milestone 7 could reuse the same voiceprints.
5. **Not worth trying now:** joining Phones' audio (beamforming, separation), whole-session fusion as CHiME-8 does it, word voting across Phones (Denmark found it hurts when Phones differ in quality), cross-correlation crosstalk detection (needs audio the Recorded hearings don't keep, and phase across Phones is shaky).

## Sources

- Yoshioka, Chen, Dimitriadis, Hinthorn, Huang, Stolcke, Zeng. *Meeting Transcription Using Virtual Microphone Arrays.* Microsoft Technical Report MSR-TR-2019-11, the long version of the Interspeech 2019 paper *Meeting Transcription Using Asynchronous Distant Microphones*. https://arxiv.org/abs/1905.02545 (Tables 2, 3, 5, 6; sections 3.4, 3.5, 4.3).
- Horiguchi, Fujita, Nagamatsu (Hitachi). *Utterance-Wise Meeting Transcription System Using Asynchronous Distributed Microphones.* https://arxiv.org/abs/2007.15868
- Mitrofanov et al. *STCON System for the CHiME-8 Challenge.* CHiME 2024. https://arxiv.org/abs/2410.13411 ; ranking: https://www.chimechallenge.org/challenges/chime8/task1/results
- Kamo et al. *Microphone Array Geometry Independent Multi-Talker Distant ASR: NTT System for the DASR Task of the CHiME-8 Challenge.* https://arxiv.org/abs/2502.09859
- Raj et al. *DOVER-Lap: A Method for Combining Overlap-aware Diarization Outputs.* SLT 2021. https://arxiv.org/abs/2011.01997 ; code (MIT): https://github.com/desh2608/dover-lap
- Wrigley, Brown, Wan, Renals. *Speech and Crosstalk Detection in Multichannel Audio.* IEEE Trans. Speech and Audio Processing 13(1), 2005. https://www.cstr.inf.ed.ac.uk/downloads/publications/2005/sap04-xtalk.pdf
- Vinnikov et al. *NOTSOFAR-1 Challenge.* https://arxiv.org/abs/2401.08887 ; code (MIT): https://github.com/microsoft/NOTSOFAR1-Challenge
- *The CHiME-7 DASR Challenge.* https://arxiv.org/abs/2306.13734
- Yoshioka et al. *VarArray.* https://arxiv.org/abs/2110.05745 ; Kanda et al. *VarArray Meets t-SOT.* https://arxiv.org/abs/2209.04974
- Licences read from the model cards and repositories, 29 November 2026: https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb , https://huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM , https://huggingface.co/nvidia/speakerverification_en_titanet_large , https://github.com/juanmc2005/diart , https://github.com/fgnt/meeteval
