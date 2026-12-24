# The design: write down what can't be worked out

## 1. The idea

Voicewell writes down only what can't be worked out, and works out the rest afresh at each beat. Money is a history of entries, and each entry says exactly which Credits it moved, so any balance is a plain sum. Programs send whole answers, so lost, repeated or late messages do no harm.

The obvious way updates both in place, then repairs them after a crash. Here a restart is just the next beat.

## 2. What is stored and what is worked out

### Money, kept for good

```python
class Entry:  # only ever added
    key: EntryKey  # the fact's kind with the key below, taken once
    account: AccountNumber  # random, never a name
    at: Moment
    fact: Fact
    moves: tuple[Move, ...]


class Move:
    pot: Pot
    cents: Cents  # may be minus


Pot = Gifted(gift) | Bought(payment) | Owed()
```

| Fact | Fields | Moves | Key |
|---|---|---|---|
| `Paid` | payment, charged, fee, cut | Covers `Owed`, then fills `Bought(payment)` | payment |
| `Given` | gift, note | Covers `Owed`, then fills `Gifted(gift)` | gift |
| `TakenBack` | note | Out of Gifts | the owner's command |
| `RefundAsked` | payment | Empties `Bought(payment)` | payment |
| `RefundMade` | payment | None. If a lost disk forgot its `RefundAsked`, it empties `Bought(payment)`, and any remainder becomes a Gift | payment |
| `Settled` | session, `Receipt` | Gifts, oldest purchase, then `Owed` | session |

`Receipt` holds the Group's number, prices (Card, GPU hour, a million tokens read and written), use (ready, end, tokens read and written), the GPU's cost and the translation's cost.

**Reading only adds.** `pots(history)` sums the moves. The rules `spend`, `add` and `refunds` run once, when an entry is made. So editing a rule can't change an old balance, and any past balance can be explained. The most sessions at once (M170) is a row the owner's command sets.

**Debt (M112).** What no pot covers goes to `Owed`, shown as -$0.07. The next money in covers it first, in that entry's own moves.

**Refunds (M54, M56).** Nothing refills a pot any more, so each payment is refunded at most once and its id is the key. One tap writes one `RefundAsked` a payment. Until `RefundMade` exists, each beat asks Stripe whether it was made, and only then asks for it. Every refund we ask for carries our key in Stripe's own notes on it, and only refunds that carry one count, so one the owner makes by hand on Stripe's site changes nothing here. The payment's id is also Stripe's repeat key, so an ask that timed out can't be made twice. Deleting an Account does the same, and so does a payment that lands after (M64). A refund, a deletion or a `TakenBack` is refused while the Account has an open session (M58).

### Sessions, one row each

Two tables. `open_session` has the **Group as its primary key**, so a second open session in a Group can't be saved (M75). `over_session` says how each one went.

```python
OpenSession(asked: Asked(session, group, host, at), keys, stage: Stage)
OverSession(asked, keys, outcome: Failed(at, why) | Ended(ready, end))

Finding (full: tuple[CardName, ...])             # already tried; Credits are checked again before each Card (M79)
Renting (full, prices, asked)                    # saved before RunPod is asked
Starting(rental: Rental(gpu, prices, rented))
Live    (rental, ready, heard, host_seen, report)
Ending  (live: Live, end: End(at, why))          # waits for the last tokens
```

Only `Live` and `Ending` have a `ready`, so a failed start can't cost anything. A Cancel tapped before `ready` always makes `Failed`, even if it is heard later. A Start while the Group's session is `Ending` is told "Ending your last session." Only an `Ended` session can still take Members, for 30 minutes (M18, M19).

### People

Accounts, sign-ins, Groups, Members and Enrolled voices are rows that can be deleted. **A Group's name is only in its row.** A Receipt holds the Group's number, and the name is added when shown. Names can't change, and a Group can't go while its Host is a Member. So a Host's Receipt always reads the same. Once the Group is deleted, the owner's copy says "a deleted Group" (M22, M62, M113).

### The session, in memory only (M68)

```python
class Held: sounds: Sounds; voices: Voices; words: Words; readers: Readers; asks: Asks

Sounds (recordings: Recording(id, phone, placed, unheard, ended))
Voices (people: Person(id, recording, voiceprint, spoke, voice), names, last_number)
Words  (fresh, final: FinalWord(id, person | NobodyYet, text, span))
Readers(seats: Seat(phone, readings: Reading(language, since, until)))
Asks   (asks: Ask(id, at, words, heard, into, state, read, written))
    state = Waiting() | GivenUp() | Answered(clauses: tuple[Clause(words, text), ...])
```

**`Held` can't become a drawer.** It is defined in `room/`, the last folder, so an earlier part that names it makes a circle, which rule 2 refuses. Each part's signature names only its own record and earlier ones.

**What was shown is a fact.**

| Shown | Recorded as | Can still change |
|---|---|---|
| Final word | A `FinalWord`, only added | Nothing. Its Voice isn't in it |
| Voice number, and its correction | `Person.voice`, set when a word of theirs first counts (H32) | Which Voice, for all their words at once (H39), only when their speech grows (HC30) |
| Clause | In its `Ask`, tied to word ids | Nothing. It follows its last word's Voice (H40) |
| Bubble's language | `Ask.heard`, from its first `Ask` (H75) | Nothing |

So a Voice can't flicker without new evidence. **This was tested.** In made-up sessions of 2 hours, 8 people and 4 Phones, over 10 seeds, guessing every Voice afresh changed 28 names and flickered 45 Bubbles (medians). Keeping each Voice until that person's own new speech beats it changed 9 and flickered 4, as accurately. So a Person's Voice is weighed again only when their own speech has grown, starting from the one that stands.

**Voice numbers are never used twice.** `last_number` only rises.

**A Phone's absence is remembered.** A `Reading` closes 1 minute after its Phone leaves, and a Phone back sooner carries on with it. After that, coming back opens a new one, so words said in between aren't translated for it later (H78).

**One word, said once.** Two Phones may each make a word Final before their talkers are known to be one Voice. Of Final words with one spelling that overlap, share a Voice and come from different Recordings, `bubbles` shows one, and `translation` reads what `bubbles` shows (H3). A word heard before anyone was marked as talking says `NobodyYet`, and `bubbles` gives it to the first person heard after (H38).

**Worked out:** Credits left, the Tab, Bubbles, Partial words, notes, languages to hear, what to do next.

## 3. The parts

```text
voicewell/
  units/         Cents, Moment, Language
  wire/          Records that cross programs
  desk/          Fly.io
    money/       Entries, pots, costs, Receipt
    people/      Accounts, Groups, who may do what
    sessions/    Stages, ends, what a start needs
    counter/     Joins the three: each tap and beat, what is due
    edges/
  session/       The rented GPU
    sound/       Recordings on one clock, windows due
    voices/      Who is who, and names
    words/       Which spelling wins, and when it is Final
    readers/     Who reads what, since when
    bubbles/     Where Bubbles begin and end
    translation/ What to ask, which Clauses stand
    room/        Held, one beat, what each Phone is sent
    edges/
  bench/         play, score, Viewer, edges
page/src/        screen, views, hooks, generated
checks/  tests/  scripts/
```

**A folder imports only those above it in its program.** So `Settled` is money's record. `sessions/` imports money's `Prices` and `Used`, and hands over `ToSettle(prices, used, end)`. `counter/` turns that into an entry. Money never imports sessions, and the circle check refuses it.

**The Front desk's beat.** Under one SQLite lock: read, decide, write, commit. Then answer. Python counts open sessions under that lock, so two starts can't both take the fifth place (M77). The owner's commands use it too (M165).

`due(open, history, now)` works out what to do from the rows. Only `Rent` comes once, from the change to `Renting`. A restart looks for the GPU by name instead, so it can't rent twice (MC3).

**The Front desk asks, and a session answers.** It asks each session's public address for a whole `Report`: tokens, names, when the Host's Phone was last heard, and ended or not. The question carries any end, and the Group's voices. A session answers at once when it has news, else after 5 seconds. So a new name or an end is known within a second (H45, M117), and the GPU holds no key to saved data (M159). A voice the owner has forgotten keeps its bare number until every session that had it is over, and Reports that name it are ignored (M171, H52).

**Only the Front desk's clock counts.** Everyone else says how long ago something happened.

**No time limit acts alone.** It needs an attempt that failed after the limit, so our own outage fails nothing (M86). A silent session is over only when, for 2 minutes counted from the first question that failed since this Front desk started, it has not answered and RunPod has not once listed its GPU as running. A GPU listed as stopped isn't running. It ends when last heard (M105, M140).

**No session outlives 1 hour 55 minutes.** The Front desk's first question tells a session how long ago its GPU was rented, so it can end itself (M132). If it is still open after that and doesn't answer, the Front desk ends it as of when it was last heard. The 5 minutes with no Phone (M131) count from that first question too, so a session that got ready while the Front desk was down doesn't end before anyone could come.

**Credits left** are the pots less each open Tab. They are checked only as a minute is about to begin. If they don't cover it, the session ends there (M109). Tokens spent within a minute may go below zero (M112), so no minute already shown is unbilled.

## 4. Edges

One file each:
- `desk/edges/`: SQLite, the Tigris copy, Stripe, Google, RunPod, Cloudflare, asking sessions, serving pages, the clock and random keys.
- `session/edges/`: the models, Haiku, Phones, the Front desk's questions.
- `page/src/hooks/`: each part of the browser.
- `bench/edges/`: stored answers, runs, MetricX.

**The copy** is one clean file, replaced within a minute of a change, so deleted people leave it too (M67). If it can't tell whether a copy exists, the Front desk refuses to start (M154).

**Whenever the Front desk starts, it reads Stripe's recent payments and refunds** and hears them as if new. Keys drop the known ones. So Credits bought just before a lost disk come back, no refund is made twice (M156), and there is no recovery mode.

**The data knows its own shape and when it began.** A fingerprint of every saved record is kept beside it. When the code's fingerprint differs, the Front desk puts the data aside, starts empty and notes that moment. Payments from before it are ignored, so an empty start never refunds or credits anyone. A `Finding` or `Renting` session that comes back from an older copy becomes `Failed`, unless RunPod lists a GPU named for it.

**GPUs are matched to rows by name, each beat.** One named for a `Finding` or `Renting` session makes it `Starting`. One named for no open session is deleted. So is a second one named for a session that already has its GPU, as RunPod may rent one after saying it had none. The Card and its price are read from RunPod's own listing of the GPU kept. A program that fails waits up to 4 minutes before it exits, so its log can be read and saved (M172), but no deletion waits for a log. Other names are never touched (M149).

**Web addresses are matched the same way:** made with the row, named for the session, and removed once no open session has that name and nothing is connected to it (M121, M148).

**A question proves itself.** The GPU is rented with a key made for that session alone. The Front desk signs each question with it, and the session answers nobody else. The GPU is also given the address of the code to run, which works only while its session is starting (M160).

## 5. Five walks

**(a) Start tapped to first Bubble**
1. The page makes the `SessionId` and sends Start. A Cancel that came first has already written that id as `Failed`, so nothing starts (S74).
2. `counter` checks membership, the limit and Credits, then saves `Finding`.
3. The cheapest untried Card becomes `Renting`, and RunPod is asked. "None free" returns to `Finding` with that Card in `full`.
4. `Starting` holds the moment of renting, which never moves. So restarts can't extend the 10 minutes (M85).
5. The Front desk tries the public address. An answer makes it `Live`, and the Host pays from here. A try that fails after 10 minutes makes it `Failed`, for free.
6. Join session turns the mic on. A window is heard, and the first Bubble goes out.

**(b) A word heard by two Phones becomes a Clause**
1. `sound` has placed both Recordings on one clock. Both windows go to the models together.
2. `voices` gives both talkers one Voice. `words` lines up their guesses, and one spelling wins.
3. Once every Phone keeping up has been heard twice there, it becomes one `FinalWord`.
4. `translation` lists Final words that no shown Clause and no waiting `Ask` covers, for each language read when they were said. There is no cursor, so a late word is still asked for (H87).
5. The sentence ends, so an `Ask` is noted and Haiku is asked. The answer's like neighbours become one Clause, keeping the longer, **before** any is shown. A new Clause is dropped as a repeat of one already shown only if its letters equal that one's or sit inside it. If it says more, both show, so "Yes." never swallows "Yes, we can ship it on Friday." (H82, H87, H88). A last Clause that more words may still join isn't shown, and its words count as unasked again.
6. After 4 seconds the `Ask` is `GivenUp`. Its tokens still count (M98), and its words are unasked again, once (H91).

**(c) A Voice is corrected**
1. Person 7 speaks more. Voice 1 now outweighs Voice 2, so `Person.voice` changes. No word or Clause does.
2. The Bubbles regroup, and each Phone gets the one stretch that differs. The page compares word ids and glows what moved (S104).

**(d) The Front desk restarts as a session ends**
1. The Host taps End. The page tells the session, and the Front desk, which is down. It repeats until answered, saying how long ago the tap was (M103).
2. The session tells its Phones, totals its tokens, and waits up to 4 minutes to be asked (M145).
3. The Front desk starts, finds the row `Live`, and asks. The session ended 40 seconds ago.
4. One transaction adds `Settled` and moves the row to `over_session`. After a crash before it, the next beat does it. After it, a repeat finds no open row.

**When a Receipt is printed.** Once, on the earliest end known, when the session has given its last tokens. If it can't be reached, that is 2 minutes after the end, on its last `Report` (M117). It never changes (M113).

**(e) A Phone is gone for 90 seconds**
1. The page stops recording and drops what it hasn't sent. The session uses what arrived.
2. After 1 second nobody waits for it. After 60 its language stops, if nobody else reads it.
3. Back in, the Phone gets the whole conversation. Speech from the last 30 seconds shows as spoken, marked "This isn't translated."
4. "Turn on mic" begins a new Recording.

**What a Phone shows** is one function of `Held` and its `Seat`. Each word shows in the language that Phone was reading when the word was said, or, if it was reading none then, in the next one it read. That is also the only rule for what is translated, so nothing is paid for and then not shown. Each stretch shows as heard, translated, on its way, or as spoken with the mark.

**What a Phone is sent.** "Keep your first *n* Bubbles and your last *m*, and put these between." The session compares with what it last sent on that socket. A socket delivers in order or closes, and a new one starts from nothing. So a Phone can't drift. Names go beside, whole each time.

## 6. How the rules hold

**Easy**
- **1.** All deciding code has the rule's shape: now and event in, next and things to do out.
- **7.** Fields that only the page reads are named by Python's generated writers in `wire/generated/`.
- **11.** What differs is its own record.
- **12.** No old shape is ever read, so no field needs a default.
- **13.** Everything is frozen records and tuples. Sound and voiceprints are `bytes`.
- **14.** Views draw one `Screen`. Only browser reach needs a hook.
- **SQL.** Only `=`. Keys do the refusing.

**Hard**
- **3.** Each event carries its own `change`. Lining up words must be split.
- **4.** A view takes `{ shown, send }`.
- **5.** Events are split by what they touch, at most 10 to a file. The pots and `costs` need 7.
- **9.** `Cents` and `Moment` are records with their sums in `units/`. Tests read them from text. Every number has a reason in `tuned.toml` or beside its type.
- **19.** The hearing sums need exact edge cases.

The hardest signature, passing mypy's strictest options:

```python
def chosen(guesses: tuple[Guess, ...], voices: Voices, nothing: Weight) -> tuple[Guess, ...]:
    """The spelling that won each place, or nothing where nothing weighed more."""
```

The real one also keeps each loser's weight (H137).

## 7. How the promises are tested

- **Money and sessions:** real SQLite, fake suppliers, a clock the test moves, and random evenings that stop anywhere (M150, H167).
- **The session:** timed events in, `Room` out.
- **The page:** mostly a `Screen`. Motion and Safari need the simulated iPhone.

**The Benchmark** calls the same `room` beat. Its edge answers from the store, Haiku's part 2.0 seconds after each request. Events are ordered by time, kind, then Phone, with no real clock or chance, so figures repeat (H103). The Viewer replays what each Phone was sent, through the page's own code (SC13).

### What I ran

With Python 3.12, SQLite and mypy 2.4.1:

- **Money fold.** 600 random evenings, 9,197 entries, with repeats, Gifts, refunds and late or doubled ends. The process was killed 2,024 times around its writes. Every pot, debt and Stripe refund matched a separate model that moves one cent at a time. Swapping in wrong rules afterwards changed no past balance. Four deliberate breaks were all caught.
- **Lost disk.** 1,500 evenings went back to an older copy and read Stripe again. Every payment came back once, and no refund was made twice.
- **Phone.** After each of 120,000 random changes the Phone matched. For 28,800 made-up words the whole answer was 890 KB, or 99 KB squeezed. One new Bubble, or one early correction, was 0.3 KB.
- **Types.** The money facts, stages and `Held` pass mypy `strict` with the four options against `Any`. A changed `End` and a GPU read from `Finding` were refused. A rough count of rules 3 and 4 passes.

The runs changed the design twice. Fractions of a second billed one minute too many when a tap fell on a minute's edge, so a `Moment` is whole milliseconds. A refund that a lost disk forgot could leave Credits in a pot whose refund key was used. So it now empties its pot, and any remainder becomes a Gift.

Two other agents then attacked the design on paper. Their 27 findings are fixed above, or stand under Weak points, but the fixes themselves haven't been run.

**Not run:** the other checks, TypeScript, real suppliers, starts and renting, hearing, the Benchmark, or a whole beat's speed.

## 8. Weak points

1. **A beat may be too slow.** Regrouping 28,800 words for four Phones took 64 ms on the Mac. So sound that arrives only fills `Sounds`, and Bubbles are regrouped only when words, Voices, Asks or readers change. Only the comparing was timed, at 1.2 ms for 3,600 Bubbles. The Benchmark's Clips and a made-up two-hour session show early whether it holds. The way out is to set old Bubbles aside.
2. **An End heard after the Receipt changes nothing.** It happens when a tap reaches neither machine before the session ends some other way. The alternative is a give-back.
3. **Figures may move.** A word belongs to the one Person whose guess won.

**Worse than another design**
- If the Front desk is down for the whole end of a session, and over 4 minutes more, what the session cost since it was last heard is never billed.
- An Account deleted within a minute before a lost disk comes back with the copy.
- If Credits run out while the Front desk is down, the session runs on, and the Host owes the difference.
- A page could claim an early tap to pay less. So an End never counts from before the session last heard the Host's Phone.

**Rejected**
- *Entries without their moves.* Mending a rule would change old balances.
- *Waiting for a late End before printing.* No wait is long enough.
- *Sessions calling the Front desk.* Needs another key.
