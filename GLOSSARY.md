# Voicewell

Live transcription and translation for people sharing a room, so each person can follow what is said in the language they choose.

## Language

### Session

**Phone**:
A device in a session that records what it hears and shows the session to whoever holds it, through the Session app's page in its browser. That page is the product people use.
_Avoid_: App

**Host's Phone**:
The Phone of whoever started the session at the Front desk. It ends the session and chooses its Group and Spoken languages. It can't Leave; if it goes away, the Away limit applies.
_Avoid_: Primary phone

**Front desk**:
The always-on website where people sign in and start a session. It serves the Phone page, starts a GPU for each session, points every Phone's page to that GPU, and ends the GPU afterwards.
_Avoid_: Website, server

**Guest's Phone**:
Any Phone in the session other than the Host's Phone. It joins by the Invite link without signing in or giving a name.
_Avoid_: Satellite phone

**Phone link**:
Both ends of everything the Phone page says to anyone, built from one definition: every Phone connection, the Session app's end and the Phone's, and every Phone page ask, the Front desk's end and the page's. It carries everything a Phone and the Session app say to each other, a Phone's audio included, and what a Phone arrives with: its Host pass or its invite. It also holds the one mechanism every ask is built by, a Front desk ask's too: reading an answer exactly, writing it, and answering it at its address (ADR 111), and the deploy gate, the one other ask the Front desk answers (ADR 111).
_Avoid_: Wire, protocol, messages module

**Phone connection**:
One live link from a Phone's page to the Session app, either its text connection or its audio connection; it belongs to the Phone link.
_Avoid_: Socket, websocket

**Reading rule**:
The one rule by which both halves of the Phone link read every message and every answer to an ask: it is exactly one of the kinds expected, an object with its kind and every other field that kind defines, each of its type, and no other field; anything else is none of them. A field's type is text, a number, or a whole number, which is a number with no fraction however it was written; no field is true or false. It is stated once, in the Phone link, and the Phone page's half is written from it, so the page and the Session app accept exactly the same things.
_Avoid_: Validation, parsing, schema

**Stand-in Phone**:
A Phone played by code instead of a person, joining a session through the Phone link exactly as a Phone page does, in memory; the session tests and the Bench use it, and it lives in the Played table. It records what it showed and when, on the session's clock. It reacts as the page does to whatever arrives: what it can't read it drops, and a close the Session app doesn't make it takes as dropped. It differs from a Simulated Phone, which only describes a Phone and connects to nothing: a Stand-in Phone plays it.
_Avoid_: Fake Phone, simulated Phone

**Simulated Phone**:
A short description of how one Phone behaves, which a Stand-in Phone plays through a session: what it hears on its own clock, its offset and drift, when it taps, its gaps of Missing audio, its stalls, when it leaves, and how quickly it answers timing checks. Each Phone in a Test clip is one, kept in the Test clip set exactly as composing made it up and played as kept, and a session test describes its Phones the same way, so the Bench and the tests play Phones alike. It lives in the Played table.
_Avoid_: Phone script, Phone description, fake Phone

**Played table**:
Named Simulated Phones played by Stand-in Phones through one whole session, put together as every session is and on the stepped clock, with what each Phone showed and when given back by its name, beside the Saved lines as the Session app saved them. The session tests and the Bench play Phones this one way. It is also the module that does it, holding the Stand-in Phone and the Simulated Phone too: like the startups it sits outside the eleven modules and puts a session together, and no deployed program loads it.
_Avoid_: Table run, playback, simulation

**Phone recorder**:
The part of a Phone's page that holds its mic and hands the Phone link everything it hears in a session. It records only once the person taps. Its duties are stated once in the Phone link, and the Phone page and the Stand-in Phone both follow them: the tap goes first, its samples are numbered from 0 at the tap and run on without a gap, and a timing check is answered with its own number.
_Avoid_: Recording (that is the audio kept), mic surface

**Phone page**:
The one page a person sees and taps on any phone, opened at the Front desk's address: signing in, Groups, Credits and You, and in a session the Host's Phone's or a Guest's Phone's view of it. Bubbles, the sheets, the People list and Spoken languages are among its sections. It keeps each reader's choices, such as their reading language and who they follow.
_Avoid_: App, page hub, controller, Phone reader

**People list**:
Everyone heard in a session, by Voice name or as a Temporary voice. There a reader follows one person, seeing only that person's Bubbles until they go back to everyone, and anyone gives a voice its Voice name.
_Avoid_: People filter, participants, attendees

**Group**:
A named set of people who usually meet together, such as the English ministry, shared by the Accounts invited into it. Every session is held for one Group, and its Remembered voices carry over from one session to the next whoever hosts. Any Account in the Group may host its sessions, invite other Accounts, remove Remembered voices and delete the Group; none has more say than another. An Account joins a Group only by an invite made for its own Google address. Every Phone in the session sees the Remembered voices' names, since a Group's people are expected to know one another.
_Avoid_: Team, room, workspace

**Leave**:
A Guest's Phone leaving a session: its mic stops and it drops out, while the words stay on its screen until the page is closed. The same Invite link lets it back in while the session runs.
_Avoid_: Exit, hang up, mute

**Spoken languages**:
The languages the Host's Phone says will be spoken, which hold transcription to their scripts.
_Avoid_:

**Recording**:
Everything one Phone hears in a session, kept as one audio file. A session knows each Recording's Phone by a name of its own: the one a Stand-in Phone gives its Simulated Phone, or one made for a Phone page, which gives none. That name travels with the Phone's audio to the Listener, and a Recorded hearing keeps what was heard by it.
_Avoid_: Track, stream

**Recording limit**:
The most Phones that may record in one session at once. A tap to record past it is answered that the recording places are full, and that Phone goes on showing the session as it did before the tap. When a place frees, the next tap takes it.
_Avoid_: Phone cap, seat limit

**Clock match**:
Learning where each moment of the session's clock falls in each Phone's audio, drift included, so that what different Phones heard at the same moment can be lined up. A Phone that isn't matched yet shows it is getting ready.
_Avoid_: Sync, alignment

**Missing audio**:
A stretch of a Phone's Recording with no audio, caused by lost packets, a page reload or a mic restart.
_Avoid_:

**Session log entry**:
Something written to a session's log at the moment it happened, to a Phone's audio or to the session itself, such as Missing audio or a change of Spoken languages.
_Avoid_: Log entry (alone), stream event, audio event

**App log entry**:
What the Session app wrote about its own work, such as an error, a warning or a timing, kept with the session it ran.
_Avoid_: Log entry (alone), Pod log, console output

**App log**:
One run's App log entries, kept together. A GPU runs one session and is then ended (ADR 130), so a session's run holds that session's entries and nothing else, getting ready included.
_Avoid_: Log file, Pod log

**Runpod log**:
RunPod's own record of one rented GPU, in two parts: the System log, of RunPod getting the machine and starting its container, and the Container log, of everything printed inside it. It is RunPod's, where an **App log** is the **Session app**'s, and it is lost when the GPU is ended unless kept first.
_Avoid_: Pod log, console log, machine log

**Home shelf**:
The store of named files on Tigris that holds what is kept between sessions: each Group's Remembered voices, each run's App log entries for 30 days, and the Bench's Test clip sets and Recorded hearings in a folder of their own. A session's words are never kept once it ends.
_Avoid_: Remote shelf, backup shelf, storage volume, bucket

### Starting a session

**Invite link**:
The link a Host shares so that people in the room can join the session as Guests. It is an address at the Front desk, new for every session, and stops working when the session ends.
_Avoid_: Join link, guest link

**Host pass**:
A pass the Front desk gets from the Session app and sends the Host's Phone in with, which makes that Phone the Host's Phone. Each pass works once. A Host coming back within the Away limit is sent in with a fresh one, and so is every new session.
_Avoid_: Owner pass, Owner link, password

**Session app**:
The app a session runs in, on a GPU started for that session. Every Phone reaches it at the Session address.
_Avoid_: Server, backend

**Session address**:
The one web address where every Phone's connections reach a session. The Phone page itself is opened at the Front desk's address.
_Avoid_: Public link, public URL

**Shared secret**:
The secret the Front desk and a session's GPU both hold, so the GPU answers only the Front desk's asks. The Front desk asks check it at both ends; the Session app never sees it. Each session gets a fresh one, worthless once the session ends.
_Avoid_: API key, password

**Front desk ask**:
One of the three things the Front desk asks a session's GPU with the Shared secret: a Host pass, closing the session for an Ending, and how the session is going. Each has one address and the answers it may get, defined once for both sides in Renting, which hands each to the job the Session app offers for it. Each is built by the Phone link's one mechanism for every ask, and Renting lists them (ADR 111). There are three and no others.
_Avoid_: Endpoint, API

**Phone page ask**:
One thing the Phone page asks the Front desk, such as starting a session, with the answers it may get, defined once in the Phone link for both ends. It is the other direction from a Front desk ask.
_Avoid_: Endpoint, API, request, Front desk ask

**Deploy gate**:
The one question a merge asks the running Front desk before deploying it: is any session live or starting? Only a plain no lets the deploy go. It is an ask the Front desk answers, built by the Phone link's one mechanism for every ask and defined once in the Phone link beside the Phone page asks, though the Phone page never makes it (ADR 111). Its answer is one of two kinds: a session is live or starting, or none is. It is asked by one small command, which the account scripts use too to see that the domain reaches the Front desk.
_Avoid_: Busy check, health check, Phone page ask

**Boot token**:
What a session's GPU is handed when it is started, used once to fetch from the Front desk everything else it needs.
_Avoid_: Secret, credential

**Session GPUs**:
Renting's one way to reach the GPUs it rents for sessions: it gets a GPU just rented running its Session app, then makes the Front desk asks of it. A Front desk without it can't start sessions, and rents no GPU for one (ADR 131).
_Avoid_: GPU startup port, session GPU client

**GPU startup**:
What takes a rented GPU from its machine to running a session or a paid Bench job, reporting each Startup step as it goes.
_Avoid_: Boot, provisioning, setup

**Startup step**:
One named stage of a rented GPU getting ready, for a session or the Bench, from renting it to its Session app answering, timed and shown to the Host's Phone while it waits. Stages that don't need one another run at the same time, and the Host's Phone sees every one still under way.
_Avoid_: Boot phase, log line

**Ending**:
The reason a session ended, such as its Host ending it, the Away limit, or the Host's Credits running out. Every session that ends has exactly one.
_Avoid_: Close reason, status

### Accounts and credits

**Account**:
Someone signed in at the Front desk with Google. Anyone may have one. It belongs to the Groups it has been let into, and has its own Credits.
_Avoid_: User, profile, login

**Host**:
The Account that started a session, much as in a video meeting. Its Phone is the Host's Phone, and the session is paid from its Credits alone. Everyone else joins by the Invite link without signing in.
_Avoid_: Owner (the owner runs Voicewell itself), organiser

**Guest**:
Anyone in a session other than its Host. A Guest doesn't sign in, give a name or pay.
_Avoid_: Participant, attendee, member

**Credits**:
What an Account buys at the Front desk, counted in dollars, and a session it hosts spends. Only the Host's Credits pay for a session; Guests never pay. A session can't start without enough for its first minute, and ends when they can't cover its next one.
_Avoid_: Balance, tokens, minutes

### Renting GPUs

**Card**:
One kind of GPU on RunPod's own Secure machines, at one hourly price. A session's GPU is started on one.
_Avoid_: Offer, instance, pod type

**Card picker**:
What chooses a Card for a session's GPU, or for each GPU of a Bench rental, among those that hold the GPU listener and cost no more than the highest price it is handed, the Price limit for a session's: the cheapest that has one free.
_Avoid_: Scheduler, allocator

**Bench rental**:
Every GPU the Bench rents for one remake of Recorded hearings, held to the owner's limits, recorded on the Home shelf, and always ended. When its quote passes a limit, it rents nothing and stops, saying which limit and by how much. It may hold several GPUs at once, and it ends itself when it has spent its quote.
_Avoid_: Bench GPU job, remake rental

**Rental record**:
The Bench's own note, on the Home shelf, of one Bench run's rentals: until when the run holds its GPUs, and each GPU it rented, on which Card, when it was asked for and when it was ended. Every run reads them all, to know which GPUs are still held and what the Bench's rentals have cost today, as RunPod bills hours late.
_Avoid_: Rental log, billing

**Price limit**:
The most the owner lets a GPU cost an hour. No Card above it is offered or started. The Front desk has one, and the Bench has its own for the GPUs it rents.
_Avoid_: Budget, cap

**Rental limit**:
The most one Bench rental may be quoted to cost to start.
_Avoid_: Budget, cap, Price limit

**Day limit**:
The most RunPod may have charged the account today, the new quote included, for a Bench rental to start. It counts every GPU on the account, sessions included, over RunPod's billing day; as RunPod bills hours late, the Bench's own rentals today, by price and time, count instead when they come to more.
_Avoid_: Daily budget, quota

**Away limit**:
How long the Host's Phone may be gone from a session before the session ends, 10 minutes. It covers everyone leaving too. The Host signing in again within it takes the Host's place back.
_Avoid_: Idle limit, timeout

### Choosing a Phone

**Background noise level**:
How loud a Phone is when nobody near it talks. Each person is transcribed from the Phone where their speech rises furthest above its own Background noise level.
_Avoid_: Quiet floor

**Loudness**:
How loud a Phone's audio is: measured from its audio at each beat of the Hearing grid, and judged by how far it rises above the Phone's own Background noise level, whether over a stretch of the session's clock or over one of its turns.
_Avoid_: Volume, energy

**Overheard**:
Speech a Phone hears from someone another Phone hears better. Every Phone is listened to, but each person is transcribed once, from the Phone chosen for them, so overheard speech is not kept.
_Avoid_: leak, echo, duplicate

**Overheard copy**:
A word the Transcript keeps more than once at the moment it was said, as when a second Phone overheard it and both kept it. The Bench counts them per Scenario, a check reported but not limited: transcribing each person once should leave none.
_Avoid_: duplicate

### Who said it

**Diarizer**:
The model that finds the turns in one Phone's audio: where one speaker starts talking and stops. It says where turns are, never who is talking; that comes from each turn's Voiceprint.
_Avoid_:

**Turn**:
One stretch of one speaker's talking without a break, as the Diarizer hears it on one Phone. Each turn is credited to a Temporary voice by how it sounds.
_Avoid_: Segment

**Voiceprint**:
How one person's voice sounded over a stretch of their speech, given for each of every Phone's Diarizer turns. Two voiceprints, from any Phones, can be compared for how alike the voices sound.
_Avoid_: Embedding, speaker vector

**Temporary voice**:
The app's guess, for this session only, at one person, told apart by how they sound, whichever Phones hear them. Every Saved line is said by one. A Temporary voice can be wrong, and the app forgets it after the session. A turn is credited to the Temporary voice it sounds like, by the Same-voice line, or else to a new one, and each voice grows steadier the more its person talks. Two voices are joined into one once their pooled speech clearly sounds alike, by the Joining line, and the Saved lines already shown in the one then change to the other.
_Avoid_: Voice (alone)

**Same-voice line**:
How alike two Voiceprints must be for the app to take them for one person's. A turn sounds like a Temporary voice only if its Voiceprint is at least this like the voice's.
_Avoid_: Threshold, cutoff

**Joining line**:
How alike two Temporary voices' pooled Voiceprints must be for the app to join them into one, stricter than the Same-voice line. Joining changes the voice of Saved lines already shown, never their words.
_Avoid_: Merge threshold

**Remembered voice**:
The voice of someone given a Voice name in one of a Group's sessions, kept with its name and recognised in that Group's later sessions. It is all a Group keeps. Joining a session is agreeing to be remembered; nobody is asked.
_Avoid_: Person, known person

**Voice name**:
A name someone gives, in a session, to a Temporary voice. Names go on voices only, never on a single Saved line.
_Avoid_: Label

### How the models hear

These words name parts of the app's current way of hearing (ADRs 121 and 120). They say what each part is, not how it must work; the ADRs hold today's approach and may be superseded.

**Listener**:
The models that hear every Phone and belong together: one speech model, one Diarizer and one voiceprint model. The GPU listener, the full-size set the app is tuned for, is the only Listener. Its fake, which hears a script in tests, and its Replay, which answers from a Recorded hearing for the Bench, sit beside the GPU listener.
_Avoid_: Engine, model (alone)

**Listening**:
The Listener's own rules, from what its models put out to what the Listener answers: cutting each Phone's audio into the Diarizer's steps, placing its frames on the session's clock, where turns start and end, which audio a turn's Voiceprint is taken from, and turning the speech model's ranked tokens into guesses. The GPU listener is Listening over the real models, and the Listener's fake is Listening over scripted ones (ADR 121). Listening has a version, raised by hand whenever its rules change what it answers, which makes every Recorded hearing stale (ADR 141).
_Avoid_: Listener core, decoder

**Models' seam**:
The port inside the Listener through which Listening asks its three models for their raw outputs: each Diarizer frame's chance of each speaker talking, the speech model's ranked tokens, and a Voiceprint for a stretch of audio. It has one adapter, the real models on a GPU, and one fake, scripted models; no test enters there (ADR 121).
_Avoid_: Model interface, backend

**Timeline**:
Every Phone's audio laid on the session's clock: it takes each Phone's Recording as it arrives, places it by the Clock match, keeps only the audio hearing may still need, and tells, for each beat of the Hearing grid, whether a Phone has reached it and what its window, Missing audio and levels are there. Where a beat falls in a Phone's audio never moves once given.
_Avoid_: Buffer, clock (alone)

**Hearing grid**:
The schedule of beats on the session's clock at which the speech model and the Diarizer hear every Phone, each beat placed in every Phone's audio by the Timeline. A beat is known by its place on the grid, counted from 1, and the Timeline alone says when it falls and which middle stretch of a Grid run's window is heard at it.
_Avoid_: Step, tick

**Beat**:
One beat of the Hearing grid, as one value the Timeline owns: its number, counted from 1, by which it is always known; its moment on the session's clock, where every Grid run at it has its window end; and its middle stretch, one grid spacing long, the part of each such window heard in its middle. One beat's middle stretch ends where the next one's starts, so together they cover the session's clock without gaps or overlaps.
_Avoid_: Step, tick, frame

**Grid run**:
One run of the speech model on its window at one beat of the Hearing grid. Its window is the stretch of a Phone's audio ending at that beat.
_Avoid_: Run (alone), pass

**Shared trip**:
One trip to the GPU at a beat of the Hearing grid, carrying the audio the Diarizer and voiceprint model are owed for every Phone, and the Grid runs of only the Phones chosen to be transcribed there.
_Avoid_: Batch, request, call

**Hearing task**:
The one task in each session that makes every Shared trip, one after another, from what the Phones' connections hand in. If it fails, such as when the Listener does, the session is lost and every Phone's connections are dropped (ADR 120).
_Avoid_: Worker, hearing loop

**Times heard**:
How many Grid runs hear each moment of a Phone's audio: the window's length divided by the Hearing grid's spacing. A setting.
_Avoid_: Re-runs, overlap

### What was said

**Live line**:
A line still being heard, shown without a name. It shows listening dots, then text, whose words become final as they are heard. The Live line lasts until its Saved line replaces it with the same words.
_Avoid_: Draft, partial, preview

**First shown**:
When a word, which may still change, first appears to a reader. How long after it is spoken is one of the delay limits (ADR 100); the other is when it becomes final.
_Avoid_: First guess, partial latency

**Erasure**:
Words a reader saw and then lost, as a share of the words that ended up final. 0 means nothing shown was ever taken back. The Bench measures it from what Stand-in Phones showed, held under ADR 100's 0.2 (ADR 143).
_Avoid_: Flicker, churn, jumpiness

**Saved line**:
One stretch of one person's speech, its audio and words, cut from one Recording at a pause, a change of speaker, the longest line length or Missing audio. Its words and edges never move; its Temporary voice changes only when two voices are joined.
_Avoid_: Line (alone), clip, segment

**Bubble**:
What readers see of one Temporary voice's speech: Saved lines in a row, cleaned and translated as one piece, up to where what they say naturally ends. Someone else's short words in between are a Bubble of their own.
_Avoid_: Reader view, reading, message, card

**Word statistics**:
How often words follow one another, read from a pinned word list, by which a Grid run's words are decoded from the speech model's kept guesses, so a guess that spells a likelier word wins over one the model was only a little surer of. It works after the models, on the session's CPU, so it replays from Recorded hearings (ADR 122).
_Avoid_: Language model, LM, n-gram

**Transcript**:
All of a session's Saved lines in order, each with its Temporary voice and when it was said. It is what the Bench scores against the Answer key.
_Avoid_: Output, log

### Checking quality

**Full checks**:
Every check the code must pass, including the tests. They take minutes and their speed depends on how busy the machine is. Unlike the **Bench**, they pass or fail a change.
_Avoid_: CI, the suite, scripts/check

**Fast checks**:
The **Full checks** without the tests: the lock files, format, lint and types (the Python's and the Phone page's), the Phone page building, layers, the Phone link's message types, the Front desk's freedom from machine-learning libraries and from what only tests and the Bench load, every GPU install asking for PyTorch's CUDA build, the tests' shape, GitHub's guard and the merge's wait outlasting every **Hang stop**, and every shell script passing shellcheck. They take seconds and give the same answer however busy the machine is.
_Avoid_: Quick checks, pre-push checks, smoke test

**Slow line**:
How long the tests may take in the **Full checks** before the run warns that they have grown. It is set from real runs on the machine whose run a merge waits for. Crossing it warns and never fails; the owner decides whether to trim the tests or, deliberately and with a new ADR, raise the line.
_Avoid_: Budget, time limit

**Hang stop**:
The much longer time at which a run of the tests is stopped and fails, because something is stuck rather than slow.
_Avoid_: Timeout, budget

On the Mac, runs of the tests take turns: a run waits, saying for which run, until no other is going, however each was started. Neither the **Slow line** nor the **Hang stop** counts the wait. Off the Mac there is no waiting.

**Bench**:
A tool for tuning the app while working on it. It plays Scenarios through the app and shows how each one's scores move, for someone to judge. It never passes or fails a change. Its own behaviour, such as its money rules, is held by tests that run its command on a tiny Test clip set made for the test (ADR 150); its scores are judged, never tested.
_Avoid_: Test suite, gate

**Quick look**:
A Bench run of the first Test clip of each Scenario, the same clips every time, for a hint of which way a change points while working. It is a full run's machinery over that smaller choice of clips, with the same Report, results file layout, Findings and Summary. It compares them with Main's newest result for those clips, as a full run does, kept by a full run or an earlier Quick look. Its Summary words each move as a hint and says how many Scenarios got better, never a real move. It never remakes or rents, and only a full Bench run judges a change.
_Avoid_: Smoke test, quick check, sanity run

**Measure**:
One thing the Bench scores a Test clip on, such as its headline score tcpWER, its Overheard copies, or First shown and Final: how long after a word is spoken a Phone first showed it, and first showed it final, Live lines included, typical and slowest (ADR 143). Erasure, how much of what Phones showed was later taken back, is scored on them too, and so are voice changes, how often a shown Saved line's voice changed per 100 Saved lines and how long after a line was first shown its voice last changed, reported but not limited (ADR 143). Each is kept for every Test clip and averaged for each Scenario, so every clip weighs the same, and one may be held to an ADR 100 limit, as First shown, Final, Erasure and cost are, which the Summary shows it beside, marking each Scenario's figure passed or broken by it, with no verdict across Scenarios (ADR 140).
_Avoid_: Metric, score type, stat

**Real move**:
A move in a Scenario's headline score, First shown or Final, between main and a branch played on the same Test clips, that is beyond what the Test clips can tell apart: the 95% confidence range of the per-clip difference, resampling whole clips, excludes no change (ADR 142). Only the headline, First shown and Final are marked; the other numbers are shown without a mark.
_Avoid_: Significant change, regression

**Scenario**:
A situation from real life, such as people talking over each other, that the Bench scores on its own and weighs the same as every other. Each is the Typical table with one hard thing turned up, or the Typical table itself. It holds many Test clips that each vary it.
_Avoid_: Kind, case, situation

**Typical table**:
The Scenario of an ordinary session, a full table talking in a quiet room, that every other Scenario departs from by one hard thing. A change that helps a hard Scenario but hurts this one shows up as a trade.
_Avoid_: Baseline, normal case

**Source meeting**:
A real meeting from a public collection, whose speakers' own headset audio the Bench keeps on each machine and composes Test clips from.
_Avoid_: Recorded speech, Recording

**Test clip**:
A piece of audio composed from the speech of Source meetings, spoken by a full table of people seated in a room and heard by several Phones lying anywhere on it, none belonging to anyone, with its Answer key. It is one variation of one Scenario, defined by its recipe and seed alone. Every Phone but the first gets a made-up offset and drift, which the Clock match must find as it would on live Phones.
_Avoid_: Case, moment

**Test clip set**:
The fixed, stored Test clips the Bench plays, with their Answer keys, composed from Source meetings only when someone deliberately remakes them. Every machine plays the identical set. Composing it sits outside Replaying. A test of the Bench makes a tiny one of its own (ADR 150).
_Avoid_: Corpus, fixtures

**Tuning clip set**:
A stored set of clips composed from Source meetings no Test clip uses, played only to tune values, never to judge a change. It is a few Typical table clips of the usual length, composed as the Test clip set is, from AMI sets none of whose people sit at any Test clip's table, and kept under its own fingerprint, so every machine tunes on the same clips. It is made only when someone deliberately asks, as `scripts/bench remake-tuning-set`, and its Recorded hearings are made once on rented GPUs within the owner's limits, as `scripts/bench remake-tuning-hearings`. Values are tried on it with `scripts/bench tune`, which replays it on the Mac at each value given, renting nothing, and reports each value's Measures and limits. No Bench run of the Test clips and no Quick look plays it, and it is never scored as the Test clips are or compared with main.
_Avoid_: Dev set, tuning corpus, held-out clips

**Test clip set remaking**:
Composing every Scenario's Test clips afresh from the Source meetings and keeping them as a new Test clip set, done only when someone deliberately asks for it, as `scripts/bench remake`. It sits outside Replaying; it can only move a score through the new set's fingerprint. It differs from remaking Recorded hearings, which a full Bench run does on rented GPUs for the Test clips of the set already kept whose hearings are stale, and which never changes the set: always say which of the two is meant.
_Avoid_: Recomposing, regenerating the set, remake (alone)

**Answer key**:
What was really said in a Test clip, by whom and when, word by word.
_Avoid_:

**Short reply**:
A turn of the Answer key lasting 1 s or less, such as "yes" or "right", most often dealt inside someone else's turn (ADR 140). Crediting by voice is weakest on them, so the Bench reports short-reply credit in every Scenario: the share of short replies whose words are all credited to their speaker's Temporary voice (ADR 142). Reported, not limited.
_Avoid_:

**Recorded hearing**:
What the models heard of one Test clip, kept on the Home shelf, so the Bench can replay it instead of running the models. Each Test clip may have several, one for each way of hearing it, such as main's and a branch's, and one for each kind of Card that heard it, so the Card noise can be measured. It goes stale when anything that changes what the models hear, or Listening's version, changes (ADR 141).
_Avoid_: Cache

**Hearings shelf**:
The one part of the Bench that knows where Recorded hearings sit on the Home shelf. It keeps a hearing unless one like it is already kept, says which ways of hearing are kept and when each was last kept, and finds the hearing a Test clip needs. It also keeps, beside each hearing, the Card that heard it and that Card's price, which the Bench needs for cost but the models do not; the GPU time each beat took, listening and transcribing apart, is kept in the hearing itself. It notes, for each branch, the ways of hearing that branch's side last played from. Clearing hearings after 30 days asks it what is kept and what each branch needs, and never reads a folder name itself.
_Avoid_: Hearing store, hearings folder

**Clearing hearings**:
Letting go, from the Home shelf, of each way of hearing that neither main nor an open branch has needed for 30 days, at the end of a full Bench run, by asking the Hearings shelf. Its rule sits outside Replaying.
_Avoid_: Garbage collection, pruning, cache eviction

**Side**:
Main's code or a branch's, played through a Bench run on the same Test clips. A branch's run plays its own side and compares it with main's, played now or taken from Main's newest result. Sides, one module inside Replaying, hands back both sides' scores.
_Avoid_: Version, variant, arm

**Main's newest result**:
Main's side of the newest full Bench run on the Mac that played main's code beside a branch, by `--with-main` or because no usable one existed, which a branch's run compares with instead of playing main again. A Bench run on main is refused, so main's side is always played beside a branch. A Quick look keeps and reuses its few clips of it the same way. A branch's own scores never count as main's. The Summary names the main commit it was played from and the titles of the commits main has gained since. It is used only when it was played on the same Test clip set and its results file is in the current layout, whose number the file carries, and lists the same Measures as the code reading it; otherwise the run plays main and says why. Spec #359 called it Main's kept scores; the code and docs say Main's newest result.
_Avoid_: Cache, baseline, Kept side

**Findings**:
What a Bench run found, a full run or a Quick look alike, worked out once from its scores: each Scenario's scores, each compared with main's, what got better or worse beyond what the Test clips can tell apart (never, on a Quick look), what wasn't scored and why, and the Bench bugs. The Report lays them out in the results file and the summary words them.
_Avoid_: Results, verdict

**Report**:
The folder a Bench run leaves on the Mac, a full run's or a Quick look's alike, named by when it started and its branch, and what it holds: a results file for agents, which records which Test clips the run chose, a plain-English summary for the owner, and the logs of each GPU its remake rented. A full run reads only full runs' Reports again later, for Main's newest result; a Quick look reads both.
_Avoid_: Run folder, output, results

**Mac**:
The machine a Bench command runs on, as the Bench sees it: the Home shelf it reaches, its Bench folder, shared by every checkout on it, where full runs and Quick looks take turns and keep their Reports, its own copies of Test clip sets, and its clock. A full Bench run and a Quick look each take it as one value.
_Avoid_: Local machine, host, environment

**Summary**:
A Bench run's or Quick look's account in plain English for the owner, kept in its Report beside the results file: a scoreboard per Scenario with no average across them, and nothing passing or failing.
_Avoid_: Report, results, verdict

