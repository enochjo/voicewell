# Voicewell

Live transcription and translation for people sharing a room, so each person can follow what is said in the language they choose.

## Language

### Session

**Phone**:
A device in a session that records what it hears and shows the session.
_Avoid_: App

**Phone page**:
The page a person sees on their **Phone**, made of three **Places**.
_Avoid_: App

**Place**:
One of the three things the **Phone page** shows: Start, You're invited, and the session, which stays up to be read once it has ended.
_Avoid_: View, or Screen, which also means a menu page or a pop-up

**Screen**:
Anything the **Phone page** can stand on: a **Place**, the **Menu** or a row open in it, or a pop-up. Each has a name on one list, and a **Scene** that opens the page on it directly, with no taps.
_Avoid_: View, state

**Menu**:
A session's choices, on a card pulled out by its tab at the screen's right edge. Only a session has one; what belongs to the Account is on Start.
_Avoid_: Settings, drawer

**Keyline**:
One of the few lines that everything on a **Screen** lines up on.
_Avoid_: Guide, grid line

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

**Receipt**:
What one session cost its **Host**, with every figure needed to check it.
_Avoid_: Bill, invoice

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

**Voicewell's Bubble**:
What Voicewell itself says in a session, shown among the **Bubbles**: the invitation first, a problem until it is put right, and the end, with the Host's **Receipt**.
_Avoid_: Notice, card, banner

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
The **Phone page** opened in the **Scripted World** on a **Screen** picked by name, for a person to tap through on the Mac or their phone, and for the drawing test to check.
_Avoid_: Playground, storybook

**Stress state**:
One way the **Harness** draws a **Screen**: on the smaller or the standard iPhone, at the largest text, with the longest figures, the keyboard up, or Safari's toolbar shown or collapsed.
_Avoid_: Variant

**Scene**:
What the Phone page opens a named **Screen** on: its starting state, and the pop-up open over it if any, reached by playing taps and the Front desk's and session's answers through its real state machine, for checks and the try page.
_Avoid_: Fixture, mock-up

**Shot**:
A picture of a **Screen** in one **Stress state**, or of where a tap landed, once it stands still, as a check draws it.
_Avoid_: Screenshot, golden

**Filmstrip**:
Nine evenly spaced frames of the motion a gesture sets off on the Phone page, or of one loop of what a **Screen** keeps moving for good, side by side, taken by stepping time exactly.
_Avoid_: Recording, video

**Motion report**:
The numbers a check measures for one **Filmstrip**'s motion: whether only transform and opacity animate, the largest jump against neighbouring frames, start snap, end snap, flashes and overshoot, and how solid a closing pop-up stays and whether what it shrinks into pops in. It leaves out what words typing into a **Bubble** move, and a waiting card coming and going at once when the session is ready at once; quoted in place of judging motion by eye.
_Avoid_: Smoothness

**Before-and-after clip**:
A short video of one **Screen** a change altered, the page before it beside the page after: standing still, then each motion that changed, at normal speed then quarter speed; for the owner to judge where they read a pull request.
_Avoid_: Clip alone, which is the Benchmark's; recording

**Contact sheet**:
The pictures, in pages of a few thousand pixels, for one kind of place the pure piece types (Start, starting, in session, Ended and the rest) gathering the **Shots** of every **Screen** there, in every **Stress state**, and the **Filmstrip** of every tap that landed there, each under its name, for looking at a handful of pictures in place of hundreds.
_Avoid_: Overview, gallery

**Harness**:
What tests each **Screen** the same way, as a finger and a stepped clock would: opened directly, drawn in every **Stress state**, each control tapped once. For a design review it pictures and measures a **Screen**, and draws a reviewer's marks on the picture. It gives back facts, with the **Shots**, **Filmstrips** and **Motion reports**; it states nothing about what must hold.
_Avoid_: Fixture, helpers, test utils

**Drawing**:
One run of the **Harness** over the **Screens** named, on the **Phone page** as it stands, with every **Shot**, **Filmstrip** and **Motion report** it made, kept for that version of the page, so a later one never replaces it. Its index names the code drawn and lists each file by a name the shell needs no quotes for, with its readable name, its **Screen** and the tap made on it.
_Avoid_: Run, shots folder
