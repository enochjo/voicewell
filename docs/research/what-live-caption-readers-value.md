# What people following live captions and translation value most

Research done on 2026-11-30 for issue #229. The question: people who follow a live conversation by reading captions or a translation, ideally in a group in one room, care about five things: the right words, knowing who said them, how soon the words appear, how steady the text is, and cost. Which do they value most, how do they trade them off, and where are the breaking points? And do deaf and hard-of-hearing readers of same-language captions differ from readers who don't share the spoken language?

Sources are user studies, accessibility and HCI papers (CHI, ASSETS, CSCW), broadcast caption rules and guidance (FCC, Ofcom, DCMP), and studies of interpreting users. Anything a source does not state directly is marked **[inferred]**. Where I found nothing, I say so.

The related note `docs/research/changing-text-already-shown.md` (pull request #227) already covers text that changes after it is shown (flicker), speaker labels that change, and how products handle both. I don't repeat that here; I cite it as **[CT]**, with its own reference numbers where useful.

A few words used below:

- **DHH**: deaf and hard of hearing.
- **CART**: a trained human typing live captions, the long-standing standard for DHH access.
- **Delay** (also lag or latency): time from a word being spoken to the reader seeing it.
- **Steady text**: text that doesn't jump, scroll word by word, rewrite itself, or vanish before it has been read.

## The short answer

1. **No study asks people to rank all five at once.** The evidence comes in pairs: delay against errors, errors against speaker labels, and so on. Cost almost never comes up as something readers weigh. It decides whether they get captions at all.
2. **The right words and knowing who said them both come first, and they depend on each other.** DHH people in small groups unanimously wanted speaker identification, and several said today's tools handle it badly [1]. Viewers in a 2024 CHI study called missing speaker labels "a major pain point" [2]. US caption rules count "the identity of speakers" as part of accuracy itself [3]. Not all wrong words hurt equally: errors on the words that carry the meaning hurt far more than the error count suggests [4][2].
3. **Delay matters about as much as errors, and in live conversation it can matter more.** In a UK survey of 434 mostly DHH TV viewers, 2 out of 3 said cutting delay mattered more than cutting mistakes [5]. Disability groups told Ofcom that delay was the biggest cause of problems with live subtitles [6]. In conversation, delay stops a DHH person getting a word in: they end up interrupting someone [1].
4. **Delay thresholds:** UK broadcast guidance says live subtitles should lag by no more than 3 seconds, though in practice they lagged 5 to 8 seconds [6]. A university study, as cited by others, found students could not take part in discussion once lag went past 5 seconds [7]. One DHH participant described an "eight second lag" that left her interrupting people [1]. Listeners to live speech translation mostly chose a 3–4 second delay over 1–2 seconds, because the faster settings got more words wrong [8]. The 2026 Gallaudet study in [CT] found the usual 7–12 second TV delays clearly hurt [CT 40].
5. **Accuracy thresholds:** TV live subtitling aims for 98% accuracy, with errors weighted by how badly they change the meaning [9]. Older classroom studies (cited second-hand) put the floors at 85% accuracy for learning to improve, 90% to be useful, and about 98% to keep the meaning intact [7]. Plain word error rate predicts how readers rate captions poorly [4][2].
6. **Steady text:** **[CT]** covers rewriting and flicker. One more point here: text that scrolls in word by word makes readers fixate almost twice as often as text shown in blocks, and leaves them much less time to look up [10]. Viewers agree blocks are easier, but not if blocks bring more delay [6]. In a translated conversation, text that vanished before people finished reading it ("it flashes, and it's gone") frustrated them [11].
7. **Readers who don't share the language differ in one main way: how much they lean on the text.** People who know none of the spoken language read every word. The researchers expected these readers to accept more delay in exchange for better, steadier text, but their test found no significant difference either way [12]. People who know the language well mostly listen and glance at the text, and they understood significantly more with fast text that rewrites itself than with slow, settled text [12]. DHH readers who can't hear at all also rely fully on the text. Deaf viewers find it harder than hard-of-hearing viewers to guess past a wrong word [5].
8. **Hearing readers of a translation get some speaker cues and some words from the room itself.** In a translated-conversation study, 32.6% of participants said hearing their partner's own voice helped, and some caught names and familiar words that the translation lost [11]. **[inferred]** So speaker labels are likely less critical for them than for DHH readers, who must find out from the screen who is talking.
9. **No study I found measures how much a wrong speaker label harms a reader**, or how many such errors a reader will put up with. Readers clearly want speaker identification, and **[CT]** shows how often products change labels, but the cost of a misattributed line has not been studied. That is a gap.
10. **For Voicewell's ranking [inferred]:** the evidence supports keeping "the right words from the right person" first. But speed belongs very close behind it, not far below, for three reasons. Delay is the most-cited complaint among DHH TV viewers [5][6]. Past about 5 seconds it breaks taking part in a conversation [7][1]. And speaker labels work best when the text keeps pace with the room, because readers then use faces and voices to check who is talking [2]. Cost to the host is not something readers weigh. It sets whether the service exists at all, so it fits as a limit rather than a third priority.

## 1. Same-language captions: what DHH readers value

### Small groups in one room: McDonnell et al., CSCW 2021

The closest match to Voicewell's setting [1]. The researchers interviewed 15 DHH adults (ages 21–71) and ran design activities with them about captioned small-group conversation, both in person and online.

- **Speaker identification was the clearest priority.** "Participants unanimously wanted speaker identification in both automatic and human-generated captions, with seven participants underscoring that speaker identification in their current captioning tools is inadequate." Ten said colour-coding speakers is a useful shortcut. The paper concludes that "providing speaker identification and overlap warnings are clear priorities."
- **In person, matching captions to speakers is hard.** One participant missed being able to link captions to a speaker by where they sat. Another missed following the gaze of a human captioner who looks toward whoever is talking. Online tools that name the active speaker were praised ("fingers and eyes above everybody else").
- **Delay breaks turn-taking.** "Everyone's still talking according to the screen, but they have finished. There's probably like an eight second lag. And sometimes I'm really anxious to say something or correct somebody and then I find that I'm interrupting somebody." (P1). Participants mostly assumed captions are always late and didn't want a lag display for themselves. Eight thought showing the lag to hearing people would help them understand.
- **Bigger groups and overlapping speech make it harder.** "If the group gets bigger and other people are talking at the same time it's really hard to follow a conversation."
- **Distraction:** "The whole goal is to have things as least distracting as possible in order to maximize the ability to read." (P14)
- **Captions on everyone's phone:** 7 of 15 saw captions on all participants' own devices as an equalizing force ("everyone has the same thing going on"). Five doubted friends would actually do it. Some noted that shared captions let hearing people spot and fix errors.
- **Cost:** the paper puts human captioning at $60–$200 an hour in the US, plus booking in advance, and calls that a significant barrier for informal small groups. It puts automatic captioning's error rates at 9–37% word error rate, depending on the tool.

### What wrong words cost: Kafle and Huenerfauth, ASSETS 2017

30 DHH participants compared pairs of automatic transcripts with the same word error rate [4]. They preferred the one that kept the important words right. A metric that weights words by importance correlated much better with their usability ratings than word error rate did (rho 0.74). Word error rate "has been found to have little correlation with human-subject performance on many applications."

### Live TV captions: Arroyo Chavez et al., CHI 2024 (Gallaudet)

Two studies with DHH and hearing viewers (22, then 71) watching captioned TV clips [2].

- Accuracy metrics (word error rate and others) correlated only weakly with viewers' quality ratings. "Other factors besides accuracy affect user ratings."
- "A major pain point was the lack of speaker identification. Especially when there was a lot of action on the screen and multiple speakers, it became very difficult for DHH and even hearing users to follow."
- **Delay and speaker labels hurt together.** Viewers used the picture to work out who was speaking, "something that is possible only if the captions are in perfect sync with the audio". Missing speaker labels plus out-of-sync captions "may drastically worsen their experience."
- Viewers split on fast verbatim captions versus slower edited ones. The authors call for letting each viewer choose.
- The paper cites a BBC study (via personal communication) saying viewers who use their hearing tolerate errors and delay much less. I could not find that study itself.

The 2026 Gallaudet study with 216 DHH viewers (Thompson et al., ASSETS 2026), which found 7–12 second delays clearly hurt, is summarised in [CT 40].

### UK TV viewers ranking delay against errors: Romero-Fresco, DTV4ALL survey

A survey of 434 UK viewers (259 hard of hearing, 164 deaf, 11 hearing), run with the charity RNID [5]:

- Asked "whether it is more important to reduce the delay or to reduce the mistakes", "2 out of 3 participants chose delay over mistakes, with very similar results among deaf and hard of hearing viewers." Context: UK live subtitles then ran about 4–6 seconds late or more.
- Viewers found it harder to link late subtitles to the picture than to guess past a mistake. Deaf viewers struggled more to recover the meaning after an error, because hard-of-hearing viewers "can mentally correct a misrecognised word by thinking of the similar-sounding word."
- An earlier RNID survey quoted in the same paper: the two main problems were delay (25%) and inaccuracy (17%). Both ranked above having no subtitles at all (7%).
- 49.6% found the current delay unsatisfactory.
- Eye-tracking [10] (same paper): with word-by-word scrolling text, viewers needed about 6 fixations per line against about 3.75 for blocks. They spent about 87.5% of their time on the text, against about 67% for blocks. Viewers were split on which they preferred (45.6% blocks, 44.8% scrolling). Deaf sign-language users preferred scrolling because it looks "like the real thing".

### Ofcom, UK broadcast regulator (2013 statement)

From Ofcom's statement on measuring live subtitle quality, summarising the consultation responses [6]:

- Ofcom's code then said: "In live programmes, the aim should be to keep the inevitable delay in subtitle presentation to the minimum (no more than 3 seconds) consistent with accurate presentation of what is being said."
- Responses said real delay was "closer to 6-8 seconds" (Romero-Fresco), and around 5 seconds in Australia. Signature proposed counting subtitles more than 5 seconds late.
- Action on Hearing Loss "said their research showed latency to be the biggest cause of problems for deaf or hard-of-hearing people." Sense said too much delay meant "comprehension of a programme was limited or lost completely."
- One respondent said the balance depends on the programme: "in news programming, accuracy was more important than latency."
- On display: "block subtitles are easier for viewers to read… However, it is equally clear that viewers do not want this to come at the expense of increased latency."
- Ofcom's own measurements later found about 98.4% average accuracy for live UK TV subtitles from 2013 to 2015 against the 98% target. I took this figure from Romero-Fresco's summary, because Ofcom's later reports blocked automated reading. A secondary news report gives the average delay in the final 2015 report as 5.6 seconds.

### Rules and style guides

- **FCC (US), 47 CFR 79.1(j)** [3]: four quality standards: accuracy, synchronicity, completeness, placement. Accuracy includes giving "nonverbal information that is not observable, such as the identity of speakers." Synchronicity: captions "shall begin to appear at the time that the corresponding speech or sounds begin." For live programmes, the FCC accepts some delay but expects steps to "keep any delay in the presentation of captions to a minimum." It sets no number for delay.
- **NER model** (Romero-Fresco and Martínez), used by Ofcom and others [9]: accuracy = (words − edition errors − recognition errors) ÷ words. The target is 98%. Errors are weighted: "serious" (1 point) changes the meaning ("misinformation, lie"), "standard" (0.5) loses a whole idea, "minor" (0.25) loses detail without losing the meaning. **[inferred]** This builds "some errors matter more" into the score, which Kafle's study backs from the reader's side [4].
- **DCMP Captioning Key** (US style guide for described and captioned media) [13]: "Establishing the identity of both onscreen and offscreen speakers is vital for clarity." Preferred method: place the caption under the speaker. Otherwise use the name, or a neutral label like "(speaker #1)".

### Other DHH studies

- **Jain et al., CHI 2015**: of 24 DHH participants asked about head-worn displays, 22 wanted speaker identity shown, 22 non-speech sounds and 23 captions. "Speaker name is a great idea; it would eliminate the need to look for moving lips." [14]
- **Jain et al., ASSETS 2018**: DHH participants trying captions on a headset while walking asked for speaker cues (name, location). One found a stabilising technique "laggy", and captions that "flickered" were noticed [15].
- **Glasser, Kushalnagar and Kushalnagar, 2019** (an experience report by DHH researchers using phone caption apps in mixed groups) [7]: delay and accuracy were the two main obstacles. "Excessive lag time in displaying a talker's speech also was a critical factor that resulted in unacceptable communication problems." No app worked "in noisy, open areas with multiple speakers." The thresholds it cites are second-hand: learning improved only above 85% accuracy (Wald 2005), 90% needed in class (Kheir and Way 2007), 98% to keep the meaning (Stuckless 1999), and students "cannot effectively participate in discussions or dialogues if lag time is more than 5 seconds" (Wald 2005). I did not read those original papers. Cost: human captioners' cost "is very high, and is generally not affordable" outside universities.

## 2. Translation: what readers who don't share the language value

There is much less research on live translated captions for groups in one room than on DHH captioning. Most of it covers two people, or a listener at a talk.

### Two-person translated conversation: Hara and Iqbal, CHI 2015 (Microsoft Research)

23 pairs (46 people) talked through a speech translator that showed captions, spoke the translation aloud, or both [11].

- People preferred settings with captions. 37% said they could get the meaning from the text "even there were some errors."
- **Text must stay up long enough to read.** When a new translation replaced the last one too quickly: "I disliked that the… translation sometimes, it flashes, and it's gone."
- **Delay hurt the flow:** 43.5% said delay disrupted the conversation, and 41.3% said their speech collided with the late spoken translation.
- **Hearing the speaker helps:** 32.6% said hearing the partner's own voice helped. It "humanizes" the exchange and let them pick up names and familiar words the translation lost.
- **Seeing your own words helps the speaker:** 43.5% used the transcript of their own speech to spot recognition errors and speak more clearly.
- 84.8% changed how they spoke (slower, simpler). About a third said they didn't mind, because "it was expected".

### Listeners of translated talks: Javorský, Macháček and Bojar (2022)

**[CT]** already reports their finding that readers who know the spoken language well prefer low delay over fewer rewrites [12, = CT 37]. Two more points:

- The researchers' starting idea: people with no knowledge of the spoken language "read all the subtitles all the time and do not pay attention to the speech. They do not mind large latency, but demand high quality translation, and comfortable reading without flicker." People who know it well "need low latency, and do not mind slightly lower quality." The test confirmed the second half: readers who knew the language well understood 58% with fast, rewriting text against 49% with slow, settled text (significant). For readers with no knowledge or a beginner's knowledge, the two set-ups made no significant difference to how much they understood (0.34 against 0.30 for no knowledge, small samples). So the first half stays a hypothesis.
- For readers with no knowledge of the spoken language, their own moment-by-moment quality ratings did not track how much they actually understood. **[inferred]** Asking readers who can't check the source how good a translation feels is a weak test.

### Spoken translation in a noisy room: Chen et al., CHI 2025 (University of Washington)

10 people chose their preferred delay for translated speech in noise: five chose 3 seconds, three chose 4, one chose 2, and one preferred waiting for whole sentences [8]. A 1-second delay "often resulted in half sentences being translated incorrectly", and 2 seconds caused "errors in one or two words." In a multi-speaker test, 73.3% of samples were preferred with the translated voice keeping each speaker's voice character. Participants cited "the ability to differentiate speakers in the conversation." **[inferred]** For a listener, keeping each speaker's voice does the job a speaker label does for a reader.

### Everyday translation users: Liebling et al., CHI 2020 (Google)

Interviews with travellers and migrant workers [16]. Conversation was the scenario rated most important and most frequent, and the one apps handled worst. Delay made conversation feel robotic: "When you say something and you have to wait and the other person responds, the magic is gone." Translation errors could be "merely frustrating" or derail the conversation, or even be "dangerous" (medical terms, directions). Seeing an accurate transcript of your own speech "engenders trust."

### How often translation is good enough: OUVIA, 2026

More than 1,750 one-to-one English-to-Portuguese exchanges through four current speech-translation systems: "only around half of interactions are rated as usable," with significant gaps between groups of speakers (dialect, gender) [17]. Standard translation-quality scores predicted usability less well than checking whether key questions about the message could be answered from the translation. **[inferred]** As with Kafle [4], what counts is whether the message survives, not the word-level score.

### Interpreting users (human interpreters)

Surveys of conference interpreting users since the 1980s (Bühler 1986, Kurz 1989–1993, summarised by Pöchhacker) consistently put "sense consistency with original message" (getting the meaning right) at the top, with correct terminology and logical cohesion close behind. "Pleasant voice" and "native accent" come last [18]. **[inferred]** Listeners who rely on a go-between rank faithful meaning far above polish.

**ISO interpreting standards** (ISO 18841, ISO 20108/20109) cover interpreters' qualifications and booth sound and video equipment, not listeners' trade-offs. I found nothing usable in them for this question.

## 3. Where the two groups differ

| | DHH readers of same-language captions | Readers who don't share the spoken language |
|---|---|---|
| How much they rely on the text | Fully, for deaf readers. Hard-of-hearing readers mix text with what they hear [5] | Fully, if they know none of the language. Partly, if they know it well [12] |
| Who is speaking | Must come from the screen or from faces. Strongly wanted [1][2][14] | Partly available from voices and faces in the room [11] **[inferred]** |
| Recovering from a wrong word | Harder for deaf readers, easier for hard-of-hearing readers who can guess similar-sounding words [5] | Can sometimes catch names or familiar words from the original speech [11] |
| Delay against accuracy | Survey majority chose cutting delay (TV) [5]. Delay over 5 s breaks taking part in discussion [7] | Chose 3–4 s to get accuracy (spoken translation) [8]. Readers who know the language well understand more with fast text [12] |
| Steady text | Scrolling text costs reading effort [10]. Distraction is a concern [1] | Vanishing text frustrates [11]. Flicker: see [CT] |

## 4. Gaps

- No study asks caption or translation readers to rank accuracy, speaker labels, delay, steadiness and cost together.
- No study measures what a wrongly attributed line costs a reader, or what share of wrong labels makes a transcript untrustworthy. Practitioner blogs claim thresholds, but without reader data.
- No study found of live translated captions for a mixed-language group in one room with phones on the table. The nearest are two-person studies [11][16] and listeners of talks [12].
- No study found of readers weighing cost against quality. Cost appears only as an access barrier [1][7].

## 5. What this suggests for Voicewell [inferred]

All of this section is inference.

- The ranking "the right words from the right person, then speed, then cost to the host" fits the evidence for the first two places. Speed should be read as a hard ceiling rather than a distant second. Aim for about 3 seconds or less, and treat anything past about 5 seconds as breaking the conversation for readers who want to join in [6][7][1].
- Score words by whether they carry the meaning, not just by count, in line with the NER weighting and Kafle's results [9][4].
- Speaker labels matter most for DHH readers and least for hearing readers of a translation. Readers check labels against faces only when text keeps pace, so speed and speaker accuracy help each other [2].
- Cost to the host fits better as a limit (what the host will pay for a meeting) than as a third preference, because readers don't trade it against quality. They only lose access when it is too high.

## Sources

1. McDonnell, Liu, Goodman, Kushalnagar, Froehlich, Findlater. "Social, Environmental, and Technical: Factors at Play in the Current Use and Future Design of Small-Group Captioning." PACM HCI 5 (CSCW2), 2021. https://arxiv.org/abs/2109.10412
2. Arroyo Chavez, Feanny, Seita, Thompson, Delk, Officer, Glasser, Kushalnagar, Vogler. "How Users Experience Closed Captions on Live Television: Quality Metrics Remain a Challenge." CHI 2024. https://arxiv.org/abs/2404.10153
3. US Code of Federal Regulations, 47 CFR 79.1(j)–(k), closed caption quality standards and best practices. https://www.law.cornell.edu/cfr/text/47/79.1
4. Kafle and Huenerfauth. "Evaluating the Usability of Automatically Generated Captions for People who are Deaf or Hard of Hearing." ASSETS 2017. https://arxiv.org/abs/1712.02033
5. Romero-Fresco. "Quality in Live Subtitling: The Reception of Respoken Subtitles in the UK" (DTV4ALL survey with RNID; includes the 2009 RNID survey figures). https://w3.org/community/texttracks/wiki/images/9/96/Live_captioning_report.PDF
6. Ofcom. "Measuring the quality of live subtitling: Statement." 16 October 2013 (quotes Ofcom's code, paragraph A4.18, and consultation responses). https://www.ofcom.org.uk/__data/assets/pdf_file/0017/51731/qos-statement.pdf (read via the Internet Archive; Ofcom's site blocks automated reading). The 5.6-second figure for 2015 is from a secondary report: https://limpingchicken.com/2015/12/04/deaf-news-ofcom-publishes-fourth-report-into-live-subtitles-saying-delay-is-too-long/
7. Glasser, Kushalnagar, Kushalnagar. "Deaf, Hard of Hearing, and Hearing Perspectives on using Automatic Speech Recognition in Conversation." 2019. https://arxiv.org/abs/1909.01176 (the 85%/90%/98% and 5-second figures are its citations of Wald 2005, Kheir and Way 2007, and Stuckless 1999)
8. Chen, Wang, He, Gollakota. "Spatial Speech Translation: Translating Across Space With Binaural Hearables." CHI 2025. https://arxiv.org/abs/2504.18715
9. Romero-Fresco and Martínez. "Apples and oranges? A Comparative Study of Accuracy in Live Subtitling: The NER Model" (slides). https://webs.uab.cat/act/wp-content/uploads/sites/126/2017/03/ner-3.pdf. The 98.4% UK figure comes from Romero-Fresco's summary in https://ddd.uab.cat/pub/tradumatica/tradumatica_a2024n22/tradumatica_a2024n22p450.pdf (as quoted in search results).
10. Same paper as [5], section 3 (eye-tracking of scrolling against block subtitles).
11. Hara and Iqbal. "Effect of Machine Translation in Interlingual Conversation: Lessons from a Formative Study." CHI 2015. https://www.microsoft.com/en-us/research/publication/effect-of-machine-translation-in-interlingual-conversation-lessons-from-a-formative-study/
12. Javorský, Macháček, Bojar. "Continuous Rating as Reliable Human Evaluation of Simultaneous Speech Translation." WMT 2022. https://arxiv.org/abs/2203.02458
13. DCMP Captioning Key, "Speaker Identification." https://dcmp.org/learn/603
14. Jain, Findlater, Gilkeson, Holland, Duraiswami, Zotkin, Vogler, Froehlich. "Head-Mounted Display Visualizations to Support Sound Awareness for the Deaf and Hard of Hearing." CHI 2015. https://makeabilitylab.cs.washington.edu/media/publications/Jain_HeadMountedDisplayVisualizationsToSupportSoundAwarenessForTheDeafAndHardOfHearing_CHI2015.pdf
15. Jain, Franz, Findlater, Cannon, Kushalnagar, Froehlich. "Towards Accessible Conversations in a Mobile Context for People who are Deaf and Hard of Hearing." ASSETS 2018. https://makeabilitylab.cs.washington.edu/media/publications/Jain_TowardsAccessibleConversationsInAMobileContextForPeopleWhoAreDeafAndHardOfHearing_ASSETS2018.pdf
16. Liebling et al. "Unmet Needs and Opportunities for Mobile Translation AI." CHI 2020. https://arxiv.org/abs/2002.12387
17. Attanasio et al. "OUVIA: A User-centered Framework for Measuring Usability of Speech Translation in Real-World Communication Scenarios." 2026. https://arxiv.org/abs/2606.06177
18. Pöchhacker. "Quality Research Revisited." The Interpreters' Newsletter (reviews Bühler 1986, Kurz 1989/1993 and later user surveys). https://www.openstarts.units.it/server/api/core/bitstreams/83b0480d-55c1-49c6-bebd-3f3275b2737f/content

[CT] `docs/research/changing-text-already-shown.md`, on branch `research-notes-for-the-transcript-map` (pull request #227). Its references 37 (Javorský et al.) and 40 (Thompson et al., ASSETS 2026) are cited above.
