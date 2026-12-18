# How others decide who said what, and what it means for Voicewell

**Conclusion: five independent sources agree on the rule our app breaks most. Short speech must never start or reshape a person; it is attached to someone afterwards. Nobody drops a word for lacking a turn. Once a neural Diarizer marks turns, the "people keep talking" belief adds nothing, and the closest published system to ours links each window's local speakers into people by voiceprints pooled over long speech. Short look-ahead buys little; re-sorting over the whole session is what fixes people mixed up with each other. When devices are combined, each stretch of time should come from the device that hears it best, not from equal votes on finished labels. These findings, with our own measurement in [What trusting each Phone's Local speakers would change](trusting-each-phones-local-speakers.md), led to ADR 184.**

Read on 18 December 2026, for spec work after PR 1016 showed that tuning the speaker scorer's inputs moves little. 29 papers and one vendor's pages, each read in full unless its note says otherwise. Each has its own note in [papers/](papers/), with its PDF beside it.

## Why we looked

On the 10 Clips, one Speaker shows as a median of 8 Voices, and 91% of the extra Voices start from a Turn under 1 s (research note on the PR 1016 branch, `which-turns-start-extra-voices.md`). 5–10% of words said are never shown. The question was what others do instead of deciding each Turn's Voice once, from its own voiceprint, against a Clustering threshold.

## What others found, by theme

### Giving each word its speaker

- The standard rule gives each word the speaker whose turn overlaps it most, and a word with no overlap the nearest turn. Nobody read drops it: [DiarizationLM](papers/diarizationlm-wang-2024.md), [WEEND](papers/weend-word-level-diarization-huang-2023.md), [lexical correction](papers/lexical-speaker-error-correction-paturi-2023.md), and [identity refinement](papers/llm-identity-refinement-chen-2025.md), which re-transcribes orphan words and keeps them.
- Scoring each word against known voices, with context, beats time-matching by about 11% relative; dropping turns under 0.5 s helped, because short turns pulled in other people's words: [SA-ASR comparison](papers/sa-asr-comparison-yu-2022.md).
- A second pass that rereads words with their labels cut wrong-speaker words by 15–30% (small model) and 45–55% (fine-tuned LLM), on 2-person calls, offline; an untuned LLM made things worse: [lexical correction](papers/lexical-speaker-error-correction-paturi-2023.md), [DiarizationLM](papers/diarizationlm-wang-2024.md).
- Building speakers into the speech model works but means replacing it: [Sortformer](papers/sortformer-park-2024.md), [self-speaker adaptation](papers/self-speaker-adaptation-wang-2025.md). One end-to-end word labeller fell apart past 2 minutes and 3 speakers: [WEEND](papers/weend-word-level-diarization-huang-2023.md).

### The "people keep talking" belief and how many people there are

- The sticky belief was decisive with no turn-marker in front ([sticky HDP-HMM](papers/sticky-hdp-hmm-fox-2011.md)), but learned itself to zero once voiceprints come from turns ([discriminative VBx](papers/discriminative-vbx-klement-2023.md)), and the closest system to ours sets it to zero ([VBx for neural diarization](papers/vbx-for-neural-diarization-palka-2025.md)).
- The "how many people" penalty is a threshold in disguise: its best value moved tenfold between datasets ([VBx](papers/vbx-landini-2021.md)). But one setting served 8 datasets once short speech was kept out of clustering, and dials can be learned from labelled data about as well as tuned by hand.
- The closest system to ours (a neural diarizer's local speakers, WeSpeaker ResNet34 voiceprints) saw our failure exactly: short segments formed a spurious person. Keeping segments under 1.6–2 s out of clustering, assigning them afterwards, and never letting two local speakers in one window become one person, took macro-averaged DER from 14.5% to 13.0% and halved the speaker-count error (0.78 to 0.38) over 8 datasets. The one-to-one rule without the filter made things worse.
- Block-wise re-sorting runs well within real time: [online VBx](papers/online-vbx-core-samples-yue-2022.md).

### Labelling live, and changing labels afterwards

- Waiting longer barely helps: 0.5 s to 5 s of look-ahead gained 1–4.5 points ([diart](papers/diart-coria-2021.md), [BEARING](papers/bearing-lobandi-2026.md)), and a 3 s revision horizon already got most of the gain ([eDIAR](papers/ediar-jung-2026.md)).
- Re-sorting the whole session is what fixes confusion: it removed 3–14 times more committed errors than a 5 s horizon, and later evidence broke only 3–5% of correct labels ([BEARING](papers/bearing-lobandi-2026.md)). A 90 s window was nearly as good as 180 s ([eDIAR](papers/ediar-jung-2026.md)).
- Our Diarizer keeps up to 8 people in fixed slots, by first arrival, through a speaker cache ([Streaming Sortformer](papers/streaming-sortformer-medennikov-2025.md), [Nemotron 3 Diarization](papers/nemotron-3-diarization-medennikov-2026.md)). eDIAR trusts those slots and steps in only past 8 people.
- Short speech is held back from making or shaping a person in three live systems: AssemblyAI labels turns under about 1 s "PENDING" ([AssemblyAI](papers/assemblyai-speakerrevision.md)), diart doesn't update a voice from short turns, eDIAR needs 2 s to split a slot.
- No source measured how often labels visibly change or how readers take it. AssemblyAI removed its revision feature saying only that its new live labels were better than the old revised ones.

### Several devices, and how people talk

- Combining devices into one transcript (Microsoft's design for phones and laptops in a room) mainly cut speaker mix-ups, from 1.8% to 1.0%, and helped more with more devices; but two devices of very different quality can be worse than the better one alone ([virtual microphone arrays](papers/virtual-microphone-arrays-yoshioka-2019.md)).
- Labelling each device separately and matching labels afterwards was at best as good as the best device, and across arrays sometimes worse; choosing which device to trust per stretch of time did better ([DOVER](papers/dover-stolcke-2019.md), [DOVER-Lap](papers/dover-lap-raj-2020.md), [CHiME-7/8 review](papers/chime-7-8-review-cornell-2025.md)). Miscounting people is the failure that spreads.
- Known voiceprints anchor identity well ([online audio-visual transcription](papers/online-av-meeting-transcription-yoshioka-2019.md), [NOTSOFAR-1](papers/notsofar-1-summary-abramovski-2025.md)).
- People: one speaker alone about 77% of the time, a gap of about 200 ms between speakers, overlaps short (median about 0.2 s) and 4–17% of words, about a fifth of turns backchannels, and about a quarter of interruptions mid-stretch ([Levinson and Torreira](papers/turn-taking-timing-levinson-2015.md), [Shriberg et al.](papers/meeting-overlap-shriberg-2001.md), [Dielmann and Renals](papers/ami-dialogue-acts-dielmann-2007.md), [Stolcke et al.](papers/dialogue-act-modeling-stolcke-2000.md)).

## How it led to our decisions

| Finding | Decision in ADR 184 |
|---|---|
| Short speech forms false people; build people from long speech only | A new person only when a new Local speaker sounds like no one known; short speech rides on its Local speaker |
| Our Diarizer keeps people in slots by first arrival, and on our Clips the slots never drifted | Each Phone's Local speakers are trusted, with pooled voiceprints as a check |
| Nobody drops a word | Every heard word goes to the likeliest Local speaker |
| Sticky belief adds nothing after a neural Diarizer | Left out |
| Look-ahead saturates; whole-session re-sorting fixes confusion | No fixed window: names change whenever the evidence does, counted by a Metric |
| Equal votes across uneven devices can hurt | Each moment's words come from the clearest Phone |
| Rereading words helps only when fine-tuned, on 2-person calls | Parked |
| Revision's effect on readers is unmeasured anywhere | A Metric counts visible name changes |
