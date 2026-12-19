# Voicewell

Live transcription and translation for people sharing a room, so each person can follow what is said in the language they choose.

## Language

### Session

**Phone**:
A device in a session that records what it hears and shows the session through the **Phone page**.
_Avoid_: App

**Front desk**:
The website where people sign in and start a session. It serves the **Phone page** and rents a GPU for each session.
_Avoid_: Website, server

**Phone page**:
The one page a person sees on their phone: signing in, **Groups**, **Credits**, and the session itself.
_Avoid_: App, page hub, controller, Phone reader

**Place**:
One of the four things the **Phone page** shows, each with its title top left: Start, the session, Ended, and You're invited for a **Guest**. Waiting and problems happen on a place, never as screens of their own.
_Avoid_: Screen, view, page

**Reader**:
A person following a session on their **Phone**, in its **Target language**. On the **Benchmark**, a **Phone** that only reads, added to every **Clip** so its translation can be measured.
_Avoid_: Listener, follower, audience

**People list**:
Everyone heard in a session, by **Voice name** or as a **Voice**. A reader can follow one person there.
_Avoid_: People filter, participants, attendees

**Group**:
A named set of people who usually meet together, shared by its **Members**. Each session is held for one Group, chosen or made by its **Host** at Start, and its **Enrolled voices** carry over between sessions. A Group left with no Members is deleted with its Enrolled voices.
_Avoid_: Team, room, workspace

**Source languages**:
The languages the **Phones** in a session say they speak, which speech is translated from. They change as a **Phone** joins, leaves or changes its "I speak", and only speech after the change follows them.
_Avoid_: Spoken languages, input languages

**Target language**:
The one language a reader reads a session in, chosen on their **Phone** as "I speak", which speech is translated into. Speech already in it is shown as heard, and so is speech in a language that is not one of the **Source languages**.
_Avoid_: Reading language, output language

**Translation direction**:
One **Source language** read in one **Target language**, written from → to, such as `kor_Hang → eng_Latn`.
_Avoid_: Language pair, language combination

**Recording**:
Everything one **Phone** hears in a session, kept as one audio file.
_Avoid_: Track, stream

**Home shelf**:
The store of files on Tigris kept between sessions: each **Group**'s **Enrolled voices**, the app's logs, a copy of the **Front desk**'s database, and the **Benchmark**'s **Test set** and **Stored model outputs**.
_Avoid_: Remote shelf, backup shelf, storage volume, bucket

**Away limit**:
The longest gap in one **Phone**'s audio the app fills with silence: 10 minutes. A longer gap ends that Phone's **Recording**, as if it had left, and the session carries on. In audio streaming, a maximum gap.
_Avoid_: Idle limit, timeout

### Starting a session

**Invite link**:
The link shared so people in the room can join a session as **Guests**: by the **Host**, from the moment the session starts, or by any Guest already in it. It is new for each session.
_Avoid_: Join link, guest link

**Invite card**:
The **Host**'s first item in a session's feed, showing the **Invite link** as a QR code, with Share link and Copy link. Only the Host sees it; the menu's Invite people shows the same to anyone in the session.
_Avoid_: Invite Bubble, share card

**Waiting**:
The time between tapping Start session and the session being ready, spent inside the session on the **Start-up bar**, where the **Host** can already invite people or end the session.
_Avoid_: Loading screen, starting screen

**Start-up bar**:
The bar spanning the session during **Waiting**, filling in a neutral colour as it says each real step, then becoming Start session for the **Host**, or Join for an early **Guest**, once the session is ready.
_Avoid_: Progress bar, loading bar

**Host pass**:
The secret that lets the starting **Phone** into its session as **Host**, once.
_Avoid_: Host token, admin link

**Host mark**:
What the starting **Phone** keeps so it gets back in as **Host** after a reload. It is sent only to the **Front desk**, to get back in as **Host**, and works only for that session. It is never shared or put in a link.
_Avoid_: Host cookie, Host token

**Shared secret**:
The secret the **Front desk** and one session's GPU share, so each knows the other is real. It is new for each session and dies with it. It is the only secret of Voicewell's the GPU holds: it reaches its **Group**'s **Enrolled voices** through the Front desk, with no storage key of its own.
_Avoid_: Boot token, API key, Session key

**Session address**:
The web address where **Phones** reach one session, such as session-1a2b3c4d5e6f7a8b.voicewell.stream. Each session has its own, made at its start and removed at its end; a tunnel of its own carries it to the session's GPU.
_Avoid_: GPU address, session URL

**Session app**:
The app a session runs in, on the GPU rented for it.
_Avoid_: Server, backend

### Accounts and credits

**Account**:
Someone signed in at the **Front desk** with Google, made the first time they sign in. It belongs to its **Groups** and has its own **Credits**. A **Phone** stays signed in until it signs out; a **Guest** needs no Account. An Account can delete itself: its unused bought Credits are refunded, it leaves its Groups, deleting any it was the last **Member** of with their **Enrolled voices**, and its money record is kept as no one's, without its name or email. Deleting while hosting waits until the session ends.
_Avoid_: User, profile, login, Owner pass

**Host**:
The **Account** that started a session, which pays exact cost for it from its **Credits**: its GPU at RunPod's hourly price for every minute begun, start-up included, and Haiku at Anthropic's price per token.
_Avoid_: Owner (the owner runs Voicewell itself), organiser

**Guest**:
Anyone in a session other than its **Host**, whether or not they are a **Member** of its **Group**.
_Avoid_: Participant, attendee

**Member**:
An **Account** that belongs to a **Group**, and so may host it. Whoever makes a Group is its first Member; any **Guest** in a session of the Group, or on Ended for half an hour after it, becomes one by tapping "Become a member" and signing in, with no approval. Every Member has the same powers.
_Avoid_: Owner, admin, user

**Credits**:
What an **Account** holds to spend on the sessions it hosts, in dollars and cents: bought at the **Front desk**, less Stripe's fee and the **Cut**, or given as **Gifts**. They never expire. A session can't start without enough Credits for its first 10 minutes on the GPU it would rent.
_Avoid_: Balance, tokens, minutes

**Gift**:
**Credits** the owner gives an **Account**, with a note saying why. Gifts are kept apart from bought Credits and spent first, and are never refunded; the owner can take back only what is still unspent.
_Avoid_: Free credits, bonus, grant

**Cut**:
Voicewell's share of each purchase of **Credits**: 10% of what was paid less Stripe's fee. Buy shows it before paying, at Stripe's standard fee; the history shows it as taken, from Stripe's real fee.
_Avoid_: Commission, margin, markup

**Receipt**:
What every session ends with, kept in its **Host**'s history: its GPU's name and hourly rate, its start-up and session minutes, Haiku's input and output tokens with their price per million, what each part cost, the total, the Host's **Credits** before and after, and whether it ended because they ran out. **Guests** never see one.
_Avoid_: Invoice, bill, statement

### Renting GPUs

**GPU**:
The computer rented from RunPod that one session runs on, kept only while the session starts or runs. The **Phone page** calls it a "computer", since a **Reader** needn't know the word GPU.
_Avoid_: Server, pod, machine

**Card rule**:
The conditions, set by the owner, a GPU must meet to be rented, such as a top hourly price and enough memory.
_Avoid_: Card list, allow list, whitelist

**Session cap**:
The most sessions that may run at once, across every **Group**, set by the owner (5 unless changed). Each Group runs at most one session at a time; a start past the cap is refused with "All rooms are busy, try again soon" and charges nothing.
_Avoid_: Room limit, max sessions, quota

### Who said it

**Speaker**:
A real person talking, as a **Reference** records them. What the app guesses about them is a **Voice**.
_Avoid_: Person (when measuring), participant

**Local speaker**:
One person the app tells apart by sound in one **Phone**'s audio, kept as the same one for that Phone's whole **Recording**. Each belongs to one **Voice**; Local speakers on different Phones can belong to the same one. In diarization research, a local speaker, as against a global one.
_Avoid_: Slot, channel, Diarizer speaker, Turn

**Voice**:
The app's guess, for one session, at one **Speaker**, made of one or more **Local speakers** that sound alike, and shown as "Voice 2" until given a **Voice name**. Each **Saved line** is said by one. In diarization research it is a cluster.
_Avoid_: Temporary voice, cluster (when talking about the app)

**Merge**:
The app deciding that two **Voices** are one **Speaker**, because they are given one **Voice name**, or because the last **Local speaker** of one moves into the other, leaving it empty; after it, the second's lines, earlier ones included, show under the first.
_Avoid_: Join, cleanup

**Voice decision**:
The app's learned choice of which **Voice** a **Local speaker** belongs to, or that it is someone new, from how alike their voices sound and how much speech each holds. It is asked again as the Local speaker's speech grows, which may move it, with its earlier lines, to another Voice. Two Local speakers heard at the same moment on one **Phone** are never put in one Voice.
_Avoid_: Speaker scorer, clustering, matching

**Enrolled voice**:
The voice of someone given a **Voice name** in a **Group**'s session, kept with that name. In each of the Group's later sessions it is a **Voice** from the start, already named, which that person's speech joins from their first words, and which shows only once it speaks; at the end it is refreshed from all of it.
_Avoid_: Remembered voice, known person

**Voice name**:
A name someone gives a **Voice** in a session. One Voice name is one person in a **Group**.
_Avoid_: Label

**Speaker colour**:
One of eight soft colours a **Voice**'s name shows in on its **Bubbles**, the same for all of them, so a reader learns who is who by colour. Each Phone works it out from the Voice's number, so past eight Voices colours repeat and the **Voice name** tells people apart.
_Avoid_: Voice colour, avatar colour

### What was said

**Final words**:
Heard words that will not change again. Words become final once every **Grid run** hearing their moment has arrived, from every **Phone** still heard. Only final words are saved, cut into **Clauses** and translated. In streaming speech recognition, a final result.
_Avoid_: Settled words, saved words

**Grid run**:
One hearing of a stretch of one **Phone**'s **Recording** by the speech model and the Diarizer. Grid runs overlap, so each moment is heard by two of them on each Phone.
_Avoid_: Window, chunk

**Spot**:
A place in one person's speech where a word may have been said, lined up from every **Grid run**'s words there. The word scorer shows the likeliest of each spelling heard there and nothing said here.
_Avoid_: Slot, position

**Partial words**:
Heard words that may still change as more speech arrives. They are shown but never translated. In streaming speech recognition, a partial result.
_Avoid_: Spoken (for words), unstable words, interim words, draft

**Live line**:
A line still being heard, shown without a name: its **Final words**, then its **Partial words**, underlined with dots. A **Saved line** replaces it.
_Avoid_: Draft, partial, preview

**Saved line**:
One stretch of one person's speech, cut at a pause, a change of speaker or the longest line length, with its **Voice**.
_Avoid_: Line (alone), clip, segment

**Bubble**:
What a reader sees of one **Voice**'s speech until that voice pauses or speaks a while in another language, as long as the **Config** says, in the reader's **Target language**. In translation it shows one **Clause** at a time, with the heard words in small text beneath.
_Avoid_: Reader view, reading, message, card

**Clause**:
A short stretch of a **Bubble**'s **Final words**, shown to a reader in translation as finished words of their **Target language**, in the speaker's order. It is the unit translated and scored; research calls it a segment.
_Avoid_: Segment, chunk, piece, sentence (it is often less than one)

**Speaking cue**:
A pulsing "• • •" in a reader's **Bubble** while words are heard but their **Clause** is not yet shown.
_Avoid_: Typing dots, listening dots (those are the Live line's), placeholder

**Transcript**:
All of a session's **Saved lines** in order, each with its **Voice** and when it was said.
_Avoid_: Output, log

### Testing

**Static checks**:
Every rule the code must pass without running a test. They take seconds and run on every push.
_Avoid_: Checks, fast checks, quick checks, pre-push checks, smoke test

**Tests**:
Every kept test, run together as one timed run, each guarding a promise a host or listener would notice. They take seconds and pass or fail a change.
_Avoid_: Full checks, CI, the suite

**Benchmark**:
A tool that plays the working copy once, keeps the run, and shows each **Metric** beside the last kept run of the same part, with what moved, in two parts run apart: the **Diarization benchmark** and the **Translation benchmark**, compared only within the same **Translation direction**. It never plays old code; a first run, with no last run of its part, shows its own **Metrics** alone. No figure passes or fails.
_Avoid_: Bench, test suite, gate, before and after

**Diarization benchmark**:
The part of the **Benchmark** that measures who spoke when, never translating: every **Clip** of the **Test set**, in each **Condition**, replayed from its **Stored model outputs** by **Cross-validation** and scored by **Coverage**, **Purity** and **Speaker count error**. A run takes about 30 seconds.
_Avoid_: Hearing route, Bench plan, Bench reading, Transcription benchmark (it scores who spoke, not the words)

**Condition**:
One of the four kinds of **Clip**: 1 speaker heard by 1 phone, 1 speaker heard by 2 phones, 2 speakers heard by 1 phone, and 2 speakers heard by 2 phones.
_Avoid_: Scenario, situation, Small table, Alone, solo talk, Typical table, Big table

**2×2**:
All four **Conditions** played together, as every run of the **Diarization benchmark** or the **Translation benchmark** plays them.
_Avoid_: Diarization (for both parts together), Diarization run, fixed reading

**Translation benchmark**:
The part of the **Benchmark** that measures translation: every **Clip** of the **Test set**, in each **Condition**, replayed from its **Stored model outputs** and read in the one **Translation direction** each run must be given, scored by **Latency**, **Normalized erasure** and **Quality estimate**.
_Avoid_: Translation route, Bench route, Moment, stretch, utterance

**Clip**:
A piece of audio made from **Source meetings**' speech, as **Speakers** in a simulated room heard by simulated **Phones**, with its **Reference**.
_Avoid_: Test clip, case, sample

**Test set**:
The fixed, stored **Clips** the **Benchmark** plays, each from its own **Source meeting**, no **Speaker** in two of them. The app's learned decisions about **Voices** are fitted on all of them, and judged on them only by **Cross-validation**.
_Avoid_: Test clip set, corpus, fixtures

**Cross-validation**:
Judging the app's learned decisions about **Voices** one **Held-out Clip** at a time: each **Clip** of the **Test set** is played with a fit learned from the **Training set** of all the others, so no figure comes from a **Clip** its fit learned from.
_Avoid_: Rotation, leave-one-out (unqualified), Validation set

**Training set**:
The **Clips** of the **Test set** one fit in **Cross-validation** learns from: every one but the **Held-out Clip**.
_Avoid_: Fitting clips, Fitting clip set, Validation set

**Held-out Clip**:
The one **Clip** of the **Test set** a fit in **Cross-validation** is judged on and never learns from.
_Avoid_: Validation set, held-out meetings, Settings meetings, test fold

**Source meeting**:
A real meeting from a public collection, whose speakers' headset audio **Clips** are made from.
_Avoid_: Recorded speech, Recording

**Reference**:
What was really said in a **Clip** or meeting, by which **Speaker**, in which language, and when, word by word.
_Avoid_: Answer key, ground truth, labels

**Stored model outputs**:
What the models heard of one **Clip**, made once on a rented GPU and stored so the **Benchmark** can replay it in place of running the models.
_Avoid_: Recorded hearing, cache, Hearings remaking

**Candidate model**:
A model or model setting tried beside today's, such as a different speech model size, measured on the **Benchmark** before it is adopted.
_Avoid_: Candidate build, variant, experiment

**Hyperparameter**:
A choice a person makes about how the app behaves, never learned from **Clips**, such as how long a **Bubble** waits for a pause or how long a **Phone**'s turns are remembered.
_Avoid_: Voice settings, dial, knob, setting (alone)

**Coefficient**:
A number a scorer learns when it is fitted on **Clips**' **References**, one for each input it weighs and one to start from. Nobody sets one by hand.
_Avoid_: Learned number, weight

**Config**:
A file of **Hyperparameters**, and of how a **Benchmark** run plays, that one run plays and keeps in its run folder. The app ships with one, which a run given none plays.
_Avoid_: Settings file, preset, Voice settings

**Metric**:
One thing the **Benchmark** scores, as a number.
_Avoid_: Measure, score type, stat

**Coverage**:
Of each **Speaker**'s speech, the share that lands in the one **Voice** holding most of it; higher is better. Low coverage means one person is split over many **Voices**.
_Avoid_: Kept together, outside the main voice, voices a person

**Purity**:
Of each **Voice**'s speech, the share said by the one **Speaker** who said most of it; higher is better. Low purity means different people are put under one **Voice**. With 1 speaker it is always 100%.
_Avoid_: Wrong person, speaker accuracy

**Speaker count error**:
How many **Voices** the app showed in a **Clip** against how many **Speakers** it really holds, such as "1 speaker, 7 voices".
_Avoid_: Voices a person, groups per person, renamings

**Deletions**:
Of a **Clip**'s words said, the share no **Phone** showed under any **Voice**; lower is better. One of the three kinds of error in the **Word error rate**. Reported beside the **Diarization benchmark**'s other **Metrics**, with no target.
_Avoid_: Words never shown, dropped words, missing words

**Insertions**:
Words a **Clip** showed that nobody said, as a share of its words said, like **Deletions**, so the two add into the **Word error rate**. Any cause counts: a word the speech model made up, noise taken for speech, or one word shown twice. Lower is better; it rises when more heard words are shown, so it is read beside **Deletions**. Reported beside the **Diarization benchmark**'s other **Metrics**, with no target.
_Avoid_: Words never said, hallucinated words (a model's made-up words are only one kind), extra words

**Voice changes**:
How many times, while a **Clip** plays, a reader sees lines already shown move to another **Voice**, as **Voice decisions** correct themselves; reported with no target.
_Avoid_: Moves, relabels, flips

**Diarization error rate (DER)**:
The share of speech time given wrongly: missed speech, false alarm (non-speech taken as speech) and speaker confusion (speech under the wrong **Voice**) added together.
_Avoid_: Error rate (alone)

**Word error rate (WER)**:
The share of a **Reference**'s words the app got wrong: substitutions, deletions and insertions. Speech in languages written without spaces is counted in characters instead.
_Avoid_: tcpWER (alone), misheard, missed, extra

**Latency**:
How long after a **Clause**'s last word is said its translation first appears to a reader, in seconds, not counting the time the translator takes to answer: in research terms, a non-computation-aware delay with no reference translation.
_Avoid_: Lag, First shown, delay, Understood at, AL, LAAL, StreamLAAL (those need a reference translation)

**Normalized erasure (NE)**:
How much of what a reader saw was then taken off their screen, divided by the length of what they were finally left with, counted in visible characters, not spaces, whatever the **Target language**: a letter with signs stacked on it counts once.
_Avoid_: Erasure (alone), flicker, churn, jumpiness

**Quality estimate**:
How far a translated **Clause** strays in meaning from the words it came from, judged without a reference translation, as research's quality estimation (QE) does; lower is better.
_Avoid_: Meaning score, accuracy, closeness, chrF

**Translation request**:
One request to Haiku to translate a **Bubble**'s new **Final words** into one **Target language**. On the **Benchmark** it is fresh, or remembered when it repeats an earlier request word for word.
_Avoid_: Translation ask, Ask, Haiku call, API call

**Error**:
One mistake a **Benchmark** run made that a reader would notice, at one moment of a **Clip** or meeting, such as missed speech, one person shown as two **Voices**, or a **Clause** left untranslated. Against the last run it is compared with, each is new, fixed or still there; with no last run, each is just found.
_Avoid_: Flag, problem, issue, slip

**Viewer**:
The page that shows one **Benchmark** run beside the last run it is compared with, named at the top, led by its **Errors**: each where it happened, what the **Phone page** showed there, the **Clip**'s audio and **Reference**, and the **Trace**.
_Avoid_: Watching, replay, playback, At panel

**Trace**:
What happened inside the app during one **Clip** of a **Benchmark** run, each at its instant: what was heard, words picked, words given to **Local speakers**, **Local speakers** given to **Voices**, **Merges**, lines cut, translations requested, and what each **Phone** was sent.
_Avoid_: Intestines, debug log, internals

**Drift flag**:
A mark in the **Trace** where a **Local speaker**'s recent speech starts to sound more like another **Voice**, or someone new, than its own earlier speech, as when the app starts hearing a second person as the first. It only marks: nothing is split or moved because of it.
_Avoid_: Drift alarm, split, speaker change
