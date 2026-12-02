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
Both ends of everything the Phone page says to anyone, built from one definition: every Phone connection, the Session app's end and the Phone's, and every Phone page ask, the Front desk's end and the page's. It carries everything a Phone and the Session app say to each other, a Phone's audio included, and what a Phone arrives with: its Host pass or its invite. It also holds the one mechanism every ask is built by, a Front desk ask's too: reading an answer exactly, writing it, and answering it at its address (ADR 80).
_Avoid_: Wire, protocol, messages module

**Phone connection**:
One live link from a Phone's page to the Session app, either its text connection or its audio connection; it belongs to the Phone link.
_Avoid_: Socket, websocket

**Stand-in Phone**:
A Phone played by code instead of a person, joining a session through the Phone link exactly as a Phone page does, in memory; the session tests and the Bench use it. It differs from a Simulated Phone, which only describes a Phone and connects to nothing: a Stand-in Phone plays it.
_Avoid_: Fake Phone, simulated Phone

**Simulated Phone**:
A short description of how one Phone behaves, which a Stand-in Phone plays through a session: what it hears on its own clock, its offset and drift, when it taps, its gaps of Missing audio, its stalls, when it leaves, and how quickly it answers timing checks. Each Phone in a Test clip is one, and a session test describes its Phones the same way, so the Bench and the tests play Phones alike.
_Avoid_: Phone script, Phone description, fake Phone

**Played table**:
Named Simulated Phones played by Stand-in Phones through one whole session, put together as every session is and on the stepped clock, with who heard what given back by each Phone's name. The session tests and the Bench play Phones this one way, and no deployed program loads it.
_Avoid_: Table run, playback, simulation

**Phone recorder**:
The part of a Phone's page that holds its mic and hands the Phone link everything it hears in a session. It records only once the person taps.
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
Everything one Phone hears in a session, kept as one audio file.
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
One run's App log entries, kept together. A GPU runs one session and is then ended (ADR 26), so a session's run holds that session's entries and nothing else, getting ready included.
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
One of the three things the Front desk asks a session's GPU with the Shared secret: a Host pass, closing the session for an Ending, and how the session is going. Each has one address and the answers it may get, defined once for both sides in Renting, which hands each to the job the Session app offers for it. Each is built by the Phone link's one mechanism for every ask, and Renting lists them (ADR 80). There are three and no others.
_Avoid_: Endpoint, API

**Phone page ask**:
One thing the Phone page asks the Front desk, such as starting a session, with the answers it may get, defined once in the Phone link for both ends. It is the other direction from a Front desk ask.
_Avoid_: Endpoint, API, request, Front desk ask

**Deploy gate**:
The one question a merge asks the running Front desk before deploying it: is any session live or starting? Only a plain no lets the deploy go. It is defined once, in the Front desk's startup, and asked by one small command, which the account scripts use too to see that the domain reaches the Front desk.
_Avoid_: Busy check, health check, Phone page ask

**Boot token**:
What a session's GPU is handed when it is started, used once to fetch from the Front desk everything else it needs.
_Avoid_: Secret, credential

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
What chooses a Card for a session's GPU, or for each GPU of a Bench rental, among those that hold the GPU listener and cost no more than the Price limit: the cheapest that has one free.
_Avoid_: Scheduler, allocator

**Bench rental**:
Every GPU the Bench rents for one job, a remake of Recorded hearings or the install trial, held to the owner's limits, recorded on the Home shelf, and always ended. It may hold several GPUs at once, and it ends itself when it has spent its quote.
_Avoid_: Bench GPU job, remake rental

**Rental record**:
The Bench's own note, on the Home shelf, of one Bench run's rentals: until when the run holds its GPUs, and each GPU it rented, on which Card, when it was asked for and when it was ended. Every run reads them all, to know which GPUs are still held and what the Bench's rentals have cost today, as RunPod bills hours late.
_Avoid_: Rental log, billing

**Price limit**:
The most the owner lets a GPU cost an hour. No Card above it is offered or started. The Front desk has one, and the Bench has its own for the GPUs it rents.
_Avoid_: Budget, cap

**Rental limit**:
The most one Bench rental may be quoted to cost and still start without the owner's yes.
_Avoid_: Budget, cap, Price limit

**Day limit**:
The most RunPod may have charged the account today, the new quote included, for a Bench rental to start without the owner's yes. It counts every GPU on the account, sessions included, over RunPod's billing day; as RunPod bills hours late, the Bench's own rentals today, by price and time, count instead when they come to more.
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
The app's guess, for this session only, at one person, told apart by how they sound, whichever Phones hear them. Every Saved line is said by one. A Temporary voice can be wrong, and the app forgets it after the session.
_Avoid_: Voice (alone)

**Remembered voice**:
The voice of someone given a Voice name in one of a Group's sessions, kept with its name and recognised in that Group's later sessions. It is all a Group keeps. Joining a session is agreeing to be remembered; nobody is asked.
_Avoid_: Person, known person

**Voice name**:
A name someone gives, in a session, to a Temporary voice. Names go on voices only, never on a single Saved line.
_Avoid_: Label

### How the models hear

These words name parts of the app's current way of hearing (ADRs 13, 23, 78). They say what each part is, not how it must work; the ADRs hold today's approach and may be superseded.

**Listener**:
The models that hear every Phone and belong together: one speech model, one Diarizer and one voiceprint model. The GPU listener, the full-size set the app is tuned for, is the only Listener. Its fake, which hears a script in tests, and its Replay, which answers from a Recorded hearing for the Bench, sit beside the GPU listener.
_Avoid_: Engine, model (alone)

**Timeline**:
Every Phone's audio laid on the session's clock: it takes each Phone's Recording as it arrives, places it by the Clock match, keeps only the audio hearing may still need, and tells, for each beat of the Hearing grid, whether a Phone has reached it and what its window, Missing audio and levels are there. Where a beat falls in a Phone's audio never moves once given.
_Avoid_: Buffer, clock (alone)

**Hearing grid**:
The schedule of beats on the session's clock at which the speech model and the Diarizer hear every Phone, each beat placed in every Phone's audio by the Timeline.
_Avoid_: Step, tick

**Grid run**:
One run of the speech model on its window at one beat of the Hearing grid. Its window is the stretch of a Phone's audio ending at that beat.
_Avoid_: Run (alone), pass

**Shared trip**:
One trip to the GPU at a beat of the Hearing grid, carrying the audio the Diarizer and voiceprint model are owed for every Phone, and the Grid runs of only the Phones chosen to be transcribed there.
_Avoid_: Batch, request, call

**Times heard**:
How many Grid runs hear each moment of a Phone's audio: the window's length divided by the Hearing grid's spacing. A setting.
_Avoid_: Re-runs, overlap

### What was said

**Live line**:
A line still being heard, shown without a name. It shows listening dots, then text, whose words become final as they are heard. The Live line lasts until its Saved line replaces it with the same words.
_Avoid_: Draft, partial, preview

**First shown**:
When a word, which may still change, first appears to a reader. How long after it is spoken is one of the delay limits (ADR 76); the other is when it becomes final.
_Avoid_: First guess, partial latency

**Erasure**:
Words a reader saw and then lost, as a share of the words that ended up final. 0 means nothing shown was ever taken back.
_Avoid_: Flicker, churn, jumpiness

**Saved line**:
One stretch of one person's speech, its audio and words, cut from one Recording at a pause, a change of speaker, the longest line length or Missing audio. Its edges never move.
_Avoid_: Line (alone), clip, segment

**Bubble**:
What readers see of one Temporary voice's speech: Saved lines in a row, cleaned and translated as one piece, up to where what they say naturally ends. Someone else's short words in between are a Bubble of their own.
_Avoid_: Reader view, reading, message, card

**Transcript**:
All of a session's Saved lines in order, each with its Temporary voice and when it was said. It is what the Bench scores against the Answer key.
_Avoid_: Output, log

### Checking quality

**Full checks**:
Every check the code must pass, including the tests and the Phone page's journeys. They take minutes and their speed depends on how busy the machine is. Unlike the **Bench**, they pass or fail a change.
_Avoid_: CI, the suite, scripts/check

**Fast checks**:
The **Full checks** without the tests and journeys: the lock files, format, lint and types (the Python's and the Phone page's), layers, the Phone link's message types, the Front desk's freedom from machine-learning libraries, every GPU install asking for PyTorch's CUDA build, and the tests' shape. They take seconds and give the same answer however busy the machine is.
_Avoid_: Quick checks, pre-push checks, smoke test

**Slow line**:
How long the tests, and separately the journeys, may take in the **Full checks** before the run warns that they have grown. It is set from real runs on the machine whose run a merge waits for. Crossing it warns and never fails; the owner decides whether to trim the tests or, deliberately and with a new ADR, raise the line.
_Avoid_: Budget, time limit

**Hang stop**:
The much longer time at which a run of the tests, or of the journeys, is stopped and fails, because something is stuck rather than slow.
_Avoid_: Timeout, budget

**Journey**:
One thing a person does on the Phone page, tapped through start to finish by a test, in Safari's engine on an iPhone's screen and in Chrome's engine on an Android phone's screen. Its screenshots are what the owner reviews between checkpoints.
_Avoid_: Phone page check, end-to-end test, UI test

**Bench**:
A tool for tuning the app while working on it. It plays Scenarios through the app and shows how each one's scores move, for someone to judge. It never passes or fails a change. Its own behaviour, such as its money rules, is held by tests that run its command on a tiny Test clip set made for the test (ADR 70); its scores are judged, never tested.
_Avoid_: Test suite, gate

**Quick look**:
A Bench run of the first Test clip of each Scenario, the same clips every time, for a hint of which way a change points while working. It shows how many of those clips got better, never a real move, and only a full Bench run judges a change.
_Avoid_: Smoke test, quick check, sanity run

**Measure**:
One thing the Bench scores a Test clip on, such as its headline score tcpWER, its Overheard copies or speed; ADR 76 adds more. Each is kept for every Test clip and averaged for each Scenario, so every clip weighs the same.
_Avoid_: Metric, score type, stat

**Real move**:
A move in a Scenario's headline score or speed, between main and a branch played on the same Test clips, that is beyond what the Test clips can tell apart: the 95% confidence range of the per-clip difference, resampling whole clips, excludes no change (ADR 66). Only the headline and speed are marked; the other numbers are shown without a mark.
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
The fixed, stored Test clips the Bench plays, with their Answer keys, composed from Source meetings only when someone deliberately remakes them. Every machine plays the identical set. A test of the Bench makes a tiny one of its own (ADR 70).
_Avoid_: Corpus, fixtures

**Answer key**:
What was really said in a Test clip, by whom and when, word by word.
_Avoid_:

**Recorded hearing**:
What the models heard of one Test clip, kept on the Home shelf, so the Bench can replay it instead of running the models. Each Test clip may have several, one for each way of hearing it, such as main's and a branch's, and one for each kind of Card that heard it, so the Card noise can be measured. It goes stale when anything that changes what the models hear changes (ADRs 46 and 68).
_Avoid_: Cache

**Hearings shelf**:
The one part of the Bench that knows where Recorded hearings sit on the Home shelf. It keeps a hearing unless one like it is already kept, says which ways of hearing are kept and when each was last kept, and finds the hearing a Test clip needs. It also keeps, beside each hearing, the Card that heard it, that Card's price and the GPU time it took, which the Bench needs for cost but the models do not. It notes, for each branch, the ways of hearing that branch's side last played from. Clearing hearings after 30 days asks it what is kept and what each branch needs, and never reads a folder name itself.
_Avoid_: Hearing store, hearings folder

**Clearing hearings**:
Letting go, from the Home shelf, of each way of hearing that neither main nor an open branch has needed for 30 days, at the end of a full Bench run, by asking the Hearings shelf. Its rule sits outside Replaying, so changing it changes no side's label.
_Avoid_: Garbage collection, pruning, cache eviction

**Main's kept scores**:
The scores of a past Bench run's side, main's or a branch's, that a later run shows as main's instead of playing main again, because main's code that the play used, its library versions and the Test clip set are all the same as that side's were.
_Avoid_: Cache, baseline

**Report**:
The folder a Bench run or Quick look leaves on the Mac, named by when it started and its branch, and what it holds: a results file for agents, a plain-English summary for the owner, and the logs of each GPU its remake rented. Only a full run's Report is read again later, for Main's kept scores; a Quick look's never is.
_Avoid_: Run folder, output, results

**Summary**:
A Bench run's or Quick look's account in plain English for the owner, kept in its Report beside the results file: a scoreboard per Scenario with no average across them, and nothing passing or failing.
_Avoid_: Report, results, verdict

**Install trial**:
A Bench rental run by hand that proves the GPU listener's three models install and load together on a real GPU, and reports how long each step took. It is never part of the Full checks.
_Avoid_: GPU smoke test, install check
