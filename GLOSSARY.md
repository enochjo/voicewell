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
The program behind voicewell.stream, where people sign in and start sessions. A **Local session** has none.
_Avoid_: Server

**Local session**:
A session run from a clone of the repository on someone's own machine, by `scripts/run-at-home`, for phones that reach that machine. One person hosts there, and nothing is paid.
_Avoid_: Offline mode, self-hosted

**Host link**:
The link, also shown as a QR code, that signs a **Phone** in on someone's own machine. Whoever has it can host there, until `scripts/run-at-home --new-host-link` makes a new one.
_Avoid_: Host key, admin link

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
The files kept on Tigris: the **Benchmark**'s, and a copy of the **Front desk**'s database. Nothing of a **Local session** goes there.
_Avoid_: Bucket

**Recording**:
What one **Phone** hears from the tap that turns its mic on until the mic goes off. If the phone itself stops the mic, as for a call, that ends the Recording too, and the next tap begins another.

**Target language**:
The language a person reads a session in. The **Phone page** calls it Language.

### Renting a GPU

**Card**:
A kind of GPU that RunPod rents out, with its memory, and its price an hour with the disk that is rented with it. A session needs one with room for its **Speech models**. The **Phone page** calls it a graphics card, or just a card under Models.

**Machine**:
The computer that a rented GPU is in, in one of RunPod's data centers. Many share a **Card**, and one may hold several GPUs. Never someone's own machine.

### People and money

**Group**:
People who meet together and keep their **Enrolled voices** between sessions. When its last **Member** leaves, it goes, with those voices. On someone's own machine a Group has no **Members**, and stays there.
_Avoid_: Team, room

**Member**:
An **Account** that belongs to a **Group** and may host its sessions. A **Guest** can become one only while a session is Live. Any **Member** may leave, or remove another.

**Account**:
Someone signed in: at the **Front desk** with Google, or on their own machine by the **Host link**. The first holds its own **Credits** and is a **Member** of its **Groups**. The second has no money and every Group there.
_Avoid_: User, profile

**Host**:
The person who started a session. On voicewell.stream they also pay for it.
_Avoid_: Owner (the owner runs Voicewell)

**Guest**:
Anyone in a session other than its **Host**.

**Credits**:
The money an **Account** at the **Front desk** holds for the sessions it hosts, bought or given as **Gifts**.
_Avoid_: Balance, tokens

**Cut**:
What Voicewell keeps of each purchase, paid on top of the Credits bought. It is refunded only when someone pays after deleting their Account. Stripe is paid from it. The **Phone page** calls it a fee.
_Avoid_: Markup

**Gift**:
Credits the owner gives someone.

**Tab**:
What a session has cost its **Host** so far. It opens as the **Host** taps Start session, is paid from their **Credits** as it grows, and becomes the **Receipt** when it closes.
_Avoid_: Bill

**Receipt**:
What one session cost its **Host**, and what for.
_Avoid_: Bill, invoice

### Hearing a session

**Listener**:
The models that hear a session: the two **Speech models** give the words, one is the **Diarizer**, and one says how each voice sounds.

**Speech models**:
The two Omnilingual models that write a session's words: the CTC writes them while someone talks, and the LLM corrects them at each pause. The **Host** chooses a **Size** for each. Start and the **Receipt** call them Models, and Start calls the CTC Live and the LLM Corrected.
_Avoid_: LLM for Haiku, which only suggests and translates

**Size**:
How big one of the **Speech models** is: 300M, 1B, 3B or 7B. Unless the **Host** chooses, it is 3B for the CTC and 1B for the LLM.

**Precision**:
How finely the numbers in the **Speech models** are kept. Fewer bits take less memory. An NVIDIA card offers half precision, as always on voicewell.stream, or 8 bits. A Mac offers half precision, 8 bits or 4. Each is for the whole of both models.
_Avoid_: Quantization, compression

**Diarizer**:
The model that tells who is talking when in one **Recording**, without knowing who they are.

**Ear**:
The one **Phone** a session listens through at a moment: the one that hears speech most clearly.
_Avoid_: Main phone, primary

**Hearing**:
The words one of the **Speech models** wrote down of a **Phrase** as if it were spoken in one language.

**Translator**:
The model that suggests **Readings** and translates **Captions**. On voicewell.stream it is Haiku. A session may have none: everyone then reads the words as spoken.
_Avoid_: LLM, which is one of the **Listener**'s

**Reading**:
What the **Translator** suggests a **Turn** may really have been, from its **Hearings** and the conversation.
_Avoid_: Correction, guess

**Fit**:
How well some words match the sound of a **Phrase**, as both **Speech models** judge it. Of a **Phrase**'s **Hearings** and **Readings**, it picks what was said.
_Avoid_: Confidence, score

**In doubt**:
Said of a word that hardly fits the sound, as both **Speech models** judge its letters. It is faded once its **Phrase** is over, never while it is being said, and so are the words that say it in a translated **Caption**.
_Avoid_: Unsure, low confidence

**Phrase**:
What someone says in one breath, which the **Speech models** hear once. Readers never see where one ends.
_Avoid_: Segment, chunk

**Turn**:
One person's thought, made of one or more **Phrases**. It ends when they rest or someone else speaks. A long one ends with a sentence, or between two **Phrases** if none has ended.

### Who said it

**Speaker**:
A real person talking.

**Voice**:
The app's guess at one **Speaker**.
_Avoid_: Speaker, cluster

**Voice name**:
The name someone gives a **Voice**. Two **Voices** given one name become one.

**Enrolled voice**:
A named voice a **Group** keeps between sessions. Naming a **Voice** makes one, unless “Remember this person” is switched off. Start calls them Remembered people. Whoever deletes their **Account** can say which are their own, and those go with it. Those of someone's own machine are kept only there.

### What was said

**Bubble**:
What a reader sees of one **Turn**: the words as heard, until its **Caption** takes their place. Tapping a translated one shows the words as heard beneath it.
_Avoid_: Message

**Caption**:
What was said in a **Turn**, in one **Target language**. The **Translator** translates it unless it was spoken in that language.
_Avoid_: Translation, subtitle

**Following**:
The **Phone page** keeping the newest words in view as people talk. It pauses when the reader scrolls up, and goes on once they are back at the newest words, by hand or by a tap on "Latest".
_Avoid_: Auto-scroll

**Voicewell's Bubble**:
What Voicewell itself says in a session, shown among the **Bubbles**: the invitation first, a problem until it is put right, and the end, with the Host's **Receipt** if they paid.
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
The real **Front desk** with everything outside it faked, so it needs no account and costs nothing. Its **Tests** and random trials use it directly, on a clock that skips ahead; `scripts/run-faked` serves it to a browser, with the shipped **Phone page** and real sessions. `scripts/run-faked --at-home` serves what someone's own machine runs instead.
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
What decides on a session, tried by code in every short order of events and in many long ones, and the core of the **Phone page**, tried in many long ones.

**Promises to the page**:
Short scripts of what the **Phone page** asks and how it is answered, each for voicewell.stream, a **Local session** or both. The real programs and the one played in the **Played orders** are all held to them, so the page is never tried against answers it can't get.

**Benchmark**:
The tool that plays recorded **Rooms** through a real session and has **Fresh readers** say what they understood. It also times the **Speech models** as a **Room** plays.
_Avoid_: Test suite

**Room**:
A recording of people talking, as several **Phones** heard it, with what was truly said, by whom and when.
_Avoid_: Clip, scene

**Fresh reader**:
A Haiku that sees only one language's **Captions** of a **Room**, and retells them.

**World**:
Everything outside the **Phone page** that it acts on and hears from: the **Front desk**, the session, the mic and the browser's storage, met through one interface.
_Avoid_: Environment, backend
