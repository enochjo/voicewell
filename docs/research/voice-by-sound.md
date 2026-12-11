# Telling by sound that two Phones' speakers are one person

**Conclusion: the Diarizer can't do it for free. It gives no voiceprint, only who-is-talking-when, and its speakers are one Phone's alone. A small separate voiceprint model can, at little cost: about 27 MB to download and a few percent more GPU work than the Diarizer already does. The catch is how it behaves, not its cost. It needs about 2 s or more of one person talking alone. It is several times less sure when one copy is far from the microphone, and the Overheard copy on another Phone always is. Recommended: WeSpeaker's ResNet34, copied into the app like the Diarizer's parts, added to timing rather than replacing it, and proven on the Bench before anything is built on it. The same voiceprints can later serve Remembered voices, as about 1 KB per voice, but only while the model stays pinned.**

Research for #108 on map #106, 29 November 2026. Sources are model cards, papers and code. Claims marked **[inferred]** are reasoning from those sources, not measured or stated by them.

## The Diarizer gives no voiceprint

- **What it outputs.** Nemotron 3 Diarization outputs, every 10 ms, how likely each of 8 speaker slots is to be talking: "a tensor of shape [T, 8]… each value is a per-speaker activity probability" ([model card](https://huggingface.co/nvidia/Nemotron-3-Diarization)). There is no output that says what a voice sounds like.
- **Its speakers belong to one stream.** Slots are "ordered by first arrival", and NVIDIA's own guide says "Labels are session-local and are not biometric identities" (`ASR_INTEGRATION_GUIDE.md` in the pinned revision `52a4326…`). Slot 2 on one Phone and slot 2 on another have nothing in common.
- **Its memory is sound, not voiceprints.** In the transformers code the app runs (`modeling_nemotron3_diarization.py`, `Nemotron3DiarizationSpeakerCache`), the "speaker cache" keeps a selection of each speaker's *input* frames: 80 ms stacks of the sound's spectrum, passed through one linear layer, before the encoder. It is a scrapbook of moments of each speaker. It is not a summary of a voice, and nothing trained it to match across microphones.
- **[inferred]** One could average the encoder's inner states over a speaker's turns, or feed one Phone's scrapbook into another Phone's stream and see if the Diarizer puts them in one slot. Neither is what the model was trained for. The Diarizer was trained on recordings where one person always sounds through one microphone, so a different microphone probably looks like a different person. Untested, not recommended.

## What a separate voiceprint model costs

A voiceprint model (a "speaker embedding" model) turns a stretch of one person's speech into a short list of numbers. Two lists that are close mean the same person, probably.

| Model | Size of download | Licence | Work per second of speech | Accuracy, close mic (VoxCeleb1-O EER) | Library it needs |
|---|---|---|---|---|---|
| **WeSpeaker ResNet34-LM** | 26.6 MB | CC BY 4.0 | about 4.6 GFLOPs | 0.82% | pyannote.audio, ONNX, or none if copied |
| CAM++ (3D-Speaker / WeSpeaker) | ~30 MB **[inferred]** | Apache 2.0 code, CC BY 4.0 weights via WeSpeaker | about 1.2 GFLOPs | 0.71% | as above |
| ReDimNet-B2 | not stated | MIT code; VoxCeleb weights | about 0.9 GFLOPs | 0.57% | torch.hub from GitHub |
| NVIDIA TitaNet-Large | 101.6 MB | CC BY 4.0 | not stated | 0.66% | NVIDIA NeMo |
| SpeechBrain ECAPA-TDNN | 83 MB | Apache 2.0 | about 1.1 GFLOPs (ECAPA C=512) | 0.80% | SpeechBrain |
| Microsoft WavLM-base-plus-sv | 404.5 MB | UniSpeech's own licence, not stated on the card | not stated; a 94M-parameter model **[inferred]** heavy | not stated | transformers, already installed |
| pyannote/embedding | 96.4 MB | MIT, gated | not stated | not stated | pyannote.audio |
| **The Diarizer itself, for comparison** | 397 MB | OpenMDW 1.1 | **131 GFLOPs per Phone second** (counted) | — | — |

Sources: sizes and licences from the Hugging Face API for each repo; compute and EERs from the [ReDimNet paper](https://arxiv.org/abs/2407.18223), which counts "GMACs… on 2-s long segments" (halved here per second, doubled from MACs to FLOPs); [TitaNet card](https://huggingface.co/nvidia/speakerverification_en_titanet_large); [SpeechBrain card](https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb); [3D-Speaker](https://github.com/modelscope/3D-Speaker); [WeSpeaker pretrained models](https://github.com/wenet-e2e/wespeaker/blob/master/docs/pretrained.md). EER is the share of wrong answers at the setting where wrongly merging and wrongly splitting are equally common. No newer NVIDIA voiceprint model was found; TitaNet-Large (2022) is still NVIDIA's.

**The Diarizer's 131 GFLOPs** was counted on the Mac with PyTorch's operation counter, at the pinned revision in `low_latency` mode once its memory is full, by a throwaway script that is not kept. Every 0.72 s step re-reads about 500 remembered frames to score 9 new ones. Offline mode, which the app doesn't use, would be 5.5.

### GPU time

**[inferred]** Even making a voiceprint of every second of every Phone would be under 4% of the Diarizer's arithmetic, depending on the model. The app needs far less: one voiceprint per Diarizer speaker, refreshed every few seconds while they talk. Today's whole hearing costs 0.063 GPU seconds per Phone second on the RTX 2000 Ada (`a-full-table-on-the-smallest-card.md`). The extra would likely be under 0.005, too small to change how many Phones a Card holds. Small networks use a GPU less efficiently than the Diarizer's big matrix sums, so this should be measured on one Bench rental before deciding.

### Start time (ADR 130)

**[inferred]** The download is the small part: 27 MB beside the Diarizer's 397 MB adds well under a second. The library is the big part. TitaNet needs NVIDIA NeMo, and SpeechBrain and pyannote are libraries of their own, each a new install at every start. WeSpeaker's ResNet34 is a plain PyTorch network a few hundred lines long. It can be copied into the app and loaded from its weights file, as the app already copies parts of the Diarizer (ADR 120), so no new library is installed. That is the main reason to prefer it over TitaNet.

### Licence for paid use

All the leading candidates allow paid use. WeSpeaker's VoxCeleb models are CC BY 4.0, "since it is used as licence of the VoxCeleb dataset": paid use is allowed if the app credits the source. TitaNet is also CC BY 4.0. SpeechBrain's ECAPA is Apache 2.0. WavLM's terms are not stated on its card. pyannote/embedding needs accepting its terms on Hugging Face.

## How much speech it needs

- NeMo's own diarizer makes voiceprints from 1.5 s windows ([NeMo configs](https://docs.nvidia.com/nemo-framework/user-guide/latest/nemotoolkit/asr/speaker_diarization/configs.html)), the "about 1.5 s" ADR 167 noted.
- Errors rise quickly below about 3 s. A strong recent model, ERes2NetV2, goes from 0.61% wrong on whole recordings to 0.98% on 3 s and 1.48% on 2 s ([arXiv 2406.02167](https://arxiv.org/abs/2406.02167)). A standard ECAPA model is wrong about 18% of the time on 1 s, against 2.4% on 3 s (baseline in [arXiv 2609.25007](https://arxiv.org/abs/2609.25007)).
- **[inferred]** So a voiceprint is worth trusting once a Diarizer speaker has said about 2–3 s alone, not overlapping anyone. A 1–2 s reply can't be linked by sound. It has to be linked by timing, as today, or wait.

## Different microphones and distances

This is the weak point, and it is exactly the app's case. The Overheard copy of a person is always the far, quiet, echoing one.

- The benchmarks above are mostly close, clean speech. On VOiCES, recorded from a distance in real rooms, the same models are wrong 3–6% of the time (CAM++ 6.30%, ECAPA 5.31%, ResNet293 5.14%, ReDimNet-B6 3.19%), against 0.4–1.7% close up ([ReDimNet paper](https://arxiv.org/abs/2407.18223), Table 5).
- The far-field challenge literature names the gap between microphones and distances as the main open problem ([FFSVC 2020 system](https://arxiv.org/abs/2008.03521)).
- The TitaNet card warns the model may need fine-tuning "if your domain of data differs" from its training data.
- **[inferred]** Comparing two Phones' copies of one person is a near-versus-far comparison every time, so expect error rates nearer the 5% end than the 1% end. The threshold for "same person" has to be set on the Bench's own Test clips, not taken from a model card. Used alone, sound would merge or split some people wrongly. Used with timing, sound can confirm a link timing suggests, or veto one where the voices clearly differ.

## Reuse for Remembered voices (milestone 7)

- **Yes, the same voiceprints fit.** A voiceprint model is built for recognising one person across separate recordings. That is what its benchmarks measure.
- **Storing them is small.** **[inferred]** One voiceprint is 256 numbers for WeSpeaker ResNet34, about 1 KB. A Remembered voice would keep an average of its best close-mic voiceprints, a few KB per person on the Home shelf.
- **The model must stay pinned.** **[inferred]** Voiceprints from two different models, or two versions of one, can't be compared. Changing the model later would make every Group's Remembered voices unrecognisable until each person is heard again. That makes the choice of model a long-lived one, worth getting right before milestone 7.
- **Across sessions is harder than within one.** **[inferred]** A later session brings a new room, new Phones and a new day's voice. A Remembered voice should be built from the Phone that heard each person best.
- A stored voiceprint of a named person is biometric data under data-protection law. Milestone 7 should note this. The glossary already says joining a session is agreeing to be remembered.

## Recommendation

1. **Don't use the Diarizer for this.** It has nothing to give.
2. **If the map chooses comparing by sound, use WeSpeaker ResNet34-LM** (`pyannote/wespeaker-voxceleb-resnet34-LM`, 26.6 MB, CC BY 4.0), copied into the app as plain PyTorch, run in the Shared trip beside the Diarizer. It is widely used (pyannote's own diarization uses it), small, cheap, allowed for paid use, and needs no new library. CAM++ or ReDimNet-B2 are cheaper and score a little better on paper. If ResNet34 falls short on the Bench, try them next.
3. **Use sound only with timing, never alone.** Link by sound only once each speaker has said about 2–3 s alone, and let it confirm or refuse what timing suggests.
4. **Prove it on the Bench first**, with the threshold set on the Test clips and one rental to measure the extra GPU time. It is a new model, so adding it means one remake of the Recorded hearings.
