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
