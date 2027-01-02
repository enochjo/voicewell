# Read and name

In a session, each person reads who said what in their own language. They can see a translated Bubble's words as heard, and give a Voice a name that everyone then sees. The Group remembers that voice, unless they switch that off.

## Sub-features

- `read.caption`: what is said shows in the reader's language.
- `read.in-doubt`: a word that may have been misheard is grey, in any language.
- `read.as-heard`: a translated Bubble opens to the words as heard.
- `read.change-language`: the Menu's Language changes the Turn being said and all that follow. Finished Turns stay as they were read.
- `name.voice`: a name given on one phone shows on every phone.
- `name.remember`: the Group keeps the voice unless Remember this person is switched off. Its next session then names that voice by itself.

## How to get to it (user POV)

- Join a session, as Host or Guest, and read.
- Tap a translated Bubble for the words as heard.
- Tap the circle beside a Bubble, which has a `?` until it is named, for Who is this?
- Open the Menu for Language.

## Driving it with verify

Preconditions: the baseline.

`$verify drive <run> read-and-name < .claude/skills/verify-voicewell/features/read-and-name.steps`

- **Caption (`read.caption`).** `1-caption` has Korean Captions, and `3-unnamed` the same Turns in English.
- **In doubt (`read.in-doubt`).** The last word of Voice 2's Turn is grey and the rest is black: "NEAR." in `1-caption`, and "near." in `3-unnamed`.
- **As heard (`read.as-heard`).** `gil taps Words as heard`, and `2-as-heard` has the English beneath the first Caption.
- **Name (`name.voice`).** Fay names Voice 2 Bob. `5-named` and `6-named-for-others` have Bob on both phones, on his earlier Bubbles too.
- **Remember (`name.remember`).** `owner runs voices` has no voice for Film night before Save, and Bob after it. In the next session, `8-remembered` has Bob with nobody naming him, and Ann as Voice 1. Fay then names her with the switch off, in `9-not-to-remember`, and `owner runs voices` still has only Bob.
- **Change language (`read.change-language`).** `fay taps 한국어` in the Menu. `7-language-changed` has the first Turns still in English, and Korean from the Turn being said on.

## Gotchas

- Only a picture shows which words are grey. `.aria.txt` has them like any other.
- `.aria.txt` has the words as heard even while a Bubble is shut. It is open only if its `Words as heard` says `[expanded]`.
- A circle's name is `Name Voice 2` before and `Name Bob` after.
- Voices are numbered as they are first heard: Ann is Voice 1 and Bob is Voice 2.
