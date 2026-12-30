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
Anything the **Phone page** can stand on: a **Place**, or what is open on or over one, such as the **Menu**.
_Avoid_: View, state

**Menu**:
A session's choices, on a card pulled out by its tab at the screen's right edge. Only a session has one; what belongs to the Account is on Start.
_Avoid_: Settings, drawer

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

**Recording**:
What one **Phone** hears from the tap that turns its mic on until the mic goes off. If the phone itself stops the mic, as for a call, that ends the Recording too, and the next tap begins another.

**Target language**:
The language a person reads a session in.

**My language**:
What the **Phone page** calls a person's own **Target language**.

### Renting a GPU

**Card**:
A kind of GPU that RunPod rents out, with its memory and its price an hour. A session needs one with room for its **Speech models**.

### People and money

**Group**:
People who meet together and keep their **Enrolled voices** between sessions. When its last **Member** leaves, it goes, with those voices.
_Avoid_: Team, room

**Member**:
An **Account** that belongs to a **Group** and may host its sessions. A **Guest** can become one only while a session is Live. Any **Member** may leave, or remove another.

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

**Listener**:
The models that hear a session: the two **Speech models** give the words, one is the **Diarizer**, and one says how each voice sounds.

**Speech models**:
The two Omnilingual models that write a session's words: the CTC writes them while someone talks, and the LLM corrects them at each pause. The **Host** chooses a **Size** for each. Start and the **Receipt** call them Models.
_Avoid_: LLM for Haiku, which only suggests and translates

**Size**:
How big one of the **Speech models** is: 300M, 1B, 3B or 7B. Unless the **Host** chooses, it is 3B for the CTC and 1B for the LLM.

**Precision**:
How finely the numbers in the **Speech models** are kept: half precision, as always on voicewell.stream, or 8 bits, which takes less memory.
_Avoid_: Quantization, compression

**Diarizer**:
The model that tells who is talking when in one **Recording**, without knowing who they are.

**Ear**:
The one **Phone** a session listens through at a moment: the one that hears speech most clearly.
_Avoid_: Main phone, primary

**Hearing**:
The words one of the **Speech models** wrote down of a **Turn** as if it were spoken in one language.

**Translator**:
The model that suggests **Readings** and translates **Captions**. On voicewell.stream it is Haiku. A session may have none: everyone then reads the words as spoken.
_Avoid_: LLM, which is one of the **Listener**'s

**Reading**:
What the **Translator** suggests a **Turn** may really have been, from its **Hearings** and the conversation.
_Avoid_: Correction, guess

**Fit**:
How well some words match the sound of a **Turn**, as both **Speech models** judge it. Of a **Turn**'s **Hearings** and **Readings**, it picks what was said.
_Avoid_: Confidence, score

**Turn**:
A stretch in which one person talks. A pause settles it, and it reopens if they carry on soon after and nobody else spoke in between.

### Who said it

**Speaker**:
A real person talking.

**Voice**:
The app's guess at one **Speaker**.
_Avoid_: Speaker, cluster

**Voice name**:
The name someone gives a **Voice**. Two **Voices** given one name become one.

**Enrolled voice**:
A named voice a **Group** keeps between sessions, once someone chooses to remember it. A **Member** can say that one is their own, and it then goes with their **Account**.

### What was said

**Bubble**:
What a reader sees of one **Turn**: the words as heard, until its **Caption** takes their place. Tapping a translated one shows the words as heard beneath it.
_Avoid_: Message

**Caption**:
What was said in a **Turn**, in one **Target language**. The **Translator** translates it unless it was spoken in that language.
_Avoid_: Translation, subtitle

**Voicewell's Bubble**:
What Voicewell itself says in a session, shown among the **Bubbles**: the invitation first, a problem until it is put right, and the end, with the Host's **Receipt**.
_Avoid_: Notice, card, banner

### Testing

**Lint rules**:
What `scripts/lint` holds the source to by reading it, building and starting nothing.

**Static checks**:
What `scripts/check` tries of what is shipped and saved, without running the **Tests**: that it builds, loads, and still reads what is there.

**Tests**:
What `scripts/test` runs, each playing a program to see that it keeps one promise.

**Hang stop**:
The time after which a stuck run of the **Tests** is stopped.

**Faked Voicewell**:
The real **Front desk** with everything outside it faked, so it needs no account and costs nothing. Its **Tests** and random trials use it directly, on a clock that skips ahead; `scripts/run-faked` serves it to a browser, with the shipped **Phone page** and real sessions.
_Avoid_: Mock server, test rig

**Held phone**:
What the **Faked Voicewell** is opened, tapped and pictured on: Android's browser engine or Safari's.
_Avoid_: Device, emulator

**Moment**:
A state of the app that `scripts/picture` opens on a **Held phone** by name, such as "Credits low". It is always the real app, really in that state.
_Avoid_: Scene, fixture

**Design sheet**:
One picture of a **Screen** as it is today, with what lines up marked, beside up to three ideas for it, each really built. The owner chooses by number.
_Avoid_: Mock-up, contact sheet

**Played phone**:
A **Phone** played by code. It talks to a session as a real one does, for the **Faked Voicewell**, the **Benchmark** and the **Tests**.
_Avoid_: Client, bot

**Played table**:
A whole session and its **Phones**, played by code on a clock that moves only when asked, for a session's **Tests**.

**Played orders**:
What decides on a session, tried by code in every short order of events and in many long ones.

**Benchmark**:
The tool that plays recorded **Rooms** through a real session and has **Fresh readers** say what they understood.
_Avoid_: Test suite

**Room**:
A recording of people talking, as several **Phones** heard it, with what was truly said, by whom and when.
_Avoid_: Clip, scene

**Fresh reader**:
A Haiku that sees only one language's **Captions** of a **Room**, and retells them.

**World**:
Everything outside the **Phone page** that it acts on and hears from: the **Front desk**, the session, the mic and the browser's storage, met through one interface.
_Avoid_: Environment, backend
