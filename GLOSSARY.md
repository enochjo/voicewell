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

**People list**:
Everyone heard in a session, by **Voice name** or as a **Temporary voice**. A reader can follow one person there.
_Avoid_: People filter, participants, attendees

**Group**:
A named set of people who usually meet together, shared by the **Accounts** invited into it. Each session is held for one Group, and its **Remembered voices** carry over between sessions.
_Avoid_: Team, room, workspace

**Spoken languages**:
The languages the **Phones** in a session say they speak. They change as a **Phone** joins, leaves or changes its "I speak", and only speech after the change follows them.
_Avoid_:

**Reading language**:
The one language a reader reads a session in, chosen on their **Phone** as "I speak". Speech in it is shown as heard; speech in any other language is translated into it, except speech in a language no one chose to speak, which is shown as heard.
_Avoid_: Target language, output language

**Language pair**:
The one spoken language and one **Reading language** a **Bench** reading plays, such as Korean read in English. A session of n **Spoken languages** has n·(n−1).
_Avoid_: Direction, language combination

**Recording**:
Everything one **Phone** hears in a session, kept as one audio file.
_Avoid_: Track, stream

**Home shelf**:
The store of files on Tigris kept between sessions: each **Group**'s **Remembered voices**, the app's logs, and the **Bench**'s **Test clip sets** and **Recorded hearings**.
_Avoid_: Remote shelf, backup shelf, storage volume, bucket

**Away limit**:
How long the **Host**'s Phone may be gone before the session ends: 10 minutes.
_Avoid_: Idle limit, timeout

### Starting a session

**Invite link**:
The link a **Host** shares so people in the room can join a session as **Guests**. It is new for each session.
_Avoid_: Join link, guest link

**Owner pass**:
The secret that lets the owner's **Phone** start a session at the **Front desk** until sign-in exists.
_Avoid_: Password, admin key, login

**Host pass**:
The secret that lets the starting **Phone** into its session as **Host**, once.
_Avoid_: Host token, admin link

**Host mark**:
What the starting **Phone** keeps so it gets back in as **Host** after a reload. It is sent only to the **Front desk**, to get back in as **Host**, and works only for that session. It is never shared or put in a link.
_Avoid_: Host cookie, Host token

**Shared secret**:
The secret the **Front desk** and one session's GPU share, so each knows the other is real. It is new for each session and dies with it.
_Avoid_: Boot token, API key

**Session address**:
The one fixed web address, session.voicewell.stream, where every **Phone** reaches the session running now. A tunnel carries it to the session's GPU.
_Avoid_: GPU address, session URL

**Session key**:
The Tigris key every session's GPU holds. It reaches only the **Remembered voices** of all **Groups** on the **Home shelf**, never the **Bench**'s files or the logs.
_Avoid_: GPU key, voices key

**Session app**:
The app a session runs in, on the GPU rented for it.
_Avoid_: Server, backend

### Accounts and credits

**Account**:
Someone signed in at the **Front desk** with Google. It belongs to its **Groups** and has its own **Credits**.
_Avoid_: User, profile, login

**Host**:
The **Account** that started a session, which pays for it from its **Credits**.
_Avoid_: Owner (the owner runs Voicewell itself), organiser

**Guest**:
Anyone in a session other than its **Host**.
_Avoid_: Participant, attendee, member

**Credits**:
What an **Account** buys at the **Front desk**, in dollars, and spends on the sessions it hosts.
_Avoid_: Balance, tokens, minutes

### Renting GPUs

**Card rule**:
The conditions, set by the owner, a GPU must meet to be rented, such as a top hourly price and enough memory.
_Avoid_: Card list, allow list, whitelist

### Who said it

**Temporary voice**:
The app's guess, for one session, at one person, told apart by how they sound. Each **Saved line** is said by one. Each of the **Group**'s **Remembered voices** is one from the session's start, already named; it shows only once it speaks.
_Avoid_: Voice (alone)

**Join dial**:
How sure the app must be that new speech is the same person as a **Temporary voice** to credit it to that voice: 0.8.
_Avoid_: Threshold, cutoff

**Join**:
The app deciding that two **Temporary voices** are one person, after which the second's lines show under the first.
_Avoid_: Cleanup, merge

**Remembered voice**:
The voice of someone given a **Voice name** in a **Group**'s session, kept with that name. In each of the Group's later sessions it is a **Temporary voice** from the start, with its name on it, which that person's speech joins from their first words; at the end it is refreshed from all of it.
_Avoid_: Person, known person

**Voice name**:
A name someone gives a **Temporary voice** in a session. One Voice name is one person in a **Group**.
_Avoid_: Label

### What was said

**Live line**:
A line still being heard, shown without a name: its final words, then, faint, words that may still change. A **Saved line** replaces it.
_Avoid_: Draft, partial, preview

**First shown**:
When a word first appears to a reader, before it may change.
_Avoid_: First guess, partial latency

**Erasure**:
How much of what a reader saw was then taken off their screen, counted in visible characters, spaces left out, whatever the **Reading language**: a letter with signs stacked on it counts once. Hearing gives it as a share of the characters of the **Saved lines**; Translation per 100 shown.
_Avoid_: Flicker, churn, jumpiness

**Saved line**:
One stretch of one person's speech, cut at a pause, a change of speaker or the longest line length, with its **Temporary voice**.
_Avoid_: Line (alone), clip, segment

**Bubble**:
What a reader sees of one **Temporary voice**'s speech until that voice pauses or speaks more than about 2 s in another language, in the reader's own language. In translation it shows one **Clause** at a time, with the heard words in small text beneath.
_Avoid_: Reader view, reading, message, card

**Clause**:
A short stretch of a **Bubble**'s final words, shown to a reader in translation as finished words of their language, in the speaker's order.
_Avoid_: Segment, chunk, piece, sentence (it is often less than one)

**Speaking cue**:
A pulsing "• • •" in a reader's **Bubble** while words are heard but their **Clause** is not yet shown.
_Avoid_: Typing dots, listening dots (those are the Live line's), placeholder

**Drowned word**:
A place where a word was said but none heard there is likely, such as when someone talked over it. It shows as a grey "…".
_Avoid_: Gap (alone), unknown word, garbled word

**Guessed word**:
A word Haiku puts in place of a **Drowned word** from what was said around it, shown in square brackets, such as "[hall]". On the **Bench**'s Hearing route a guess, like a **Translation ask**, is fresh or remembered, and arrives one fixed wait after it is asked for.
_Avoid_: Filled-in word, inferred word, correction

**Transcript**:
All of a session's **Saved lines** in order, each with its **Temporary voice** and when it was said.
_Avoid_: Output, log

### Checking quality

**Checks**:
Every rule the code must pass without running a test. They take seconds and run on every push.
_Avoid_: Fast checks, quick checks, pre-push checks, smoke test

**Tests**:
Every kept test, run together as one timed run. They take under half a minute and pass or fail a change.
_Avoid_: Full checks, CI, the suite

**Slow line**:
How long the **Tests** may take before the run warns that they have grown.
_Avoid_: Budget, time limit

**Bench**:
A tool that plays a **Bench plan**'s **Moments** through the code before and after a change, and shows what moved.
_Avoid_: Test suite, gate

**Bench plan**:
A short note for one change: its **Bench route**, its languages, the labels its **Moments** carry and how many, and what it tests and why. On Hearing it also names the **Measures** to show and their limits. Each **Language pair** it names (or, on Hearing, each table) is its own reading, with its own **Moments**, before and after; one run plays them all.
_Avoid_: Saved plan, config, recipe

**First reading**:
A reading the code before a change can't play, as its languages have no Bench material there: only after plays, and the reading says there was nothing before to compare.
_Avoid_: Baseline run, after-only run

**Mixed table**:
A Hearing reading of a set of languages, such as English + Korean: each language's own **Test clips** replayed with every language of the set as Spoken languages, scored with one error rate per language. It needs no new audio and no GPU.
_Avoid_: Mixed clips, combined reading

**Bench route**:
One of the **Bench**'s two ways of playing: Hearing replays **Test clips**; Translation plays stretches of the Test meetings' transcripts.
_Avoid_: Mode, track, pipeline

**Moment**:
One turn of a **Test clip**'s **Answer key** or of a Test meeting's transcript, with its labels, such as short reply, talked over or name. A Hearing turn with no turn label is a plain turn.
_Avoid_: Ordinary turn, case, sample

**Watching**:
Showing one Bench run of either **Bench route**, before and after the change together, led by its **Flags**: each Flag where it happened, what the **Phone page** showed there after the change, and how the run's **Measures** moved. A Hearing run adds each **Test clip**'s audio, **Answer key**, when each line was said and first shown, which **Temporary voice** was which speaker, and the **Intestines**; a Translation run adds each stretch's **Clauses** as a grid, one column per language the run said or read and one row per Clause, each **Reading language**'s column showing what its reader saw with that **Language pair**'s **Lag** and **Meaning score**, and each reader's **Phone page** to pick between.
_Avoid_: Replay, playback, viewer, demo

**At panel**:
The part of **Watching**'s Hearing view that says what was happening at the playhead: the turns being said, the lines the **Phone** had just shown, and what the **Intestines** kept within 2 seconds.
_Avoid_: Details pane, inspector, sidebar

**Intestines**:
What happened inside the app during one **Test clip** of a Hearing run, each at its instant: what was heard, words picked, voices credited and joined, lines cut, translations asked, and what each **Phone** was sent.
_Avoid_: Trace, debug log, internals, developer view

**Flag**:
One thing a Bench run got wrong that a reader would notice, at one moment of a **Test clip** or Test meeting, such as a missed turn, one person shown as two voices, or a **Clause** left untranslated. Against the other side of the run, each is new, fixed or still there.
_Avoid_: Problem, issue, slip, mistake

**Measure**:
One thing a **Bench route** scores. Hearing scores its error rate, counted in words or in characters as the spoken language is scored, and its parts, Overheard copies, **First shown** and Final, **Erasure**, voice changes, renamings, short-reply credit and guessing; Translation scores **Lag**, **Erasure** and the **Meaning score**.
_Avoid_: Metric, score type, stat

**Lag**:
How long after words are said their translation first appears, in seconds of speech.
_Avoid_: Latency, delay, Understood at

**Meaning score**:
How far a translated **Clause** strays in meaning from the words it came from; lower is better.
_Avoid_: Accuracy, quality score, closeness, chrF

**Translation ask**:
One request to Haiku to translate a **Bubble**'s new final words into one **Reading language**. On the Bench it is fresh, or remembered when it repeats an earlier ask word for word.
_Avoid_: Haiku call, API call, translation request

**Source meeting**:
A real meeting from a public collection, whose speakers' headset audio **Test clips** are made from. The 35 kept for testing are the Test meetings.
_Avoid_: Recorded speech, Recording

**Test clip**:
A piece of audio made from **Source meetings**' speech, as a table of people in a room heard by several **Phones** on the table, with its **Answer key**.
_Avoid_: Case

**Test clip set**:
The fixed, stored **Test clips** the **Bench** plays, with their **Answer keys**.
_Avoid_: Corpus, fixtures

**Small table**:
A situation **Test clips** are made in: 2 to 4 people at a table, one of them doing most of the talking, heard by 2 to 6 **Phones**, in a Typical table's room. On the **Bench** its turns carry the label "small table".
_Avoid_: Solo talk, monologue clip

**Hearings remaking**:
Making **Recorded hearings** for kept **Test clips** on rented GPUs, as `scripts/bench remake <code>`.
_Avoid_: Recording, hearing command

**Answer key**:
What was really said in a **Test clip**, by whom, in their language, and when, word by word.
_Avoid_:

**Recorded hearing**:
What the models heard of one **Test clip**, kept so the **Bench** can replay it in place of running the models.
_Avoid_: Cache

**Candidate build**:
A named way of hearing beside today's, such as a different speech model size, for measuring a change before adopting it.
_Avoid_: Variant, experiment

