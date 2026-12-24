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

**Stage**:
How far a session has got, as the **Front desk** keeps it. There are six: Renting, while its GPU is being rented; SettingUp, until a **Phone** can reach it; Live; Leaving, when it is to end and costs its **Host** nothing more; Over, once its bill is closed; and Gone, once its GPU and its **Session address** are gone too.
_Avoid_: State, status

**Session address**:
The web address where **Phones** reach one session.

**Host key**:
What lets the **Host**'s **Phone** into its session, as often as it needs until the session ends. The **Phone page** makes a new one for each start.
_Avoid_: Host pass, Host mark, token

**Guests' key**:
What lets every other **Phone** into a session, as often as it needs until the session ends.
_Avoid_: Guest mark, invite, token

**Invite link**:
The link that brings **Guests** to a session. It carries the **Guests' key**.
_Avoid_: Join link

**Home shelf**:
The files kept on Tigris: the **Benchmark**'s, and a copy of the **Front desk**'s database.
_Avoid_: Bucket

**App log**:
What a program writes about its own running, such as a failure, for the owner to read.

**Recording**:
What one **Phone** hears from the tap that turns its mic on until the mic goes off. If the phone itself stops the mic, as for a call, that ends the Recording too, and the next tap begins another.

**Source languages**:
The languages spoken in a session.

**Target language**:
The language a person reads a session in. When the session can hear that language, it also becomes one of the session's **Source languages**, so the session listens for it.

**My language**:
What the **Phone page** calls a person's own **Target language**.

**Translation direction**:
One **Source language** read in one **Target language**, such as `kor_Hang → eng_Latn`.
_Avoid_: Language pair

### Renting a GPU

**Card**:
A kind of GPU that RunPod rents out, with its memory and its price an hour.

**Card rule**:
What a **Card** must be for Voicewell to rent it: made by NVIDIA, with enough memory, and under the owner's price limit. The cheapest one free is rented.

### People and money

**Group**:
People who meet together and keep their **Enrolled voices** between sessions.
_Avoid_: Team, room

**Member**:
An **Account** that belongs to a **Group** and may host its sessions.

**Account**:
Someone signed in at the **Front desk** with Google. It belongs to its **Groups** and holds its own **Credits**.
_Avoid_: User, profile

**Host**:
The person who started a session and pays for it.
_Avoid_: Owner (the owner runs Voicewell)

**Guest**:
Anyone in a session other than its **Host**.

**Credits**:
The money an **Account** holds for the sessions it hosts, bought or given as **Gifts**.
_Avoid_: Balance, tokens

**Cut**:
Voicewell's share of each purchase of Credits.
_Avoid_: Markup

**Gift**:
Credits the owner gives someone.

**Tab**:
What a session has cost its **Host** so far. It opens as the **Host** taps Start session, is paid from their **Credits** as it grows, and becomes the **Receipt** when it closes.
_Avoid_: Bill

**Receipt**:
What one session cost its **Host**, with every figure needed to check it.
_Avoid_: Bill, invoice

### Hearing a session

**Timeline**:
Every **Recording** in a session, laid on the session's one clock.

**Clock match**:
How the **Timeline** learns where a **Phone**'s sound falls on the session's clock, by matching it with the sound another **Phone** heard.

**Listener**:
The three models that hear every **Phone**: one gives the words, one is the **Diarizer**, and one says how each voice sounds.

**Diarizer**:
The model that tells who is talking when in one **Recording**, without knowing who they are.

**Hearing grid**:
The evenly spaced beats of the session's clock at which every **Phone** is heard.

**Grid run**:
One hearing of a stretch of one **Phone**'s sound, ending at a beat of the **Hearing grid**. Grid runs overlap, so each moment is heard more than once.

**Shared trip**:
One trip to the GPU that hears every **Phone**'s **Grid run** at a beat together.

**Turn**:
A stretch in which one person talks, as the **Diarizer** hears it or a **Reference** records it.

### Who said it

**Speaker**:
A real person talking, as a **Reference** records them.

**Voice**:
The app's guess at one **Speaker**.
_Avoid_: Speaker, cluster

**Voice name**:
The name someone gives a **Voice**. Two **Voices** given one name become one.

**Local speaker**:
One person the **Diarizer** tells apart in one **Recording**.
_Avoid_: Slot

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

**Transcript**:
All the lines of a session in order, each under its **Voice**.

**Bubble**:
What a reader sees of one **Voice**'s speech until it pauses.
_Avoid_: Message

**Voicewell's Bubble**:
What Voicewell itself says in a session, shown among the **Bubbles**: the invitation first, a problem until it is put right, and the end, with the Host's **Receipt**.
_Avoid_: Notice, card, banner

**Clause**:
A short stretch of a **Bubble**'s **Final words**, translated as one piece.
_Avoid_: Segment, sentence

**Translation request**:
One ask of Haiku to translate a **Bubble**'s new **Final words** into one **Target language**.

### Testing

**Static checks**:
The rules `scripts/check` holds the code to without running it.

**Tests**:
What `scripts/test` runs, each playing a program to see that it keeps one promise.

**Hang stop**:
The time after which a stuck run of the **Tests** is stopped.

**Played table**:
A whole session and its **Phones**, played by code on a clock that moves only when asked, for a session's **Tests** and the **Benchmark**.

**Benchmark**:
The tool that measures the app on the **Test set**, in two parts: the Diarization benchmark, for who said what, and the Translation benchmark.
_Avoid_: Test suite

**Test set**:
The stored **Clips** the **Benchmark** plays.

**Clip**:
A short piece of meeting audio, as heard by simulated **Phones**, with its **Reference**.

**Condition**:
One of the four ways the **Benchmark** plays its **Clips**: 1 or 2 **Speakers**, heard by 1 or 2 **Phones**. All four together are the 2×2.

**Reference**:
What was really said in a **Clip**, by whom and when.
_Avoid_: Ground truth

**Stored model outputs**:
What the models heard of a **Clip**, stored so the **Benchmark** can replay it without a GPU.

**Config**:
The file of **Hyperparameters** a session or a **Benchmark** run plays by.

**Hyperparameter**:
A value a person chose, which the owner can try others of by giving a **Benchmark** run another **Config**.

**Coefficient**:
A number learned from **Clips**, never set by hand, that the **Voice decision** or the word scorer weighs things by.

**Cross-validation**:
Judging what was learned from **Clips** fairly: each **Clip** is played with **Coefficients** learned from all the others.

**Metric**:
One thing the **Benchmark** scores, as a number, such as **Latency**. The **Viewer** says what each one means.

**Quality estimate**:
How far a model judges a translated **Clause** to stray from what was said. Lower is better.

**Latency**:
How long after a **Clause** is said its translation appears, leaving out the translator's own wait.

**Error**:
One thing a **Benchmark** run got wrong that a reader would notice, such as a word shown under another person's **Voice**.

**Viewer**:
The page that shows one **Benchmark** run beside the one before it, with its **Errors** and the real **Phone page**.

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
