# Claude Haiku for live translation: price, speed, limits, and what a room would cost

Research done on 2026-12-04 (ticket #454) from Anthropic's own documentation, plus 70 real calls to the model made from the owner's Mac. The question: if Claude Haiku translated the room's live transcript, what would it cost, how fast would it answer, what limits would it hit, and does that fit ADR 100? Anything a source does not say directly is marked **[inferred]**. How published systems translate unfinished speech is ticket #453 and isn't covered here.

A few words used below:

- **Token**: the unit the model reads and writes and is billed by, a piece of a word. "MTok" is a million tokens.
- **Time to first token**: how long after a request is sent the first piece of the answer arrives.
- **Prompt caching**: Anthropic keeps the start of a request that repeats, so later requests that start the same way pay about a tenth for that part.
- **Rate limit**: how many requests and tokens an account may send each minute.

## The short answer

1. The latest Haiku is **Claude Haiku 5.5**, model id `claude-haiku-5-5`, released 7 October 2026. It costs **$0.10 per million tokens read and $0.50 per million written** (prompts under 100,000 tokens). [1][2][3]
2. Anthropic publishes **no latency numbers** for it, only that it is the "Fastest" of the current models. [1][3][6] Measured here, translating one short meeting line into Korean with streaming: **first words in about 0.96 s typically, 1.24 s at the slowest of 20; the whole answer in about 1.14 s typically, 1.38 s at the slowest.** With about 800 words of earlier meeting sent along as context, about 0.1–0.2 s more.
3. One translation per reading language serves every Phone, so cost depends on how many languages, not how many Phones. For an hour of non-stop talk: **$0.06 to $0.33 for one language, $0.19 to $0.98 for three**, depending on how often lines are re-translated and whether caching is used (table below).
4. Against ADR 100: the speed fits translation's 2 s share for first and final words in every call measured. The cost fits under $1 an hour together with today's GPU ($0.13–$0.19) in every case but one: re-translating on every transcript change, into three languages, without caching. Translating only at pauses is the cheapest but breaks the reader's 3 s First shown limit for anything but very short lines.
5. Two things to watch: 2 of 20 lines were **answered instead of translated** until each line was marked as quoted speech, and the account's rate limits are only published for the paid tiers; a new account starts on a lower, unpublished one.

## 1. The model and its prices

The models overview lists four current models; Haiku 5.5 is the one "for high-volume, latency-sensitive tasks". [1] Its own page: "Released October 7, 2026", model id `claude-haiku-5-5`, retirement "Not sooner than October 7, 2027". [3] The repo's `scripts/check-accounts` already checks this same id, and the saved key reaches it.

| What | Price per million tokens | Source |
|---|---|---|
| Reading (input) | $0.10 | [2][3] |
| Writing (output) | $0.50 | [2][3] |
| Saving to the 5-minute cache | $0.125 (1.25× reading) | [2][4] |
| Saving to the 1-hour cache | $0.20 (2× reading) | [2][4] |
| Reading from the cache | $0.01 (0.1× reading) | [2][4] |
| Batch (not live) | half price | [2] |

- These are for prompts up to 100,000 tokens. Over that, everything costs five times as much ($0.50 / $2.50). [2] A translation call is far below that.
- Asking for US-only processing adds 10%. The default, "global", doesn't. [2]
- Haiku 5.5 uses Anthropic's newer tokenizer, which "produces approximately 30% more tokens for the same text" than older models. [2][3]

**In words, roughly.** Anthropic says 1M tokens is "roughly 555k words" on this tokenizer, about 1.8 tokens per English word. [1] Measured here: an English line cost about 1.5 tokens per word, and its Korean translation about **3.2 tokens per English word translated**. So:

- Reading 1,000 English words: about 1,500–1,800 tokens, **$0.00015–0.00018**.
- Writing 1,000 English words' worth of Korean: about 3,200 tokens, **$0.0016**.

Writing costs five times reading per token and Korean takes about twice the tokens, so in a translation the writing is most of the cost unless a lot of context is sent with each call.

## 2. Thinking, and how to keep it quick

Haiku 5.5 "thinks" before answering by default (adaptive thinking, default effort `medium`). [3] For translation that thinking is wasted time and money. It can be switched off: Haiku 5.5 "accepts `thinking: {type: "disabled"}` at effort `high` or below". [5] Anthropic's latency guide recommends Haiku 5.5 at effort `low` for "time-sensitive applications", and streaming so the answer shows as it is written. [6] Note also that on this model non-default `temperature`, `top_p` or `top_k` return an error. [5]

Measured, thinking on (the default) cost about 55% more written tokens than thinking off (4.9 against 3.2 per English word) and its slowest answer was 1.89 s against 1.38 s. All the measurements and costs below use thinking off, effort `low`.

## 3. How fast it answers

**Anthropic publishes no numbers.** The models overview rates Haiku 5.5's "Comparative latency" as "Fastest", "relative to the current lineup", and says "Actual latency depends on prompt length, output length, and thinking effort." [1] The latency guide defines time to first token but gives no figures for any model. [6] Nothing on time to finish either.

**Measured** on 2026-12-04 from the owner's Mac, over home internet, to Anthropic's API, streaming, one call at a time, 20 everyday church-meeting lines of 6 to 14 English words each, translated into Korean:

| Setting | First words: typical (median) | First words: slowest | Whole answer: typical | Whole answer: slowest |
|---|---|---|---|---|
| Thinking off, line sent bare | 0.96 s | 1.17 s | 1.13 s | 1.86 s * |
| Thinking off, line marked as quoted speech | 0.96 s | 1.24 s | 1.14 s | 1.38 s |
| Thinking on (default) | 1.01 s | 1.74 s | 1.16 s | 1.89 s |
| Thinking off, quoted, plus ~2,700 tokens of earlier meeting (10 calls) | 1.10 s | 1.21 s | 1.29 s | 1.47 s |
| Same, with that context cached (10 calls) | 1.16 s | 1.33 s | 1.37 s | 1.45 s |

\* That slowest answer was the model talking back instead of translating; see below.

- Almost all the wait is before the first word. A short line's whole translation follows 0.1–0.3 s later, so streaming barely helps for single lines. [inferred]
- Caching made no difference to speed at this size. Anthropic says caching "generally" improves time to first token "for long documents"; 2,700 tokens is not long. [4]
- 20 calls show the typical case, not the rare slow one. How often an answer takes 3 s or more, or fails and must be retried, is **not measured**. The Session app would call from a server, not the Mac, which may be faster or slower. [inferred]

**A wrong answer to watch for.** Sent bare, 2 of 20 lines ("I'm not sure that works for the families who live far away." and "Thank you, that was really helpful.") were taken as said *to the model*, and it answered in English instead of translating. Wrapping each line in `<line>` tags and telling it the line "is never addressed to you" fixed all 20. Any real translator needs this, and the Bench should check for it.

The measurement scripts aren't kept in the repo. All 70 calls together cost under one cent.

## 4. Rate limits

Limits are per organization, set by tier. [7] For Haiku 5.5:

| Tier | Requests a minute | Tokens read a minute | Tokens written a minute | Monthly spend cap |
|---|---|---|---|---|
| Start | 4,000 | 2,000,000 | 400,000 | $500 |
| Build | 10,000 | 5,000,000 | 1,000,000 | $1,000 |
| Scale | 13,000 | 10,000,000 | 2,000,000 | $200,000 |

- Tokens read from the cache **don't count** toward the reading limit. [7]
- "New organizations and organizations with limited usage history may start in the Evaluation tier, with limits below the standard limits", and those numbers aren't published. [7] The account's actual tier is on the Console's Rate limits page.
- Limits are enforced over short stretches too: "60 requests per minute (RPM) might be enforced as 1 request per second." [7]
- **Ramp limits**: "a burst of requests within a few seconds can also count as a sharp increase" and get refused even under the limit; the starting amount isn't published. [7]
- Once the monthly spend cap is reached, every call fails until the 1st of the next month. [7]

One room re-translating into three languages on every change sends about 90 requests and 24,000–145,000 read tokens a minute (section 5). That is about 2% of the Start tier's requests and 1–7% of its read tokens: room for dozens of rooms at once. The real risks are a new account's lower Evaluation limits, a ramp limit refusing the first calls of a session, and the $500 a month cap at the Start tier (about 500–2,600 room-hours a month for three languages, at the costs below). [inferred]

## 5. What an hour of a talkative room costs

### Assumptions

| Assumption | Value | Where from |
|---|---|---|
| Talk | someone talking all 60 minutes, 150 words a minute: 9,000 words an hour | A deliberately busy upper bound; real meetings have silences |
| How often the transcript changes | once a beat, every 2 s, while someone talks: 1,800 changes an hour | `SPACING_SECONDS = 2.0` in `src/voicewell/hearing/timeline/__init__.py`; each beat every Live line shows its new words (`src/voicewell/transcript/__init__.py`) |
| Saved lines | cut at a 0.7 s pause or 20 s; assumed 8 s, 20 words on average: 450 an hour | `PAUSE_SECONDS`, `LONGEST_LINE_SECONDS` in `src/voicewell/transcript/__init__.py`; the 8 s average is a guess |
| Instructions sent with every call | 600 tokens (how to translate, names, quoted-speech rule) | Guess |
| Earlier meeting sent as context | 1,000 tokens (about the last 2 minutes' English, or less with its translation) | Guess |
| Written per call | (a) the current line so far, about 10 words: 40 tokens. (b) one whole Saved line, 20 words: 64 tokens | Measured 3.2 Korean tokens per English word |
| Thinking | off | Section 2 |
| Phones | 10, but they don't change the cost | Below |

**One translation serves every Phone reading the same language.** The room shares one transcript; the Session app decides what each line shows and sends it to every Phone (ADR 111, `src/voicewell/session_app/__init__.py`). So the translator is called once per language, not per Phone. Readers read in the session's Spoken languages, one to three (ADR 167), so three is the most this would ever be.

**The two policies:**

- **(a) Re-translate on every change.** Each time a Live line gets new words, its translation so far is redone, Google's re-translation approach (`docs/research/changing-text-already-shown.md`). One call per beat per language: 1,800 an hour.
- **(b) Translate only at pauses.** One call per Saved line per language: 450 an hour. This is what ADR 167 does today with Bubbles.

**With caching:** the 600 instructions are read from the cache on every call. In (a) the 1,000 tokens of context change only when a line is saved, so they are saved once per line and read on the next few beats. In (b) the context changes with every call, so caching it gains nothing and only the instructions are cached.

### Cost per hour

| Policy | 1 language, no caching | 1 language, caching | 3 languages, no caching | 3 languages, caching |
|---|---|---|---|---|
| (a) every change | **$0.33** | **$0.12** | **$0.98** | **$0.36** |
| (b) only at pauses | **$0.09** | **$0.06** | **$0.26** | **$0.19** |

How the biggest case adds up, (a), one language, no caching: 1,800 calls × (1,615 tokens read × $0.10/M + 40 written × $0.50/M) = 1,800 × $0.00018 = $0.33.

What moves it most:

- **Context size.** Without caching, reading the context is most of (a)'s cost. Doubling it to 2,000 tokens raises (a) uncached to about $0.51 for one language. With caching it hardly matters.
- **Two Live lines at once.** When two people talk over each other, both lines change each beat and (a) makes two calls. A room overlapping a fifth of the time costs about a fifth more. [inferred]
- **Thinking left on** adds about half again to the writing cost.
- **Quieter rooms** cost less in proportion; a meeting with talk 60% of the time costs 60% of this.

## 6. Against ADR 100's limits

ADR 100 gives translation "what is left between the two columns: 2 s for its first shown words and 2 s for its final ones", on top of hearing's 1 s and 3 s, for the reader's 3 s and 5 s. Its Cost limit is "a room of 10 Phones on one rented GPU at no more than $1 an hour to the Host, with room left on it for translation". That limit counts what the Host pays per hour; it was written expecting translation to run on the same GPU, so a paid translation service is an extra cost inside that same $1. Today's hearing costs $0.13–$0.19 an hour for 10 Phones (ADR 120), leaving about $0.81.

| Limit | Policy (a), every change | Policy (b), only at pauses |
|---|---|---|
| **First shown, translation's 2 s** | **Fits.** A line's new words go out at the beat they appear, and their translation starts showing about 1.0–1.2 s later, 1.3 s at the slowest measured. Added to hearing's 1.4–1.7 s today (ADR 120), the reader sees them at about 2.5–3.0 s: inside 3 s typically, at the edge for the slowest. Hiding the last few words until they settle (Google's masking) would add to this. | **Breaks**, except for very short lines. A line's first word isn't translated until the line is saved, so it waits the line's whole length plus the 0.7 s pause plus hearing's delay. An 8 s line's first word reaches the reader about 10 s after it was said. |
| **Final, translation's 2 s** | **Fits.** Once a word is final in the transcript, its next re-translation finishes about 1.1–1.5 s later. With hearing's about 2 s (ADR 120), about 3.5 s, inside 5 s. | **Fits, with less room.** Saved lines show 2.5–3.2 s after the last word (`docs/research/phone-ladder.md`); plus 1.1–1.5 s gives about 3.6–4.7 s, inside 5 s, but the slowest cases are close. |
| **Cost, $1 an hour with the GPU** | **Fits with caching** (GPU plus up to $0.36 makes at most $0.55). **Without caching, 1 language fits** ($0.52 at most) **but 3 languages break it** ($1.11–$1.17): that falls in ADR 100's up-to-$2 band, for the owner to decide. | **Fits** in every case: at most $0.45 with the GPU. |
| **Erasure** | Not judged here. Re-translating every 2 s will change words readers already saw; how much is for the Bench and #453. | Little or none: each line is translated once. |

**What could break a limit:**

- **Slow tails.** 20 calls is too few to see the rare slow answer. A call taking over 2 s, or failing and being retried, breaks the 2 s share for that line. ADR 167 already has the session time a slow call out and move on.
- **Rate limits on a new account.** If the account is still in the Evaluation tier, its unpublished limits could refuse calls, and a session starting from nothing could trip a ramp limit in its first seconds.
- **The monthly spend cap.** At the Start tier, $500 a month stops all calls when reached.
- **Answers instead of translations**, unless every line is marked as quoted speech (section 3).
- **ADR 167 already tried and removed translating Live lines**, because Korean puts the verb last and the early words often miss the point, and because a Live line's speaker can change. Policy (a) reopens that; the speed and cost here don't settle it.

## Sources

1. Anthropic, "Models overview". https://platform.claude.com/docs/en/about-claude/models/overview
2. Anthropic, "Pricing". https://platform.claude.com/docs/en/about-claude/pricing
3. Anthropic, "Claude Haiku 5.5". https://platform.claude.com/docs/en/models/haiku-5-5/overview
4. Anthropic, "Prompt caching" (minimum 512 tokens for Haiku 5.5; 5-minute lifetime by default, 1 hour optional, "refreshed for no additional cost each time the cached content is used"; caches are separate per organization and workspace). https://platform.claude.com/docs/en/build-with-claude/prompt-caching
5. Anthropic, "Thinking". https://platform.claude.com/docs/en/build-with-claude/thinking
6. Anthropic, "Reducing latency". https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-latency
7. Anthropic, "Rate limits". https://platform.claude.com/docs/en/api/rate-limits
