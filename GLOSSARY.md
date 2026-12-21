# Voicewell

Live transcription and translation for people sharing a room, so each person can follow what is said in the language they choose.

## Language

### Session

**Phone**:
A device in a session that records what it hears and shows the session.
_Avoid_: App

**Phone page**:
The page a person sees on their **Phone**, made of four **Places**.
_Avoid_: App

**Place**:
One of the four things the **Phone page** shows: Start, the session, Ended, and You're invited.
_Avoid_: Screen, view

**Front desk**:
The website where people sign in and start sessions.
_Avoid_: Server

**Session app**:
The app a session runs in, on its rented GPU.
_Avoid_: Server, backend

**Session address**:
The web address where **Phones** reach one session.

**Home shelf**:
The files kept between sessions, on Tigris.
_Avoid_: Bucket

**Model mirror**:
Every pinned model's files, kept where the project controls them and anyone may read them.
_Avoid_: Model cache, Hugging Face

**Recording**:
Everything one **Phone** hears in a session.

**Source languages**:
The languages spoken in a session.

**Target language**:
The language a person reads a session in. When the session can hear that language, it also becomes one of the session's **Source languages**, so the session listens for it.

**Translation direction**:
One **Source language** read in one **Target language**, such as `kor_Hang → eng_Latn`.
_Avoid_: Language pair

### People and money

**Group**:
People who meet together and keep their **Enrolled voices** between sessions.
_Avoid_: Team, room

**Member**:
An account that belongs to a **Group** and may host it.

**Host**:
The person who started a session and pays for it.
_Avoid_: Owner (the owner runs Voicewell)

**Guest**:
Anyone in a session other than its **Host**.

**Cut**:
Voicewell's share of each purchase of Credits.
_Avoid_: Markup

**Gift**:
Credits the owner gives someone.

### Who said it

**Speaker**:
A real person talking, as a **Reference** records them.

**Voice**:
The app's guess at one **Speaker**.
_Avoid_: Speaker, cluster

**Local speaker**:
One person the diarizer tells apart in one **Phone**'s audio.
_Avoid_: Slot, Turn

**Voice decision**:
The app's learned choice of which **Voice** a **Local speaker** belongs to, or that it is someone new.
_Avoid_: Clustering

**Enrolled voice**:
A named voice a **Group** keeps between sessions.

### What was said

**Partial words**:
Heard words that may still change.

**Final words**:
Heard words that won't change again.

**Live line**:
A line still being heard.

**Saved line**:
A finished stretch of one **Voice**'s speech.
_Avoid_: Segment

**Bubble**:
What a reader sees of one **Voice**'s speech until it pauses.
_Avoid_: Message

**Clause**:
A short stretch of a **Bubble**'s **Final words**, translated as one piece.
_Avoid_: Segment, sentence

### Testing

**Benchmark**:
The tool that measures the app on the **Test set**, in two parts: diarization and translation.
_Avoid_: Test suite

**Test set**:
The stored **Clips** the **Benchmark** plays.

**Clip**:
A short piece of meeting audio, as heard by simulated **Phones**, with its **Reference**.

**Reference**:
What was really said in a **Clip**, by whom and when.
_Avoid_: Ground truth

**Stored model outputs**:
What the models heard of a **Clip**, stored so the **Benchmark** can replay it without a GPU.

**Config**:
The file of tunable values a session or **Benchmark** run uses.

**Latency**:
How long after a **Clause** is said its translation appears, leaving out the translator's own wait.

**World**:
Everything outside the **Phone page** that it acts on and hears from: the **Front desk**, the session, the mic, the browser's storage and its clock, met through one interface.
_Avoid_: Environment, backend

**Real World**:
The **World** the shipped **Phone page** lives in, reaching the real **Front desk**, session and phone.
_Avoid_: Production

**Scripted World**:
The **World** in checks and on the **try page**: it plays a **Scene**, then answers the page as the **Front desk** and the session would, on a clock that moves only when stepped.
_Avoid_: Mock, fake server

**Try page**:
The **Phone page** opened in the **Scripted World** on a **Scene** picked by name, for a person to tap through on the Mac or their phone, and for the drawing test to check.
_Avoid_: Playground, storybook

**Stress state**:
One way the **Harness** draws a place: on the smallest, standard or largest iPhone, at the largest text, with the longest figures, the keyboard up, or Safari's toolbar shown or collapsed.
_Avoid_: Variant

**Scene**:
A named starting point of the Phone page, reached by playing taps and the Front desk's and session's answers through its real state machine, which checks and the try page open it on.
_Avoid_: Fixture, mock-up

**Shot**:
A picture of the Phone page where a tap landed, once it stands still, as a check draws it.
_Avoid_: Screenshot, golden

**Filmstrip**:
Nine evenly spaced frames of the motion a gesture sets off on the Phone page, or of one loop of what it sets moving for good, side by side, taken by stepping time exactly.
_Avoid_: Recording, video

**Motion report**:
The numbers a check measures for one **Filmstrip**'s motion: whether only transform and opacity animate, the largest jump against neighbouring frames, start snap, end snap, flashes and overshoot; quoted in place of judging motion by eye.
_Avoid_: Smoothness

**Contact sheet**:
The pictures, in pages of a few thousand pixels, for one kind of place the pure piece types (Start, starting, in session, Ended and the rest) gathering every **Shot** of it, in every **Stress state**, and the **Filmstrip** of every tap that landed on it, each under its name, for looking at a handful of pictures in place of hundreds.
_Avoid_: Overview, gallery

**Harness**:
What drives the **Phone page** through its **Scenes** in each **Stress state**, as a finger and a stepped clock would, and gives back every place reached, as facts, with its **Shots**, **Filmstrips** and **Motion reports**; it states nothing about what must hold.
_Avoid_: Fixture, helpers, test utils

**Drawing**:
One run of the **Harness** over the **Phone page** as it stands, with every **Shot**, **Filmstrip** and **Motion report** it made, kept under the code it drew; a drawing of some **Scenes** only is partial. Its index lists each file by a name the shell needs no quotes for, with its readable name, its **Scene** and the taps that led there.
_Avoid_: Run, shots folder
