# What the best systems do with several far-away microphones at a table

**Conclusion: the most accurate published systems still work after the meeting, on microphones whose clocks have been lined up, with a separate step for "who spoke when", then a step that pulls each voice out of the mix, then a speech model, and often several of each voted together. None of that runs live on one rented GPU, and none of it has been shown on phones with their own clocks. What changed in 2025–2026 is that single models now write the words and the speaker together, and one of them streams: Microsoft's VibeVoice-ASR-Streaming credits words to speakers about 2 s after they are said, in ten languages including Korean, beating Azure's and Google's live services on every meeting test it was put to. A second live route is a fast "who spoke when" model (NVIDIA's Nemotron 3 Diarization, up to 8 speakers, 0.3–1 s delay, free for paid use) feeding a speech model told which speaker to write down. Both hear one microphone at a time. So the open question for Voicewell is not "which model" but how to combine several phones' outputs live, and published evidence on that is still missing. Five approaches are worth a designer's attention, listed at the end.**

Research for issue #236, for the map #228, 30 November 2026. Primary sources only: challenge summary papers, system papers, official model cards and official product documentation. It builds on, and does not repeat, `one-person-on-several-devices-in-published-systems.md` (Project Denmark, Hitachi, DOVER-Lap, CHiME-8's STCON) and `meeting-transcription-test-methodology.md` (how the test sets are built and scored). **[inferred]** marks a conclusion no source states.

Words used below:
- **Diarization**: deciding who spoke when, without knowing who they are.
- **Enrolment**: each person gives a short voice sample, so the system knows their voice from the start.
- **Speaker-conditioned recognition** (target-speaker recognition): a speech model is told which speaker to write down, and writes only that person's words from a mix.
- **WER / CER**: share of words (or characters, for Chinese, Japanese, Korean, Thai) wrong. **cpWER / tcpWER**: the same, but a word also counts as wrong if credited to the wrong person (tcp also checks the timing). Lower is better. "tcpMER" mixes the two by language.
- **Separation**: pulling one voice out of a mix of several.

## 1. What the competitions found

| Competition | What was tested | Winner and score | What the winner did | Live? |
|---|---|---|---|---|
| **NOTSOFAR-1** (CHiME-8, 2024) | Real office meetings, 4–8 people, devices on the table | USTC-NERCSLIP: tcpWER **10.8%** with a 7-mic array, **22.2%** with one channel ([Summary, Tables 2–3](https://arxiv.org/html/2501.17304v2)) | Who-spoke-when first, refined per speaker (TS-VAD); then guided source separation; then a Whisper model fed WavLM features and adapted to far-off, separated speech ([§4](https://arxiv.org/html/2501.17304v2)) | No. "Latency, streaming or compute cost" are not discussed |
| **CHiME-7 and 8 DASR** (2023–24) | Four kinds of real recordings, any mic layout | Reviewed across 32 systems from 9 teams ([Cornell et al. 2025](https://arxiv.org/abs/2507.18161)) | All top systems used guided source separation and a second, per-speaker who-spoke-when pass; most used ensembles | No |
| **MLC-SLM 2025** (Interspeech) | Two-person phone recordings, 11 languages, ~20 min each | MegaAIS: tcpMER **16.53%**; baseline 60.39% ([Summary, Task 2](https://arxiv.org/html/2509.13785v1)) | Chain of separate parts: voice detection, voiceprints, clustering, then Whisper-encoder + large language model | No |
| **MLC-SLM 2026** (Interspeech, 2nd) | Same kind of data, 14 languages | MOSS Transcribe Diarize: tcpMER **14.93%**; 2nd a chain of parts at 15.41% ([Summary, Table 1](https://arxiv.org/pdf/2609.27514)) | One model writes speaker, time and words together (Whisper-large-v3 encoder + Qwen3-8B) | No, whole recordings |
| **SLT 2026 SmartGlasses** | Mandarin, glasses-worn mics; Track 2: meetings of 3–8 people, ~19 min | hfchen: tcpCER **27.95%**; every other entry above 48% ([Gao et al. 2026, §IV-A](https://arxiv.org/abs/2608.12034)) | Same MOSS Transcribe Diarize design, with extra training on many-speaker audio | No |
| **CHiME-9 MCoRec** (2026) | Several separate conversations in one room; who belongs to which conversation | No official ranking found. USTC reports joint error 15.70% ([2603.01415](https://arxiv.org/pdf/2603.01415)); BUT 33.7% WER on dev ([2604.27436](https://arxiv.org/abs/2604.27436)) | Uses video as well as audio | No |

What these say, for Voicewell:

- **Who-spoke-when is the hard part, and counting the people is the hardest part of that.** The CHiME-7/8 review: "accurate speaker counting in the initial diarization pass is crucial, as errors propagate catastrophically" ([Cornell et al. 2025, §1](https://arxiv.org/abs/2507.18161)). In MLC-SLM 2026, in-domain tuning of who-spoke-when was "one of the most influential components" ([§5.2](https://arxiv.org/pdf/2609.27514)).
- **More people means many more errors, fast.** In SmartGlasses Track 2 the mean tcpCER was 15.5% with 3 people, 31.9% with 4, 49.3% with 5, and above 63% with 6–8 ([§IV-C](https://arxiv.org/abs/2608.12034)). Overlap rose with group size too, from 3.9% of the time with 3 people to 28.1% with 8. **[inferred]** A table of 6–10 is past where today's best systems are reliable on one device.
- **Several microphones help a lot, when lined up.** NOTSOFAR's winner was 51% better with the array than with one channel ([§7](https://arxiv.org/html/2501.17304v2)). But that array is one device with one clock.
- **Neural separation still loses to the older guided method.** "All participating teams relied on guided source separation" ([Cornell et al. 2025, §1](https://arxiv.org/abs/2507.18161)); USTC's neural alternative was 3–4% worse ([NOTSOFAR summary §4.4](https://arxiv.org/html/2501.17304v2)). Guided separation needs the microphones lined up in time and the whole session's who-spoke-when first.
- **Combining microphones was mostly crude.** Most CHiME systems "relied on simple ensembling techniques to fuse information across microphones rather than native multi-channel processing" ([Cornell et al. 2025, §4.3](https://arxiv.org/abs/2507.18161)). In SmartGlasses, one team tried separation and ended up simply averaging the four channels ([§IV-A](https://arxiv.org/abs/2608.12034)).
- **Large language models as a clean-up step barely helped** in CHiME: "only marginal improvements despite significant computational overhead" ([Cornell et al. 2025, §1](https://arxiv.org/abs/2507.18161)). In 2026 they became the recognizer itself instead (MLC-SLM, SmartGlasses).
- **No competition tests live output, delay or cost.** None found has a streaming track. This is the biggest gap between the competitions and Voicewell.

## 2. Models that write the words and the speaker together

| Model | How it works | Accuracy (test) | Delay | Size / GPU | Languages | Licence |
|---|---|---|---|---|---|---|
| **VibeVoice-ASR-Streaming** (Microsoft, Sep 2026) | Reads 2.9 s chunks plus 0.5 s look-ahead, writes "Speaker 1: …" with the words; keeps the whole session so far in memory to keep speakers' numbers stable | cpWER: AMI one far mic **39.0%** vs Azure 41.4%, Google 73.6% (first label) / 46.7% (final label); AMI headsets 27.5% vs Azure 31.9%; 9-language conversations avg **22.75%** vs Azure 27.06%; Korean cpCER 23.22 vs Azure 23.97 ([Table 2](https://arxiv.org/pdf/2609.02812)) | Expected **2.00 s** to a credited word (1.53 s with 2 s chunks, slightly worse). **First output 3.5 s** after start. Azure measured 8.21 s, Google 9.12 s ([§4, §6](https://arxiv.org/pdf/2609.02812)) | 1.5B and 7B. 7B on one A100 80GB: 146–208 ms to decode each 2 s chunk, one stream ([Table 8](https://arxiv.org/pdf/2609.02812)) | Trained and tested on 10: English, Chinese, French, German, Italian, Japanese, Korean, Portuguese, Russian, Spanish ([§4, §6](https://arxiv.org/pdf/2609.02812)) | Weights released ([repo](https://github.com/microsoft/VibeVoice)); the parent VibeVoice-ASR is MIT ([card](https://huggingface.co/microsoft/VibeVoice-ASR)). Streaming weights' licence not stated in the paper |
| **VibeVoice-ASR** (Microsoft, Jan 2026) | Same idea, whole recording up to 60 min at once | cpWER AMI far mic 28.82%, AliMeeting 29.33%, 11-language MLC avg 14.81% ([docs](https://raw.githubusercontent.com/microsoft/VibeVoice/refs/heads/main/docs/vibevoice-asr.md)) | After the recording | ~7B ([docs](https://raw.githubusercontent.com/microsoft/VibeVoice/refs/heads/main/docs/vibevoice-asr.md)) | 50+ claimed; fine-tuned mainly on English and Chinese, "performance may drop" elsewhere ([report §limitations](https://arxiv.org/html/2601.18184)) | MIT |
| **MOSS Transcribe Diarize** (OpenMOSS, 2026) | Whole recording up to 90 min; speaker and time written as tokens | cpCER AISHELL-4 15.83, AliMeeting 22.17 vs VibeVoice-ASR 24.99 / 29.33 ([card](https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize)); won MLC-SLM 2026 and SmartGlasses 2026 (§1) | After the recording | 0.9B | 50+ claimed; report says mainly Chinese and English ([2601.01554](https://arxiv.org/pdf/2601.01554)) | Apache-2.0 |
| **Microsoft t-SOT + t-vector** (2022) | Streaming; one output line, a "change" mark between speakers; voice vector per word | LibriSpeechMix / LibriCSS only ([Kanda et al. 2022](https://arxiv.org/abs/2203.16685)) | Word by word | Research model | English | Not released |

Points worth knowing:

- **An end-to-end model decides "who" from the words as well as the voice.** VibeVoice-ASR-Streaming's speaker labels did not improve when the label was put after the words rather than before (31.56 vs 31.55 average cpWER, [Table 6](https://arxiv.org/pdf/2609.02812)). The authors' reading: it settles who is speaking "from lexical and conversational evidence as much as from voice", within the chunk. By contrast, letting Google revise its labels after the whole recording cut cpWER by 27–32 points ([§5](https://arxiv.org/pdf/2609.02812)). **[inferred]** For a voice-only "who" step, waiting and revising is worth a lot; for an end-to-end model, much less.
- **Its limits matter for a meeting app.** The released checkpoints handle **at most 8 minutes**, because memory grows with session length ([§3.1, §6](https://arxiv.org/pdf/2609.02812)). Long overlap is written one speaker after the other and "performance degrades". Delay: 2.0 s expected, 3.5 s at the start, so it misses a 1 s "first shown" but could fit a 3 s "final" **[inferred]**. Its evaluation is one far microphone, never several devices.
- **For words alone, a cloud live service is close.** Gemini 3.5 Transcribe Live had a 25.23 five-set mean WER vs 24.66 for VibeVoice-ASR-Streaming; OpenAI's and ElevenLabs' live models were near 40 ([Table 1](https://arxiv.org/pdf/2609.02812)). Those were scored on words only, with no speakers.
- **Speaker counts are untested past the test sets.** No model card above states a maximum number of speakers. AMI has 4, AliMeeting 2–4, MLC 2.

## 3. A fast "who spoke when" plus a speech model told whom to write

This keeps the parts separate but makes each one live.

| Part | What it is | Accuracy (test) | Delay | Cost | Languages | Licence |
|---|---|---|---|---|---|---|
| **Nemotron 3 Diarization** (NVIDIA, Sep 2026) | Streaming who-spoke-when, up to **8 speakers**, remembers earlier speakers in a cache | DER at 1.04 s delay: NOTSOFAR one channel **12.77%** vs 31.81% for the previous Streaming Sortformer; AMI one far mic 12.80% vs 21.73% ([Table 1](https://arxiv.org/html/2611.12246)) | Choice of 0.32 s, 1.04 s or 30.4 s; 0.08 s possible but worse ([card](https://huggingface.co/nvidia/Nemotron-3-Diarization)) | 99M weights. 292× faster than real time at 0.32 s, 32 streams at once, on an RTX PRO 5000 ([Table 2](https://arxiv.org/html/2611.12246)) | Mostly English real data plus simulated audio in 21 languages ([§training](https://arxiv.org/html/2611.12246)) | OpenMDW-1.1, "ready for commercial or non-commercial use" ([card](https://huggingface.co/nvidia/Nemotron-3-Diarization)) |
| **DiCoW v3.3 / SE-DiCoW** (Brno, 2026) | Whisper large-v3-turbo told, frame by frame, when the chosen speaker talks; SE-DiCoW also picks that person's clearest stretch as a sample | With Nemotron 3 feeding it: tcpWER **19.0%** NOTSOFAR one channel, **17.1%** AMI one far mic ([Table 4](https://arxiv.org/html/2611.12246)). With DiariZen: 26.1% / 18.5% ([SE-DiCoW](https://arxiv.org/html/2601.19194v1)) | Works on 30 s windows; offline as published | Whisper-turbo size (~0.8B) **[inferred from base model]**; one pass per speaker | Built on multilingual Whisper but trained and tested only on English ([cards](https://huggingface.co/BUT-FIT/DiCoW_v3_3)) | DiCoW v3.3 CC-BY-4.0; SE-DiCoW Apache-2.0 ([HF](https://huggingface.co/BUT-FIT/SE_DiCoW)) |
| **Multitalker Parakeet Streaming 0.6B** (NVIDIA) | Streaming speech model; one copy per speaker, each told that speaker's activity by the streaming diarizer; no voice sample needed | cpWER AMI one far mic **37.44%**, AMI headsets 21.26% at 1.12 s ([card](https://huggingface.co/nvidia/multitalker-parakeet-streaming-0.6b-v1)) | 0.08–1.12 s settings | 600M per copy; cost grows with the number of speakers | English only evidenced | NVIDIA Open Model Licence |
| **DiariZen** (Brno) | Offline who-spoke-when, often the best open one | Used as the front of most MLC-SLM 2026 chains ([§5.2](https://arxiv.org/pdf/2609.27514)) | Offline | WavLM-large based | Language-independent in principle | **CC-BY-NC-4.0: no paid use** ([HF API](https://huggingface.co/BUT-FIT/diarizen-wavlm-large-s80-md)) |

Points worth knowing:

- **The diarizer is the lever.** Swapping only the diarizer in front of DiCoW moved NOTSOFAR tcpWER from 42.6% (old Streaming Sortformer) to 25.6% (DiariZen) to 19.0% (Nemotron 3) ([Table 4](https://arxiv.org/html/2611.12246)).
- **Nothing here is both live and multilingual end to end.** The live diarizer is cheap and licensed for paid use; the live speaker-conditioned recognizer is English-only; the multilingual one (DiCoW, on Whisper) is offline and English-trained. **[inferred]** Pairing a live diarizer with any multilingual streaming recognizer and splitting its words by diarizer turns is the realistic version, which loses the "write only this speaker" benefit during overlap.
- **8 speakers is a hard cap** for Nemotron 3 ([card](https://huggingface.co/nvidia/Nemotron-3-Diarization)); a table of 10 heard on one phone would exceed it **[inferred]**, though one phone rarely hears all 10 equally.

## 4. Pulling voices apart with several devices that do not share a clock

- **No live system was found.** The newest work is an enhancement front end: windowed cross-attention that lines up features from microphones with "unknown latency and clock drift" and beats the older TAC method ([2507.16104, 2025](https://arxiv.org/abs/2507.16104)). The abstract gives no numbers, no delay and no transcription result.
- **A test set exists for exactly the phones-on-a-table case:** LibriWASN, recorded with 5 single-channel smartphones and 4 arrays placed randomly on a table, clocks not synchronised ([LibriWASN, 2023](https://arxiv.org/abs/2308.10682)). It uses played-back read speech, not real conversation.
- **The 2022 Paderborn system** lines up unsynchronised arrays first, then separates, diarizes and transcribes, and is better than one array, in simulation ([2205.00944](https://arxiv.org/abs/2205.00944)). Offline.
- **Commercial services treat each channel as its own session.** AssemblyAI's live service says to open "a separate session for each channel" ([docs](https://www.assemblyai.com/docs/streaming/streaming-diarization-and-multichannel)). Azure retired its multichannel conversation transcription on 28 March 2025 and now offers live diarization on one channel only ([Microsoft Learn](https://learn.microsoft.com/da-dk/azure/ai-services/speech-service/how-to-use-meeting-transcription)).
- **Cross-talk reduction** (Wang, Kumar, Watanabe, IJCAI 2024) is the nearest research to "each person has their own mic, which also hears others": it estimates each wearer's own speech and filters it out of other mics ([2405.20402](https://arxiv.org/abs/2405.20402)). It needs close-talk mics on everyone and is offline.

**[inferred]** Separation that combines phones' audio is not ready for Voicewell: the best method in the competitions needs lined-up clocks and whole sessions, and the one neural method built for drifting clocks has no transcription result.

## 5. Knowing voices from the start (enrolment)

| System | What it takes | What is known about accuracy | Live? | Status |
|---|---|---|---|---|
| **Microsoft Teams Rooms** intelligent speakers | A voice profile made in advance; up to 10 people identified per room (another page says 20 invited) ([Learn](https://learn.microsoft.com/MicrosoftTeams/rooms/voice-recognition)) | Not published | Yes | Needs Teams Premium or Copilot; unenrolled people shown as "Speaker" |
| **Speechmatics** real-time | Run once with the person speaking, ask for their "speaker identifiers", pass them in later sessions ([docs](https://docs.speechmatics.com/speech-to-text/realtime/realtime-speaker-identification)) | Not published; no minimum sample length given | Yes | Paid cloud |
| **OpenAI gpt-4o-transcribe-diarize** | Up to **4** reference clips of 2–10 s ([guide](https://developers.openai.com/api/docs/guides/speech-to-text.md)) | Not published | No: "isn't supported in Realtime transcription sessions"; deprecated, shuts down 26 Feb 2027 | Paid cloud |
| **pyannoteAI Precision-2** | Voiceprint from up to 30 s of clean audio, €0.015 each ([reference](https://www.pyannote.ai/md/models)) | Vendor's own DER table only | Hosted | The open Community-1 model has no voiceprint feature |
| **Azure speaker recognition** | Was enrolment-based | — | — | **Retired 30 Sep 2025** ([Learn](https://learn.microsoft.com/en-us/azure/cognitive-services/speaker-recognition/home)) |
| **SpeakerLM** (Alibaba, AAAI 2026) | Register any number of known voices; also works with none or extras | Registered: saCER 15.57 on AliMeeting; adding up to 50 extra registered voices did not hurt ([§5](https://arxiv.org/html/2508.06372v3)) | No, 40–50 s clips | Mandarin only; ~7B; weights not stated |
| **SE-DiCoW "self-enrolment"** | No sample asked: finds the person's clearest stretch in the recording | Best gain on heavy 3-person overlap (Libri3Mix 35.6% vs 38.6%); tiny gain on real meetings (AMI 18.5% vs 18.6%) ([SE-DiCoW](https://arxiv.org/html/2601.19194v1)) | No | Apache-2.0 |

Points worth knowing:

- **Enrolment is what product teams ship for named speakers in a room**, and Microsoft Teams Rooms is the clearest case of a commercial in-room product doing it live. **No source found publishes how much enrolment improves live, far-field, many-speaker accuracy.** The one number that exists for a meeting room is still Project Denmark's (2019), already in `one-person-on-several-devices-in-published-systems.md`.
- **The move in 2025–2026 is away from asking for a sample.** NVIDIA's streaming multitalker model needs "no speaker embeddings or enrollment audio" ([card](https://huggingface.co/nvidia/multitalker-parakeet-streaming-0.6b-v1)); SE-DiCoW picks its own sample. **[inferred]** For Voicewell, enrolment's strongest use is naming people and matching one person across phones, not hearing words better.

## 6. One device hearing several people

Every model in §2 and §3 is built for exactly this: one microphone, several voices. What the evidence says:

- **Overlap is still the weak spot of one-model systems.** VibeVoice-ASR and its streaming version write overlapping speech one speaker after another and "tend to transcribe the dominant speaker" ([report](https://arxiv.org/html/2601.18184); [streaming §6](https://arxiv.org/pdf/2609.02812)). AssemblyAI: "simultaneous talkers are assigned to a single speaker" ([docs](https://www.assemblyai.com/docs/streaming/streaming-diarization-and-multichannel)).
- **Speaker-conditioned models handle overlap best.** SE-DiCoW reached 19.9% tcpWER on fully overlapped 3-speaker mixes given perfect who-spoke-when, against 49.1% for the first DiCoW ([SE-DiCoW](https://arxiv.org/html/2601.19194v1)). With real who-spoke-when it is 35.6%.
- **Live labels start shaky.** AssemblyAI marks turns under about 1 s as "PENDING" and warns the first 1–2 turns may be misassigned ([docs](https://www.assemblyai.com/docs/streaming/streaming-diarization-and-multichannel)). Azure shows "Unknown" until it decides ([Learn](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/get-started-stt-diarization)).

## 7. Audio-language models that transcribe with speakers

- **General audio-language models are weak at "who".** Gemini 3 Pro, fed 4-minute chunks, scored tcpWER 64.9% on AMI far mic against VibeVoice-ASR's 29.8%; Gemini 2.5 Pro 41.4% ([VibeVoice-ASR report](https://arxiv.org/html/2601.18184)). In SmartGlasses, Qwen3-Omni-30B was only an official baseline for the understanding task ([Gao et al. 2026](https://arxiv.org/abs/2608.12034)).
- **Specialised ones lead every 2026 benchmark found** (MOSS Transcribe Diarize, VibeVoice-ASR, §2), but all except VibeVoice-ASR-Streaming read the whole recording first.
- **Cost:** only VibeVoice-ASR-Streaming publishes a running cost (one stream, 7B, A100 80GB, about 10% of real time). An A100 80GB rents at $1.19/h on RunPod's community cloud, $2.09/h secure ([RunPod pricing](https://www.runpod.io/pricing), read 30 Nov 2026). **[inferred]** One 7B stream fits the $1–2/h budget; ten phones' streams on one card have not been measured, and the 1.5B model has no published speed.

## Approaches most worth a designer's attention

1. **One streaming model that writes words and speaker together** (VibeVoice-ASR-Streaming). Best published live "who said what": ~2 s to a credited word, multilingual including Korean, beats Azure and Google live. **Risks:** 8-minute session cap, 3.5 s before the first words, overlap written one after another, licence of the streaming weights to confirm, unmeasured cost for several phones at once.
2. **A fast live diarizer feeding a speech model** (Nemotron 3 Diarization + a multilingual streaming recognizer, or a speaker-conditioned one where English suffices). Cheapest and quickest (0.3–1 s), licensed for paid use, strongest measured diarizer. **Risks:** 8-speaker cap; no speaker-conditioned recognizer is both live and multilingual.
3. **Show live, then correct.** Published numbers favour revising: Google's final labels beat its first ones by 27–32 cpWER points, and the best whole-recording models (MOSS Transcribe Diarize 0.9B, Apache-2.0; VibeVoice-ASR, MIT) are far ahead of any live system. A second pass over the last minutes could replace live text with better text. **Risk:** shown words and names change.
4. **Enrolment at join, used to name people and match them across phones.** What Teams Rooms and Speechmatics ship. **Risk:** no published measure of the gain in far-field, many-speaker, live use; a sample of a few seconds per person, per OpenAI's 2–10 s limits.
5. **Treat each phone as its own stream, then combine afterwards** rather than combining audio. Every commercial live service found does it this way; combining audio needs lined-up clocks the phones do not have. The combining step is covered by `one-person-on-several-devices-in-published-systems.md`.

## What evidence is missing

- **No published live system takes several unsynchronised devices.** Every live result above is one microphone.
- **No streaming track in any competition**, so no shared numbers on delay or cost.
- **No real test with 6–10 people at a table on phones.** SmartGlasses' 6–8-person meetings (above 63% error) are the closest, on worn glasses, in Mandarin.
- **No measured gain from enrolment** in live, far-field, many-speaker use, in any language.
- **Languages beyond English and Chinese** are thin: VibeVoice-ASR-Streaming has nine conversational languages, but each is two-person phone calls (MLC-SLM), not tables.
- **GPU cost for many streams at once** is unpublished for every model except a one-stream A100 figure.
- **Licences to confirm before use:** VibeVoice-ASR-Streaming weights (paper silent), NVIDIA multitalker Parakeet (NVIDIA's own licence).

## Sources

- *Summary of the NOTSOFAR-1 Challenge: Highlights and Learnings.* Microsoft, 2025. https://arxiv.org/html/2501.17304v2
- Cornell et al. *Recent Trends in Distant Conversational Speech Recognition: A Review of CHiME-7 and 8 DASR Challenges.* 2025. https://arxiv.org/abs/2507.18161
- *Summary on the Multilingual Conversational Speech Language Model Challenge.* 2025. https://arxiv.org/html/2509.13785v1
- *The Second MLC-SLM Challenge: Multilingual Conversational Speech Diarization, Recognition, and Understanding.* 2026. https://arxiv.org/pdf/2609.27514
- Gao et al. *The SLT 2026 SmartGlasses Challenge.* 2026. https://arxiv.org/abs/2608.12034
- CHiME-9 MCoRec: https://arxiv.org/abs/2510.23276 ; USTC system https://arxiv.org/pdf/2603.01415 ; BUT system https://arxiv.org/abs/2604.27436
- Tu et al. *VibeVoice-ASR-Streaming Technical Report.* 2026. https://arxiv.org/pdf/2609.02812
- *VibeVoice-ASR Technical Report.* 2026. https://arxiv.org/html/2601.18184 ; card https://huggingface.co/microsoft/VibeVoice-ASR ; docs https://raw.githubusercontent.com/microsoft/VibeVoice/refs/heads/main/docs/vibevoice-asr.md
- MOSS Transcribe Diarize: card https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize ; report https://arxiv.org/pdf/2601.01554
- *Nemotron 3 Diarization.* 2026. https://arxiv.org/html/2611.12246 ; card https://huggingface.co/nvidia/Nemotron-3-Diarization
- Multitalker Parakeet Streaming 0.6B v1 card: https://huggingface.co/nvidia/multitalker-parakeet-streaming-0.6b-v1 ; self-speaker adaptation https://arxiv.org/abs/2506.22646
- Polok et al. *SE-DiCoW.* 2026. https://arxiv.org/html/2601.19194v1 ; cards https://huggingface.co/BUT-FIT/DiCoW_v3_3 , https://huggingface.co/BUT-FIT/SE_DiCoW ; DiCoW https://arxiv.org/abs/2501.00114
- DiariZen licence: https://huggingface.co/BUT-FIT/diarizen-wavlm-large-s80-md
- Kanda et al. *Streaming Speaker-Attributed ASR with Token-Level Speaker Embeddings.* 2022. https://arxiv.org/abs/2203.16685
- *SpeakerLM.* AAAI 2026. https://arxiv.org/html/2508.06372v3
- *Windowed cross-attention for time-asynchronous microphones.* 2025. https://arxiv.org/abs/2507.16104
- *LibriWASN.* 2023. https://arxiv.org/abs/2308.10682 ; Paderborn ad-hoc meeting system https://arxiv.org/abs/2205.00944
- Wang, Kumar, Watanabe. *Cross-Talk Reduction.* IJCAI 2024. https://arxiv.org/abs/2405.20402
- Product docs, read 30 November 2026: OpenAI speech to text https://developers.openai.com/api/docs/guides/speech-to-text.md ; Speechmatics real-time speaker identification https://docs.speechmatics.com/speech-to-text/realtime/realtime-speaker-identification ; AssemblyAI streaming diarization https://www.assemblyai.com/docs/streaming/streaming-diarization-and-multichannel ; Azure real-time diarization https://learn.microsoft.com/en-us/azure/ai-services/speech-service/get-started-stt-diarization ; Azure multichannel retirement https://learn.microsoft.com/da-dk/azure/ai-services/speech-service/how-to-use-meeting-transcription ; Azure speaker recognition retirement https://learn.microsoft.com/en-us/azure/cognitive-services/speaker-recognition/home ; Teams Rooms voice recognition https://learn.microsoft.com/MicrosoftTeams/rooms/voice-recognition ; pyannoteAI models https://www.pyannote.ai/md/models ; pyannote Community-1 https://huggingface.co/pyannote/speaker-diarization-community-1 ; Qwen3-ASR https://huggingface.co/Qwen/Qwen3-ASR-1.7B ; RunPod pricing https://www.runpod.io/pricing
