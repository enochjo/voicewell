# Changing text and speaker labels a reader has already seen

Research done on 2026-11-30 from vendor documentation, help centres, engineering blogs and papers. The question: when live transcription, captioning and translation products change words or speaker labels that a reader has already seen, how do they handle it, and what does published research say readers put up with? Anything a source does not say directly is marked **[inferred]**. "Not documented" means I found no first-party statement either way.

A few words used below:

- **Draft text** (vendors call it partial, interim, volatile or "Recognizing" results): the recogniser's first guess, shown at once and possibly rewritten.
- **Final text** (final, finalized, "Recognized"): text the recogniser promises not to change again.
- **Flicker** or **erasure**: words a reader saw being taken back and replaced.
- **Speaker label**: the "Speaker 1" or name shown beside the words.

## The short answer

1. Every live product that shows words as they are spoken shows draft text and rewrites the last few words as more audio arrives. The vendors that let you tune this (Amazon, Microsoft Azure, Google Cloud, Apple) all describe it as a trade between speed and fewer rewrites.
2. The usual fix is to rewrite only the tail and freeze everything before it. Google Translate's live translation cut rewrites by about 95% this way at no measured cost in delay.
3. Speaker labels split two ways. Meeting apps where each person has their own microphone (Teams, Zoom, Meet, Webex, Granola) name speakers by whose microphone it was, so there is nothing to reassign. Where several people share one microphone, labels are guessed from the voice, and those guesses do change: during the meeting (Google Recorder, Azure, AssemblyAI, ElevenLabs, Google Cloud), after it (Otter, YouTube), or by hand (Teams Rooms, Webex, Fireflies, Granola).
4. Research finds readers dislike flicker: it is linked to distraction, fatigue and lower comfort. One small study found it hardly affects how much they understand, and readers who know the spoken language would rather have faster text that changes than slower text that doesn't. A large 2026 study found delay itself clearly hurts.
5. The standard measure of "how much shown text changed" is **normalized erasure** (Google, 2019–2020): words taken back per word in the final text. An ASR version (unstable partial word ratio) also exists. I found no agreed standard for speaker-label churn; one 2026 paper reports how long labels take to settle and what share of words get relabeled.

## 1. What the products do

### Google Translate, live translated transcription (the "Transcribe" feature)

- **Words rewritten?** Yes, by design. Google's research blog says the first version made "multiple real-time revisions, which can be distracting", and the end of a translation "tends to flicker" because it depends on words not yet spoken. [1]
- **What changed:** an update hides the last few words until the sentence is finished ("masking") and nudges each new translation toward what the reader already saw ("biasing"). On Google's TED-talk test, rewrites fell from 2.1 erased words per final word to 0.1. Translation quality barely moved (BLEU 20.4 to 20.2) and delay stayed at 4.1 seconds. [1]
- **Speaker labels:** not documented.
- **Time to settle:** stable words lagged the speaker by about 4.1 seconds in Google's test. [1][2]
- The conversation and interpreter modes in Translate and Assistant have help pages, but those pages say nothing about rewriting. [3]

### Google Live Transcribe (Android)

- **Words rewritten?** Yes. Google's 2019 blog captions an image "White is fresh text awaiting context before finalizing." [4]
- **Showing confidence:** Google tried colouring words by how sure the recogniser was and dropped it. Its user research found such signals "distracting to the user without providing conversational value", and "a transcript is easiest to read when it is not layered with these signals." [4]
- **Speaker labels:** the 2019 blog lists speaker separation only as possible future work. The current help page covers history (kept 3 days) and copying, but not speaker labels. [4][5]
- Google's CHI 2023 caption-stability paper is described under research below. One team page says the work went into Live Transcribe, but Google's own blog does not say it shipped. [6] **[inferred]** Treat it as research, not a confirmed product behaviour.

### Google Live Caption (Android, on-device)

- **Words rewritten?** Yes: "speech recognition results are rapidly updated a few times per second." Punctuation is recalculated only for the tail of the newest sentence, and kept as is if the next update leaves that text unchanged. [7]
- **Speaker labels:** none documented. [8]

### Google Recorder (Pixel), live speaker labels

- **Speaker labels reassigned live?** Yes, and Google says so openly: as more audio comes in the model "may occasionally make corrections to previously predicted low-confidence speaker labels", and the app "automatically updates the speaker labels on the screen during recording." Users can rename "Speaker 2" to a real name afterwards. [9]
- This is the clearest first-party example of a product relabeling speakers a reader has already seen.

### Google Meet captions

- **Words rewritten?** Not documented. The help page says you can scroll back through earlier captions, but only for the parts while you had captions on. [10]
- **Speaker labels:** Meet knows who is talking from each participant's own connection. Granola, which reads Meet's speaker signal, says labels go missing when Meet shows no clear active speaker or when several people share one meeting-room device. [11] **[inferred]** So remote speakers' labels are fixed by whose microphone it was, and there is nothing to reassign.

### Google Cloud Speech-to-Text (the service behind many products)

- **Words rewritten?** Yes. Draft results carry a `stability` score, "an estimate of the likelihood that the recognizer will not change its guess about this interim result", and `is_final=false` means "an interim result that may change." [12]
- **Speaker labels:** "Each result includes the words from the previous result", and the final result holds the complete, labelled list. [13]
- **Time to settle, measured by outsiders:** a September 2026 research report (the VibeVoice team) ran Google Cloud's streaming recogniser on meeting recordings. Text settled after about 1.5 seconds, but a word's speaker label kept changing for another 16.5–31.3 seconds (median per recording). Between 42.6% and 67.9% of words had their label changed at least once after it was first shown. Using the final labels instead of the first ones cut the speaker-aware error rate (cpWER) by 27–32 points, so the late changes are real corrections, not noise. [14]

### Apple Live Captions (iPhone, Mac, FaceTime)

- **Words rewritten?** Not documented for Live Captions itself. Apple's help pages say only that accuracy "may vary and should not be relied upon in high-risk or emergency situations." [15]
- **Apple's speech framework** (which powers Notes, Voice Memos and Journal; Apple doesn't say whether Live Captions uses it) separates "volatile results", fast rough guesses that get replaced, from "finalized results", after which "the transcriber won't deliver any more results for this range of audio." Draft text is off by default. Apple's sample app shows draft text at lower opacity (purple at 40%) and replaces it when the final text arrives. [16]
- **Speaker labels:** not documented for FaceTime Live Captions. [15]

### Microsoft Teams live captions and transcript

- **Words rewritten?** The Teams help page doesn't say. [17] The Azure speech service that Teams' translated captions run on [17] sends draft "Recognizing" text and final "Recognized" text. Microsoft says the new draft "isn't guaranteed to be the same as the previous result" and that changing drafts "can be perceived as 'flickering'." Developers can set a threshold: how many times a word must be heard before it is shown. A higher threshold means fewer rewrites but more delay. [18] **[inferred]** Teams probably uses its own setting of the same kind; Microsoft doesn't publish it.
- **Speaker labels, remote people:** Teams names each person beside the captions from their own audio, and people can choose not to be named. [17][19]
- **Speaker labels, people sharing a room device:** voices are recognised from voice profiles. Without a profile, a person shows as "Speaker 1,2 (Room name)". During the meeting a misrecognised person can be reassigned. After the meeting each person can claim only their own lines, choosing "Just this one" or "Update all", and "The transcript will be updated accordingly." [20]
- **Captions are not kept:** "Teams doesn't save captions"; the separate transcript is what's kept. [17]
- **Azure's live speaker labels:** draft results may show "Speaker ID=Unknown" until the speaker is identified, then Guest-1, Guest-2. In Microsoft's own sample output a line's label changes from Unknown to a guest number as it grows. [21] The 2026 report measured about 8.2 seconds for Azure's speaker-labelled text to settle. [14]

### Zoom captions

- **Words rewritten?** Not documented. Zoom's help pages say automated and translated captions are generated "in real time" and may not be accurate. [22]
- **Speaker labels:** names come from participants' accounts. Universities' guides describe the full-transcript side panel showing name and time, and say speaker names can be edited in a cloud recording's transcript afterwards. [23] **[inferred]** As in Teams, remote speakers need no voice guessing.
- A DeepL-commissioned study (by the industry publisher Slator) of translated captions in five products found Teams' and Zoom's captions rewrote much more than DeepL's: DeepL had 37.6% less "churn" than Teams and 54.7% less than Zoom. This is a vendor-sponsored result. [24]

### YouTube live automatic captions

- **Words rewritten?** Not documented for during the stream. Live automatic captions are offered only for "normal latency" streams, not low or ultra-low latency ones. [25] **[inferred]** The stream's built-in delay gives the captions time to settle before viewers see the video.
- **After the stream:** live captions are thrown away and new ones made from the recording, which "may be different from the ones that appeared during the live stream." [25] So YouTube replaces the whole live caption track after the fact rather than editing it in place.

### Otter.ai

- **Speaker labels:** per Otter's help centre (as quoted in search results, since the page refused direct reading), "Speaker identification processing begins after the recording has stopped or a file has finished importing." [26] **[inferred]** So named speakers mostly appear, or change, after the meeting rather than live.
- Tagging one "Speaker #" names every paragraph with that number at once, and teaches Otter the voice for later meetings. [26]
- **Words rewritten live?** Not documented.

### Fireflies.ai

- Shows a live transcript with speaker labels during the meeting when its bot joins (names come from the video-call platform). [27]
- After the meeting the owner can rename one line or "Apply to all 'Speaker X'". Summaries are rebuilt only if the user presses Regenerate. [28] Automatic relabeling: not documented.

### Granola

- Names speakers only while transcribing, from the meeting platform's names and active-speaker signal; it does not add names to older transcripts. Without that it uses just "Me" and "Them". When several people share one device, "Granola cannot distinguish the individuals." Users fix wrong names by hand. [11][29] Automatic relabeling: not documented.

### Webex (for comparison)

- When several people share one room device, Webex labels them "Speaker 1", "Speaker 2". A host can rename a label mid-meeting, and the change is "reflected across the live captions and transcript for that speaker". [30] **[inferred]** That includes captions already shown, though the page doesn't say so outright.

### Speech services that admit live speaker labels change

- **AssemblyAI:** "Speaker accuracy improves over the course of a session"; very short turns are labelled `PENDING`. [31] Its "SpeakerRevision" feature, which sent corrected labels at the end of a stream (about 400 ms extra), was withdrawn on 17 November 2026. [32]
- **ElevenLabs:** "Speaker labels can change as more audio arrives", and later `speakers_merged` events "can revise earlier labels". This is a vendor openly merging two speakers it had shown as different. [33]
- **Amazon Transcribe:** with "partial-result stabilization" on, "only the last few words from the partial results can change." Each word is flagged `Stable` true or false, and stable words "won't change." Three levels (low, medium, high) trade accuracy for speed. Amazon suggests showing unstable words in italics, and says that captions changing slightly beat "periodic text bursts." [34]

### Summary table

| Product | Shown words rewritten? | Shown speaker labels changed? | Settling time |
|---|---|---|---|
| Google Translate live translation | Yes, tail only after 2021 fix | Not documented | about 4 s [1] |
| Google Live Transcribe | Yes ("fresh text awaiting context") | No speaker labels documented | Not documented |
| Google Live Caption | Yes, several times a second | No speaker labels | Not documented |
| Google Recorder | Yes [inferred] | Yes, live, automatically [9] | Not documented |
| Google Meet | Not documented | No: by participant [inferred] | Not documented |
| Google Cloud STT | Yes | Yes, live | text about 1.5 s, labels 16–31 s more [14] |
| Apple Live Captions | Not documented (framework: yes, if switched on) | Not documented | Not documented |
| Microsoft Teams | Not documented (Azure: yes) | Remote: no. Room: by voice profile, fixed by hand after | Azure labels about 8 s [14] |
| Zoom | Not documented | Remote: no. Edited by hand after | Not documented |
| YouTube live | Not documented | Not applicable | Whole track replaced after stream [25] |
| Otter | Not documented | Yes, mostly after the recording stops | after the meeting [26] |
| Fireflies, Granola | Not documented | By hand | Not applicable |

## 2. What research says readers put up with

- **Re-translation papers, Google, 2019–2020.** Arivazhagan et al. put it plainly: "frequent revisions would produce a visible flickering effect that can be irritating and distracting to users", and "If the revision rate is very high, having low latency is pointless." [2] In "Re-translation versus Streaming for Simultaneous Translation" (2020), they define a low-revision system as one with normalized erasure below 0.2, meaning "less than 1 token to be revised for every 5 tokens", and find re-translation at that level "as good or better than" systems that never revise. [35] The papers set these thresholds; they did not test them on readers.
- **Google CHI 2023, "Modeling and Improving Text Stability in Live Captions" (Liu et al.).** 123 crowd participants watched 20 YouTube clips captioned four ways: raw, thresholded on confidence (0.85), stabilised, and stabilised with smooth animation. The flicker measure was moderately correlated with worse ratings: distraction 0.33, fatigue 0.36, ease of reading −0.31, comfort −0.29 (all p < 0.001). Stabilised captions with smooth animation were rated significantly better on five of six statements. The method changes text already on screen only if the change keeps the line layout ("users preferred stability over accuracy for displayed text"), and rewrites a sentence only if its meaning really changed. Delay was not measured. [6]
- **Javorský, Macháček and Bojar, 2022 (Charles University).** In a pilot with 14 viewers of German talks with Czech re-translated subtitles, "the subtitling layout or flicker have a little effect on comprehension", much less than translation quality and the viewer's own skill. The results were "statistically insignificant." [36] The WMT 2022 version reports "significant evidence" that users who know the source language well "prefer low latency over fewer re-translations." [37]
- **Shangguan et al., Interspeech 2020 (Google), on-device speech recognition.** Rewrites "cause flicker on the speech user interface" and "increase the cognitive load of the users ... resulting in frustration." Holding draft text a little longer helps "but only up to a point before the partial emissions delays become perceptible." Sending updates every 200 ms instead of every 50 ms cut rewritten words by about 70% (UPWR 0.14 to 0.04) for about 75 ms more average delay. [38]
- **Yao and Haddow, AMTA 2020.** Re-translation "can result in annoying 'flicker'". A mask whose length adapts improves the trade between delay and flicker over a fixed one. [39]
- **Delay hurts too: Thompson et al., ASSETS 2026 (Gallaudet University).** 216 deaf and hard-of-hearing viewers rated live TV captions. "Caption latencies significantly impact the viewer experience, especially typical 7–12-second TV delays", and error-rate measures predicted viewers' ratings far less well for automatic captions than for TV captions. [40] **[inferred]** Waiting several seconds to avoid every rewrite has a real cost too.
- **Showing uncertainty:** Google found confidence colouring distracting in Live Transcribe [4]. Amazon suggests italics for words that may still change [34], and Apple's sample app fades draft text [16]. I found no published reader study comparing these styles.
- **Speaker-label corrections:** I found no user study of readers seeing a speaker label change after it was shown. Studies with deaf and hard-of-hearing viewers found that which way of marking the speaker they prefer depends on how many people are on screen [41]; secondary summaries add that following who is talking is hardest when people interrupt each other, which I did not confirm in the paper itself. **[inferred]** Nobody has measured how readers react to relabeling.

## 3. Measures a benchmark could report beside word error rate

- **Normalized erasure (NE)**, the most widely used. For each update, count the words deleted from the end of the previous text to make the new one ("erasure"). Add these up over the whole talk and divide by the number of words in the final text: `E(i) = |previous| − |longest common start of previous and new|`, `NE = (sum of E) / final length`. 0 means nothing shown was ever taken back; 1.0 means on average one shown word erased per final word. Reference points: unstabilised Google Translate 2.1, stabilised 0.1; "low revision" below 0.2; "moderate" 1.0 or less. [2][35][1]
- **Unstable partial word ratio (UPWR)** and **unstable partial segment ratio (UPSR)**, the ASR versions from Shangguan et al.: unstable draft words divided by final words, and revised segments per utterance. Reported values range 0.04–0.16 UPWR. [38]
- **Lag or "finalization time"**: how long after a word is spoken it stops changing. Reported with erasure, since stability can always be bought with delay. [2]
- **Flicker by screen luminance** (Google CHI 2023): measures visual change between video frames of the rendered captions, so it captures layout jumps too. [6] It needs rendered video, so it is harder to run in a benchmark **[inferred]**.
- **Speaker labels:** no agreed standard. The 2026 VibeVoice report gives two useful figures: how long until a word's speaker label settles (a word-weighted average), and the share of words relabeled at least once after first shown. It also scores the first-shown labels and the final labels separately with cpWER. [14] **[inferred]** The same erasure idea could count shown words whose label later changed, divided by final words, but I found no source that defines this.

## 4. What this suggests for Voicewell [inferred]

All of this section is inference, not something any source says about Voicewell.

- Readers put up with a changing tail of a line far more easily than with changes higher up. Industry practice is to freeze text after a short window (about 1.5–4 s) and change only the tail.
- Per-phone audio is Voicewell's version of Teams' and Zoom's per-participant microphones. When one person is on one phone, the phone could make speaker labels nearly free of changes. The trouble is the shared-device case, where every product either relabels (Google, Azure, AssemblyAI, ElevenLabs), waits until after the meeting (Otter, YouTube), or asks a human (Teams Rooms, Webex, Fireflies).
- The Bench could report normalized erasure for text, and for speaker labels the share of shown words relabeled plus time to settle, next to its error rates. The first two have published reference values to compare against.

## Sources

1. Arivazhagan and Cherry, "Stabilizing Live Speech Translation in Google Translate", Google Research blog, 26 Jan 2021. https://research.google/blog/stabilizing-live-speech-translation-in-google-translate/
2. Arivazhagan et al., "Re-Translation Strategies For Long Form, Simultaneous, Spoken Language Translation", ICASSP 2020. https://arxiv.org/abs/1912.03393
3. Google Translate Help, "Translate a bilingual conversation". https://support.google.com/translate/answer/6142474
4. "Real-time Continuous Transcription with Live Transcribe", Google Research blog, 2019. https://research.google/blog/real-time-continuous-transcription-with-live-transcribe/
5. Google Accessibility Help, Live Transcribe. https://support.google.com/accessibility/android/answer/9158064
6. Liu et al., "Modeling and Improving Text Stability in Live Captions", CHI EA 2023; Google Research blog, Aug 2023. https://research.google/blog/modeling-and-improving-text-stability-in-live-captions/ and https://research.google/pubs/modeling-and-improving-text-stability-in-live-captions/
7. "On-Device Captioning with Live Caption", Google Research blog, 2019. https://research.google/blog/on-device-captioning-with-live-caption/
8. Google Accessibility Help, Live Caption. https://support.google.com/accessibility/android/answer/9350862
9. "Who said what? Recorder's on-device solution for labeling speakers", Google Research blog, Dec 2022. https://research.google/blog/who-said-what-recorders-on-device-solution-for-labeling-speakers/
10. Google Meet Help, "Use live captions in Google Meet". https://support.google.com/meet/answer/15077804
11. Granola Help, speaker attribution for Google Meet. https://docs.granola.ai/help-center/taking-notes/speaker-attribution-google-meet
12. Google Cloud Speech-to-Text v1 RPC reference (StreamingRecognitionResult). https://docs.cloud.google.com/speech-to-text/docs/reference/rpc/google.cloud.speech.v1
13. Google Cloud, "Detect different speakers in an audio recording". https://docs.cloud.google.com/speech-to-text/docs/multiple-voices
14. Tu et al., "VibeVoice-ASR-Streaming Technical Report", arXiv 2609.02812, Sep 2026, section 4 and appendix B. https://arxiv.org/abs/2609.02812
15. Apple Support, "Turn on Live Captions in FaceTime on Mac". https://support.apple.com/guide/facetime/fctmcd23d9be/mac
16. Apple WWDC25 session 277, "Bring advanced speech-to-text to your app with SpeechAnalyzer". https://developer.apple.com/videos/play/wwdc2025/277/
17. Microsoft Support, "Use live captions in Microsoft Teams meetings". https://support.microsoft.com/en-US/teams/meetings/use-live-captions-in-microsoft-teams-meetings
18. Microsoft Learn, "Captioning with speech to text" (Azure Speech). https://learn.microsoft.com/en-us/azure/ai-services/speech-service/captioning-concepts
19. Microsoft Tech Community, "Live transcription with speaker attribution now available in Teams meetings", Mar 2021. https://techcommunity.microsoft.com/t5/microsoft-teams-blog/live-transcription-with-speaker-attribution-now-available-in/ba-p/2228817
20. Microsoft Support, "Use Microsoft Teams Rooms to identify in-room participants in a meeting transcription". https://support.microsoft.com/en-us/teams/calls-devices/use-microsoft-teams-intelligent-speakers-to-identify-in-room-participants-in-a-meeting-transcription
21. Microsoft Learn, "Real-time diarization quickstart". https://learn.microsoft.com/en-us/azure/ai-services/speech-service/get-started-stt-diarization
22. Zoom Support, "Enabling or disabling automated captions" and "Enabling and configuring translated captions". https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0058810 and https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0059081
23. University IT guides on Zoom captions (secondary). https://www.bu.edu/tech/services/cccs/collaboration/online/zoom/getting-started/automated-captions and https://teamdynamix.umich.edu/TDClient/30/Portal/KB/Article/13562/Zoom-Enable-View-and-Access-a-Meeting-Webinar-Transcript
24. DeepL blog on the Slator caption-churn study (vendor-commissioned). https://www.deepl.com/pt-BR/blog/deepl-voice-slator-caption-churn
25. YouTube Help, "Automatic captions on long-form videos and Shorts" (live automatic captions section). https://support.google.com/youtube/answer/6373554
26. Otter Help Center, "Tagging speaker names in a conversation" (refused automated reading; wording taken from search-engine excerpts). https://help.otter.ai/hc/en-us/articles/360048465453-Tagging-speaker-names-in-a-conversation
27. Fireflies, "Real-time meeting notes and transcripts" and "How Fireflies joins and records your meetings". https://fireflies.ai/blog/fireflies-ai-launches-real-time-meeting-notes/ and https://guide.fireflies.ai/articles/9554534786-how-fireflies-joins-and-records-your-meetings-faqs
28. Fireflies Guide, "How to edit speaker labels or names in a transcript". https://guide.fireflies.ai/hc/en-us/articles/360020248198-How-to-Change-the-Names-of-Speakers
29. Granola Help, "Speaker attribution". https://docs.granola.ai/help-center/taking-notes/speaker-attribution
30. Webex Help, "Tag speakers in live meeting captions and transcripts". https://help.webex.com/en-us/article/nrkc03l
31. AssemblyAI docs, "Streaming diarization and multichannel". https://www.assemblyai.com/docs/streaming/diarization-and-multichannel
32. AssemblyAI blog, "Introducing SpeakerRevision" (with 17 Nov 2026 removal notice). https://www.assemblyai.com/blog/introducing-speakerrevision
33. ElevenLabs docs, real-time diarization. https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/realtime/diarization
34. Amazon Transcribe Developer Guide, "Streaming and partial results". https://docs.aws.amazon.com/transcribe/latest/dg/streaming-partial-results.html
35. Arivazhagan et al., "Re-translation versus Streaming for Simultaneous Translation", IWSLT 2020. https://arxiv.org/abs/2004.03643
36. Javorský, Macháček and Bojar, "Comprehension of Subtitles from Re-Translating Simultaneous Speech Translation", arXiv 2203.02458v1, 2022. https://arxiv.org/abs/2203.02458v1
37. Javorský, Macháček and Bojar, "Continuous Rating as Reliable Human Evaluation of Simultaneous Speech Translation", WMT 2022. https://aclanthology.org/2022.wmt-1.9
38. Shangguan et al., "Analyzing the Quality and Stability of a Streaming End-to-End On-Device Speech Recognizer", Interspeech 2020. https://arxiv.org/abs/2006.01416
39. Yao and Haddow, "Dynamic Masking for Improved Stability in Spoken Language Translation", AMTA 2020. https://arxiv.org/abs/2006.00249
40. Thompson et al., "Are Caption Metrics Broken? Latency, Deaf and Hard of Hearing User Ratings, and Bias across Technologies", ASSETS 2026. https://arxiv.org/abs/2609.11408
41. Amin et al., speaker-identifier preferences of deaf and hard-of-hearing viewers, HCII 2022. https://doi.org/10.1007/978-3-031-05028-2_13
