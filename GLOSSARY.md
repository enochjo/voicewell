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
The always-on website where people sign in and start a session. It serves the Phone page, starts a GPU for each session, points every Phone's page to that GPU, and ends the GPU afterwards. Until sign-in exists, only a Phone holding the Owner pass can start a session there.
_Avoid_: Website, server

**Guest's Phone**:
Any Phone in the session other than the Host's Phone. It joins by the Invite link without signing in or giving a name.
_Avoid_: Satellite phone

**Phone link**:
Both ends of everything the Phone page says to anyone, built from one definition: every Phone connection, the Session app's end and the Phone's, and every Phone page ask, the Front desk's end and the page's. It carries everything a Phone and the Session app say to each other, a Phone's audio included, and what a Phone arrives with: its Host pass or its invite. It also holds the one mechanism every ask is built by, a Front desk ask's too: reading an answer exactly, writing it, and answering it at its address, and the deploy gate, the one other ask the Front desk answers.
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
The languages the Host's Phone says will be spoken, which hold transcription to their scripts. They are what is heard, not what is read. While hearing is English only, they are English, set by the session itself.
_Avoid_:

**Reading language**:
The one language a reader reads a session in, chosen on their Phone from a short fixed list, each language named in its own script, and starting as the phone's own when it is on the list, otherwise English. A Reading language other than the spoken one is read as a translation, in Bubbles; the session translates once per Reading language in use, however many Phones read it.
_Avoid_: Target language, output language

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
One run's App log entries, kept together. A GPU runs one session and is then ended, so a session's run holds that session's entries and nothing else, getting ready included.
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
_Avoid_: Owner link, password

**Owner pass**:
The secret that lets the owner's Phone start a session at the Front desk until Accounts exist; a start without it is refused before any GPU is rented. It is temporary, replaced by sign-in, and has nothing to do with joining: Guests join by the Invite link without it. Changing it locks out every Phone holding the old one. It differs from a Host pass, which sends the Host's Phone into a session already started.
_Avoid_: Password, admin key, login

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
One of the three things the Front desk asks a session's GPU with the Shared secret: a Host pass, closing the session for an Ending, and how the session is going. Each has one address and the answers it may get, defined once for both sides in Renting, which hands each to the job the Session app offers for it. Each is built by the Phone link's one mechanism for every ask, and Renting lists them. There are three and no others.
_Avoid_: Endpoint, API

**Phone page ask**:
One thing the Phone page asks the Front desk, such as starting a session, with the answers it may get, defined once in the Phone link for both ends. It is the other direction from a Front desk ask.
_Avoid_: Endpoint, API, request, Front desk ask

**Deploy gate**:
The one question a merge asks the running Front desk before deploying it: is any session live or starting? Only a plain no lets the deploy go. It is an ask the Front desk answers, built by the Phone link's one mechanism for every ask and defined once in the Phone link beside the Phone page asks, though the Phone page never makes it. Its answer is one of two kinds: a session is live or starting, or none is. It is asked by one small command, which the account scripts use too to see that the domain reaches the Front desk.
_Avoid_: Busy check, health check, Phone page ask

**Boot token**:
What a session's GPU is handed when it is started, used once to fetch from the Front desk everything else it needs.
_Avoid_: Secret, credential

**Session GPUs**:
Renting's one way to reach the GPUs it rents for sessions: it gets a GPU just rented running its Session app, then makes the Front desk asks of it. A Front desk without it can't start sessions, and rents no GPU for one.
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
One kind of GPU on RunPod's own Secure machines, at one hourly price. Every GPU, a session's or a Bench remake's, is started on one.
_Avoid_: Offer, instance, pod type

**Card picker**:
What chooses the Card for every GPU rented, a session's and a Bench remake's alike: the cheapest Card that meets the Card rule and has one free, as RunPod offers them at that moment. When none is free, nothing is rented and nothing waits: a session doesn't start and the Host is told why, and a Bench remake stops.
_Avoid_: Scheduler, allocator

**Card rule**:
The conditions a Card must meet to be rented, set by the owner: on RunPod's Secure machines, no more than a set price an hour, enough memory for the build of hearing it will run, and made by NVIDIA. It names no Cards, so a Card RunPod adds or reprices is judged by it the moment it is offered. Changing it is a reviewed change to the code.
_Avoid_: Card list, allow list, whitelist

**Away limit**:
How long the Host's Phone may be gone from a session before the session ends, 10 minutes. It covers everyone leaving too. The Host signing in again within it takes the Host's place back. It is also the furthest a Recording's audio may jump ahead: a longer jump ends that Recording, as if its Phone had left, rather than filling it with Missing audio.
_Avoid_: Idle limit, timeout

### Who said it

**Background noise level**:
How loud a Phone is when nobody near it talks. Where two people talk at once on a Phone, its words go to whoever it hears furthest above its Background noise level compared with the other Phones hearing them then.
_Avoid_: Quiet floor

**Loudness**:
How loud a Phone's audio is: measured from its audio at each beat of the Hearing grid, and judged by how far it rises above the Phone's own Background noise level, whether over a stretch of the session's clock or over one of its turns.
_Avoid_: Volume, energy

**Diarizer**:
The model that finds the turns in one Phone's audio: where one speaker starts talking and stops. It says where turns are, never who is talking; that comes from each turn's Voiceprint.
_Avoid_:

**Turn**:
One stretch of one speaker's talking without a break, as the Diarizer hears it on one Phone. The speaker scorer credits each turn to a Temporary voice by how it sounds, asking it again at every beat while it goes on; once it has ended, its voice is fixed, changing only if its voice is joined into another.
_Avoid_: Segment

**Voiceprint**:
How one person's voice sounded over a stretch of their speech, given for each of every Phone's Diarizer turns. Two voiceprints, from any Phones, can be compared for how alike the voices sound.
_Avoid_: Embedding, speaker vector

**Temporary voice**:
The app's guess, for this session only, at one person, told apart by how they sound, whichever Phones hear them. Every Saved line is said by one. A Temporary voice can be wrong, and the app forgets it after the session. Each turn joins the Temporary voice, or another Phone's turn at the same moment, the speaker scorer finds it likeliest the same person as, if that clears the join dial; else it starts a new voice. Two people the Diarizer hears at the same moment on one Phone are never one voice. A voice is shown to readers only once one of its words is: a cough or a door makes a voice nobody sees. Each voice grows steadier the more its person talks. Two voices are joined into one by a Whole-voice join, and the Saved lines already shown in the smaller then change to the other.
_Avoid_: Voice (alone)

**Speaker scorer**:
The app's one question about who is talking: were these two stretches of speech said by the same person? It answers with a chance, learned from the Answer key of the Fitting clip set, weighing how alike the two sound with each Phone's room taken out (Room-removed likeness), how long since the voice last spoke, how likely the Diarizer finds someone else talking too, how much two Phones' turns overlap and how long the shorter stretch is. It asks it of a turn against each Temporary voice so far, and of a turn against another Phone's turn at the same moment, every beat, on the session's CPU.
_Avoid_: Speaker classifier, clustering

**Join dial**:
How likely, by the speaker scorer, a turn must be the same person as a Temporary voice, or as another Phone's turn at the same moment, to join it: 0.8. Below it, the turn starts a voice of its own, so the app splits one person in two rather than merge two people. Two whole voices are held to it too, in a Whole-voice join.
_Avoid_: Threshold, cutoff

**Whole-voice join**:
Two Temporary voices made one, later, once each holds at least 10 s of speech, counted across Phones, and a second question, asked of the two whole voices by their Room-removed likeness alone and learned from the Answer key like the speaker scorer, finds them the same person by the join dial; only while the smaller has spoken in the last 15 s, so lines read long ago don't change name. Two voices heard at the same moment on one Phone, or with different Voice names, are never joined. The smaller is joined into the other: its Saved lines on every Phone change voice, never their words.
_Avoid_: Merge, Joining line

**Room-removed likeness**:
How alike two stretches of speech sound once each Phone's room is taken out of each: what a Phone's microphone and spot in the room add to every voice it hears, as the average Voiceprint of every finished turn it heard so far, once it heard at least three. One person heard by a near Phone and a far one sounds more alike this way than by plain likeness. Until a Phone's room is known, plain likeness stands in. It is the speaker scorer's main input.
_Avoid_: Sub-mean, centred likeness

**Remembered voice**:
The voice of someone given a Voice name in one of a Group's sessions, kept with its name and recognised in that Group's later sessions. It is kept as soon as the voice is named and again as its person goes on talking, without waiting for the session to end. A session compares its Temporary voices with its own Group's Remembered voices only: a Temporary voice takes the name of the one it sounds likeliest, by the Recognising line, and keeps it for the session unless someone gives it another. Each Remembered voice names one Temporary voice at a time. It grows with the person's voice over sessions, from speech that passes the Updating line or that someone names. It is all a Group keeps. Joining a session is agreeing to be remembered; nobody is asked.
_Avoid_: Person, known person

**Recognising line**:
How alike a Temporary voice's pooled Voiceprint and a Remembered voice must be for the Temporary voice to take the Remembered voice's name.
_Avoid_: Match threshold, identification threshold

**Updating line**:
How alike a Temporary voice's pooled Voiceprint and the Remembered voice it took the name of must be for that session's speech to refresh the Remembered voice, stricter than the Recognising line, so a wrong match doesn't change who a Remembered voice sounds like.
_Avoid_: Enrolment threshold, update gate

**Voice name**:
A name someone gives, in a session, to a Temporary voice. Names go on voices only, never on a single Saved line. One Voice name is one person in a Group, whatever its capitals: a name the Group already remembers makes the voice that Remembered voice, the same name on two Temporary voices joins them, and a new name on a recognised voice corrects it, leaving the first Remembered voice as it was.
_Avoid_: Label

### How the models hear

These words name parts of the app's current way of hearing. They say what each part is; how each part works can change.

**Listener**:
The models that hear every Phone and belong together: one speech model, one Diarizer and one voiceprint model. The GPU listener, the full-size set the app is tuned for, is the only Listener. Its fake, which hears a script in tests, and its Replay, which answers from a Recorded hearing for the Bench, sit beside the GPU listener.
_Avoid_: Engine, model (alone)

**Listening**:
The Listener's own rules, from what its models put out to what the Listener answers: cutting each Phone's audio into the Diarizer's steps, placing its frames on the session's clock, where turns start and end, which audio a turn's Voiceprint is taken from, and turning the speech model's ranked tokens into guesses. The GPU listener is Listening over the real models, and the Listener's fake is Listening over scripted ones. Listening has a version, raised by hand whenever its rules change what it answers, which makes every Recorded hearing stale.
_Avoid_: Listener core, decoder

**Models' seam**:
The port inside the Listener through which Listening asks its three models for their raw outputs: each Diarizer frame's chance of each speaker talking, the speech model's ranked tokens, and a Voiceprint for a stretch of audio. It has one adapter, the real models on a GPU, and one fake, scripted models; no test enters there.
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
One trip to the GPU at a beat of the Hearing grid, carrying the audio the Diarizer and voiceprint model are owed for every Phone, and every Phone's Grid run, each transcribed.
_Avoid_: Batch, request, call

**Hearing task**:
The one task in each session that makes every Shared trip, one after another, from what the Phones' connections hand in. If it fails, such as when the Listener does, the session is lost and every Phone's connections are dropped.
_Avoid_: Worker, hearing loop

**Times heard**:
How many Grid runs hear each moment of a Phone's audio: the window's length divided by the Hearing grid's spacing. A setting.
_Avoid_: Re-runs, overlap

### What was said

**Live line**:
A line still being heard, shown without a name. It shows listening dots, then text: its final words, then, faint, the words picked at spots not yet final, which may still change. A spot's word becomes final once the Grid run that hears it in the middle of its window arrives, from any Phone, and never changes after. The Live line lasts until its Saved line replaces it with the same words.
_Avoid_: Draft, partial, preview

**First shown**:
When a word, which may still change, first appears to a reader. How long after it is spoken is one of the delay limits; the other is when it becomes final.
_Avoid_: First guess, partial latency

**Erasure**:
Words a reader saw and then lost, as a share of the words that ended up final. 0 means nothing shown was taken back. The Bench measures it from what Stand-in Phones showed, held under 0.2 for a reader of the spoken language only.
_Avoid_: Flicker, churn, jumpiness

**Saved line**:
One stretch of one person's speech, its words picked by the word scorer from what every Phone heard, cut at a pause, a change of speaker on the Phone its last word was taken from, the longest line length or Missing audio. Its words never change once final, but for a Drowned word replaced by its Guessed word. Its Temporary voice changes only when two voices are joined.
_Avoid_: Line (alone), clip, segment

**Bubble**:
What every reader sees of one Temporary voice's speech, from its first word until that voice pauses or the Bubble reaches its longest length, in the reader's own language. In translation it unfolds one **Clause** at a time, with the **Speaking cue** while the next is being said; nothing unfinished is shown. Each **Drowned word** shows as a grey "…" in its place, in every Reading language. Beneath it, in small text, are the words heard behind the clauses shown, so a reader can check the translation against what was said. It shows no name until its first Saved line. Someone else's words in between, however many, are a Bubble of their own and never end it. When two voices are joined, their Bubbles are rebuilt as if the voice had always been one: two that lie within a pause and the longest length of each other become one, highlighted for a moment, their shown clauses kept word for word in the order said, but that a mark doubled where they meet shows once.
_Avoid_: Reader view, reading, message, card

**Clause**:
A short stretch of a **Bubble**'s final words, shown to a reader in translation as finished words of their language with its own ending, in the speaker's order. It shows when the next clause starts, its sentence ends, or its speaker's Bubble has ended and their words are saved, and changes after only if its meaning was wrong. Neighbouring clauses whose translations repeat each other are shown as one.
_Avoid_: Segment, chunk, piece, sentence (it is often less than one)

**Speaking cue**:
A pulsing "• • •" in a reader's **Bubble** while it has words heard but not yet shown in a **Clause** that can still show.
_Avoid_: Typing dots, listening dots (those are the Live line's), placeholder

**Drowned word**:
A **spot** of one person's speech where the word scorer finds a word was said but none heard there likely, as when someone else talked over it or every Phone was unsure. It is shown in its place in that person's words as a grey "…" to every reader, in their Bubble, until a **Guessed word** replaces it, and stays a "…" if none does; the translation keeps each "…" where its word goes in the Reading language, never translating it away or filling it in. A **Guessed word** fills it in a translation only where exactly one "…" stands for it. It keeps each **candidate** heard there with the word scorer's chance of it, and the chance nothing was said, for a guess to be made from. The Bench counts it as no word, in a translated Bubble as in the Spoken language. It differs from **Missing audio**, where a Phone's sound never arrived.
_Avoid_: Gap (alone), unknown word, garbled word

**Guessed word**:
A word Haiku puts in place of a **Drowned word**, once its Bubble has ended and the 10 s after it have been heard, from that Bubble's words, each **candidate** heard there with the word scorer's chance, and what was said in the 2 minutes before and the 10 s after. It replaces the "…" in the Bubble and the Saved line, and, once its **Clause** is shown, in each translation as a word of that Reading language, every word around it as it was, and is always marked guessed, shown in square brackets such as "[hall]" or "[강당]", never passing as heard. Putting it into a Reading language is not a **Translation ask**. A guess that nothing was said there, or no guess at all, leaves the "…". The Bench counts it as a word, and reports how often guesses were right.
_Avoid_: Filled-in word, inferred word, correction

**Word scorer**:
The app's one question about which words were said: within one person's words, as the speaker scorer splits them, is this **candidate** what was really said at this **spot**? It answers each with a chance, learned from the Answer key of the Fitting clip set, weighing how many Grid runs and Phones heard the word, how sure the speech model was, how much more this person's Phones heard it than another person's at the same moment, and for "…" how sure the surest word heard was and how likely the Diarizer found two people talking at once. It shows the likeliest at each spot, on the session's CPU, and never decides who said it.
_Avoid_: Word classifier, word picker

**Spot**:
A place in one person's speech where a word may have been said: the words every Phone's Grid runs heard there, of that person's turns, lined up by when they were said. Two people talking at once have spots of their own and never share one. At each spot the word scorer shows one thing: a word, nothing, or a **Drowned word**.
_Avoid_: Slot, position, alignment column

**Candidate**:
One answer to what was said at a **spot**: each word heard there, by any Phone's Grid run, its top text or a runner-up, once per spelling; "nothing said here"; and "…", a word was said but none of these. The word scorer gives each a chance and shows the likeliest, "…" nudged up, so an honest gap beats a confident wrong word. Its chances are learned from the Answer key of the Fitting clip set, on the voices the speaker scorer makes of it: a word is right where that voice's person said it, but a word said once is right in only one of their voices, the one whose Grid runs heard it best, and "nothing said here" in the rest, so a person split in two never has a word shown twice (#717; spec #709's "said by the row's person" made both copies right and taught the scorer to show "…" for the spare one).
_Avoid_: Hypothesis, option

**Word statistics**:
How often words follow one another, read from a pinned word list, by which a Grid run's words are decoded from the speech model's kept guesses, so a guess that spells a likelier word wins over one the model was only a little surer of. It works after the models, on the session's CPU, so it replays from Recorded hearings.
_Avoid_: Language model, LM, n-gram

**Transcript**:
All of a session's Saved lines in order, each with its Temporary voice and when it was said. It is what the Bench scores against the Answer key.
_Avoid_: Output, log

### Checking quality

**Checks**:
Every rule the code must pass without running a test. They take seconds and give the same answer however busy the machine is. Every push runs them.
_Avoid_: Fast checks, quick checks, pre-push checks, smoke test

**Tests**:
Every kept test, run together as one timed run. They take minutes and their speed depends on how busy the machine is. GitHub runs them on every pull request, and while the owner has them switched on, they must pass before a merge to main. Unlike the **Bench**, they pass or fail a change.
_Avoid_: Full checks, CI, the suite

**Slow line**:
How long the **Tests** may take before the run warns that they have grown. It is set from real runs on the machine whose run a merge waits for. Crossing it warns and never fails; the owner decides whether to trim the tests or, deliberately and with a new ADR, raise the line.
_Avoid_: Budget, time limit

**Hang stop**:
The much longer time at which a run of the tests is stopped and fails, because something is stuck rather than slow.
_Avoid_: Timeout, budget

On the Mac, runs of the tests take turns: a run waits, saying for which run, until no other is going, however each was started. Neither the **Slow line** nor the **Hang stop** counts the wait. Off the Mac there is no waiting.

**Bench**:
A tool for tuning the app while working on it. It plays Scenarios through the code of the checkout it runs in and keeps each one's scores, for an agent to set beside an earlier run's and someone to judge. It never passes or fails a change. Its own behaviour is held by tests that run its command on a tiny Test clip set made for the test; its scores are judged, never tested.
_Avoid_: Test suite, gate

**Bench stage**:
One of the Bench's four steps, in the order its work flows: 1 Test clip set remaking, run as `scripts/bench remake`; 2 Hearings remaking, as `scripts/bench remake-hearings`; 3 the Bench run, as `scripts/bench`; 4 its Report, written by the Bench run. Only stage 2 rents a GPU.
_Avoid_: Phase, step, pipeline

**Quick look**:
The only kind of Bench run: the first 3 Test clips of each Scenario not Resting, the same clips every time, for a reading on a change in a few minutes. A translated Quick look plays the Typical table's 3 alone. It never rents.
_Avoid_: Smoke test, quick check, sanity run, full run

**Watching**:
Showing, in step with a Phone's Recording, what the Phone page showed during one Test clip of the newest Bench run, beside the Answer key and the clip's Measures. Run as `scripts/bench watch`, it shows English clips from the newest Bench run and Korean ones from the newest translated run, naming the run's date and branch; it plays nothing.
_Avoid_: Replay, playback, viewer, demo

**Intestines**:
The key moments inside the app during one Test clip of a Bench run, each at its moment on the session's clock: what was heard, each word the word scorer picked with its chance, a turn found and the Temporary voice it was credited to, voices joined or recognised, a Saved line cut and why, translation asked and answered, and what each Phone was sent. Watching shows them between the Phone page's screen and the Answer key. They leave out the plumbing beneath, such as the Clock match and Shared trips.
_Avoid_: Trace, debug log, internals, developer view

**Measure**:
One thing the Bench scores a Test clip on, such as its headline score tcpWER, its Overheard copies (words shown more than once at the moment they were said), or First shown and Final: how long after a word is spoken a Phone first showed it, and first showed it final, Live lines included, typical and slowest. Erasure, how much of what Phones showed was later taken back, is scored on them too, and so are voice changes, how often a shown Saved line's voice changed per 100 Saved lines and how long after a line was first shown its voice last changed, reported but not limited. So are renamings, kept apart from Erasure: how many Saved lines and words a join of two voices renamed, per 100, and how long after a line was said, typically and at the slowest. So is guessing: the share of **Guessed words** that were what was really said, and the wrong ones for each word said, kept apart from misheard words shown as heard, which look sure, all reported but not limited; a run read as heard guesses with Haiku, as the app does, and translates nothing. When a run translates, its reader is scored by what they understood, clause by clause, on **Understood at**, **Misleading shown**, **Misled for**, **Rewordings** and **Lost, wrong and invented**, the first two limited, and by **Translation closeness** and **Translation asks**; their First shown, Final and Erasure are not scored. The **Judge**'s use of the owner's subscription is reported too. Each is kept for every Test clip and for each Scenario, the headline as the share of all the Scenario's words that came out wrong, and one may be held to a limit, as First shown, Final and Erasure are in a run read as heard, which the Summary shows it beside, marking each Scenario's figure passed or broken by it, with no verdict across Scenarios.
_Avoid_: Metric, score type, stat

**Translation closeness**:
A Measure of how close, by chrF, a reader's final translation came to the Test clip's reference translation: Claude Opus's plain, faithful Korean of the Answer key's words, what was really said, asked through Claude Code on the owner's subscription. It is made once per Test clip, checked to be Korean, and kept on the Home shelf beside the Test clip set; a clip whose reference came back not Korean, or not at all, has its closeness Unscored (#532). It shows what hearing and translating live lose together. Beside it is the all-at-once ceiling: Haiku's Korean of the Answer key's words translated all at once, scored against the same reference, the best live translation can expect (#533). Between them is the live translation of the true words: the Answer key's words played into Bubbles as they were said and translated live by Haiku as in a session, scored against the same reference (#534). The whole system below it is what hearing loses; it below the ceiling, what translating live loses. It is compared with no human translation, and is reported, not limited. It under-rates Korean kept in the speaker's English order, as the reference is written in Korean's own; the Measures of meaning, judged clause by clause, carry no such bias.
_Avoid_: Translation quality, accuracy, BLEU

**Translation ask**:
One time a **Bubble**'s final words not yet translated are sent to Haiku to translate into one **Reading language**, whether or not its answer is ever shown. Putting a **Guessed word** into a Reading language is not one. The Bench reports them per minute of speech, beside the share whose answer arrived but no reader saw, both reported, not limited. An answer that failed or came too late is not counted unseen.
_Avoid_: Haiku call, API call, translation request

**Judged clause**:
One short stretch of what was really said in a Test clip, made once from its Answer key with the key questions a reader who understood it could answer, and kept beside the Test clip set. The Bench's Measures of meaning count and time these, not the **Clauses** a reader was shown.
_Avoid_: Clause (alone, that is what readers see), sentence, unit

**Judge**:
Claude Opus, asked through Claude Code on the owner's subscription, never with the API key, which reads what a reader in translation was shown, or the best case's translation, and answers each **Judged clause**'s key questions from it. Its use on each run is shown in the dollars Claude Code reports, not billed, reported, not limited.
_Avoid_: Grader, evaluator, scorer (the Word and Speaker scorers are something else)

**Understood at**:
How long after a **Judged clause** was said a reader's screen first answered its key questions rightly, and kept doing so to the end, typically and for the slowest one in ten. A clause never understood has no time and counts as lost or wrong. Limited to 3 s and 6 s.
_Avoid_: Latency, time to translation

**Misleading shown**:
How many **Judged clauses** in 100 a reader's screen at some moment answered wrongly, whether still wrong at the end or later put right, shown beside "of which put right". Limited to under 5.
_Avoid_: Wrong rate, hallucination rate

**Misled for**:
How long a reader was told wrongly about a **Judged clause** that was later put right, from when it was first shown wrong until it was put right. A clause still wrong at the end, or lost, was never put right and has no time here. Reported, not limited.
_Avoid_: Wrong time, misleading duration

**Rewording**:
A change that takes away words of a translation already on a reader's screen but changes no **Judged clause**'s key answers, counted once however many clauses it touches, and only if every clause it touches was understood before it. Words only added, or moved into another Bubble, are none. Reported per 100 Judged clauses, not limited.
_Avoid_: Flicker, churn, erasure (that is the spoken-language reader's)

**Lost, wrong and invented**:
Of a reader in translation's final translation: how many **Judged clauses** in 100 it never says, so they were lost, or says wrongly, and how many things per 100 Judged clauses it says that nobody said. Each is shown beside its best case, Opus's all-at-once translation of the Answer key judged through the same key questions, kept once per Test clip. Reported, not limited.
_Avoid_: Recall, precision, accuracy

**Scenario**:
A situation from real life, such as people talking over each other, that the Bench scores on its own and weighs the same as every other. Each is the Typical table with one hard thing turned up, or the Typical table itself. It holds many Test clips that each vary it.
_Avoid_: Kind, case, situation

**Resting Scenario**:
A Scenario kept whole in the Test clip set, recipe and clips alike, that the Bench doesn't play until the owner brings it back. Not deleted, and not part of any score while it rests.
_Avoid_: Deleted, disabled, skipped Scenario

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
The fixed, stored Test clips the Bench plays, with their Answer keys, composed from Source meetings only when someone deliberately remakes them. Every machine plays the identical set. Composing it sits outside the Bench run. A test of the Bench makes a tiny one of its own.
_Avoid_: Corpus, fixtures

**Test clip set remaking**:
Composing every Scenario's Test clips afresh from the Source meetings and keeping them as a new Test clip set, done only when someone deliberately asks for it, as `scripts/bench remake`. It sits outside the Bench run; it can only move a score through the new set's fingerprint. Not to be confused with Hearings remaking.
_Avoid_: Recomposing, regenerating the set, remake (alone)

**Hearings remaking**:
Making Recorded hearings, on a rented GPU, for the Test clips of the set already kept whose hearings are missing or stale, as `scripts/bench remake-hearings`. It never changes the set. It differs from Test clip set remaking: always say which of the two is meant.
_Avoid_: Recording, remake (alone)

**Answer key**:
What was really said in a Test clip, by whom and when, word by word.
_Avoid_:

**Short reply**:
A turn of the Answer key lasting 1 s or less, such as "yes" or "right", most often dealt inside someone else's turn. Crediting by voice is weakest on them, so the Bench reports short-reply credit in every Scenario: the share of short replies whose words are all credited to their speaker's Temporary voice. Reported, not limited.
_Avoid_:

**Recorded hearing**:
What the models heard of one Test clip, kept on the Home shelf, so the Bench can replay it instead of running the models. Each Test clip may have several, one for each way of hearing it, such as before and after a change to what the models hear, each heard on one kind of Card, whichever heard it first. It goes stale when anything that changes what the models hear, or Listening's version, changes.
_Avoid_: Cache

**Candidate build**:
A named way of hearing the Bench can record and replay beside today's, to measure a change before adopting it: the speech model's size (3B today, or 7B or 1B), and the beat (2 s today, or 1 s or 0.5 s). Separation, two voices pulled apart where the Diarizer hears two people at once, was a candidate build; it lost on every Scenario (#549) and lives on the branch `spec-531-545-separation`. Each candidate's Recorded hearings sit under its own way of hearing, so today's keep replaying. A session hears as today's build.
_Avoid_: Variant, experiment

**Hearings shelf**:
The one part of the Bench that knows where Recorded hearings sit on the Home shelf. It keeps a hearing unless one like it is already kept, says which ways of hearing are kept and when each was last kept, and finds the hearing a Test clip needs. It also keeps, beside each hearing, the Card that heard it, which a Bench run's results name for each Test clip; the GPU time each beat took, listening and transcribing apart, is kept in the hearing itself.
_Avoid_: Hearing store, hearings folder

**Findings**:
What a Bench run found, worked out once from its scores: each Scenario's scores, each limit it passes or breaks, and what wasn't scored and why. The Report lays them out in the results file and the summary words them.
_Avoid_: Results, verdict

**Report**:
The folder a Bench run leaves on the Mac, named by when it started and its branch, and what it holds: a results file for agents, which records which Test clips the run chose, a plain-English summary for the owner, and what each Phone was sent during each Test clip, with its Intestines, which Watching shows. Agents compare two runs by reading their results files; the Bench reads a Report back only to show it in Watching.
_Avoid_: Run folder, output, results

**Mac**:
The machine a Bench command runs on, as the Bench sees it: the Home shelf it reaches, its Bench folder, shared by every checkout on it, where Bench runs take turns and keep their Reports, its own copies of Test clip sets, and its clock. A Bench run takes it as one value.
_Avoid_: Local machine, host, environment

**Summary**:
A Bench run's or Quick look's account in plain English for the owner, kept in its Report beside the results file: a scoreboard per Scenario with no average across them, and nothing passing or failing.
_Avoid_: Report, results, verdict

