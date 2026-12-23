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
_Avoid_: View, or Screen, which also means what is open on or over one

**Screen**:
Anything the **Phone page** can stand on: a **Place**, or what is open on or over one, such as the **Menu**. Each has a name on one list, and a **Scene** that opens the page on it directly.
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
One way the **Harness** draws a **Screen**: the standard one, on the owner's size of iPhone at the default text size, or one that strains it, with a smaller iPhone, the largest text, the longest figures, the keyboard up or Safari's toolbar collapsed.
_Avoid_: Variant

**Scene**:
What opens the Phone page on a named **Screen**, for checks and the try page. It plays taps and the Front desk's and session's answers through the page's real state machine.
_Avoid_: Fixture, mock-up

**Shot**:
A picture of a **Screen** in one **Stress state**, once it stands still, as a check draws it.
_Avoid_: Screenshot, golden

**Contact sheet**:
One picture gathering the **Shots** of one **Screen**, in every **Stress state**, each under its name.
_Avoid_: Overview, gallery

**Harness**:
What draws each **Screen**, standing still, in every **Stress state**, and says what is wrong with its layout. For a design review it pictures and measures a **Screen**, and draws a reviewer's marks on the picture.
_Avoid_: Fixture, helpers, test utils
