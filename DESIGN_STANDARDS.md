# Design standards

The rules the Phone page's look is held to at review, on every screen: the session, sign-in, Groups, Credits, and the Viewer's phone, which draws the real Phone page (ADR 173); the rest of the Viewer is outside them. Each ends with how it is held: *checked* when a check in `scripts/check` fails on a breach, naming the rule; *judged* when only review can tell. A reviewer never accepts a breach of a ★ rule. ADR 189 records why the look is this one.

The **specimen page** shows every token and component together, in light and dark: `phone_page/specimen.html`, served at `/specimen.html` and linked from nowhere. Open it before changing the look, to see what already exists.

**Words.** A **token** is a named value in `phone_page/src/tokens.css`, the one place a raw colour, size, spacing step, corner, shadow or timing is written. The **Voicewell colour** is the teal token `--accent`. Product concepts use the glossary's words.

## The captions are the hero

★ **Everything else gets out of the way.** The captions are the product: a screen in a session is its Bubbles, on the plain page tint, with as little around them as a reader can manage with. Controls float over the captions rather than taking a strip of their own (ADR 175). A new element on the session screen earns its place by what a reader would miss without it, said in the pull request. *Judged.*

## Foundations

★ **Tokens only.** Every colour, text size, spacing step, corner, shadow and timing is a token, and the look lives in the style sheets. A value no token holds becomes a new token in `tokens.css`, with a light and a dark value for a colour, under one of its titled comments so the specimen page shows it. *Checked (Stylelint holds the style sheets to tokens; Biome holds styles out of code); which token, and whether a new one was needed, judged.*

★ **One spacing scale and one shared margin.** Space comes from the six steps `--space-xs` to `--space-xxl`, and every screen edge is `--margin`. A gap that looks wrong takes the nearer step. *Judged.*

**The phone's own font, at the phone's own size.** Text is the system font, sized by the text-size tokens, which are in em of the body size, so on iPhone it grows with the phone's text-size setting like a normal app's. *Judged.*

★ **Colour says one thing each.** The Voicewell colour marks what can be tapped. Red marks danger only, such as End session and deleting; green only that the mic is on; Speaker colours only Voices; amber only a Bubble not translated; yellow only a correction's glow. Everything else, including tappable rows and Bubbles, is neutral. *Judged.*

**Light and dark follow the phone.** Every colour token has a light and a dark value, and the Phone page follows the phone's setting; the Viewer stays light. *Judged.*

## Captions

★ **Bubbles read like a group chat.** Every Bubble sits on the left, with its Voice name in that Voice's Speaker colour, since a Phone belongs to no one Voice. The name always shows with the colour, so a reader who can't tell colours apart still knows who spoke. *Judged.*

**One quiet mark per word kind.** Final words are plain; Partial words have a dotted underline. A new word kind gets one quiet mark of its own, drawn from tokens. *Judged.*

**A correction marks only what it changed.** The words a correction changed glow softly and fade in where they stand; a Bubble whose Voice changed marks its name and colour instead. *Judged.*

**Effects live in the runner.** Typing, glowing and every other effect are drawn by the Phone page's runner alone, so a change to the look moves no Benchmark Metric. *Judged.*

## Motion

★ **What is tapped grows from what was tapped.** A pop-up opens out of the thing tapped, keeping its corners, and closes back into it: the menu from its button, the naming card from its Bubble (ADR 175). *Judged.*

**Short, springy, and only to help a reader follow.** Motion uses the `--motion-*` timings, and what grows uses `--spring`; each motion shows where something came from or went. The phone's Reduce motion setting stills every motion: its timing token is set to `0s` in the Reduce motion block of `tokens.css`, or, for a mark that must still show, as the correction glow does, its own Reduce motion block shows it still. *Raw timings checked; the rest judged.*

## Icons

★ **One icon set.** Icons are Phosphor in its Light weight, taken only through `phone_page/src/icons.tsx`, each drawn in the colour of the text around it. A new icon is added there and to its `EVERY_ICON`, so the specimen page shows it. *Where icons come from checked (Biome); the rest judged.*

## Words on screen

★ **Short, plain and calm.** A button's label is a short verb phrase, such as "Invite people" or "End session". A message says what happened and what to do, in a calm sentence ending in a full stop. *Judged.*

**Each thing has one name.** A screen calls a thing by its glossary name wherever the glossary has one a person would know, such as Voice name, and by the same name on every screen. *Judged.*

## Changing the look

**The specimen page shows it.** A change that adds a component, or a new state of one, adds it to the specimen page in the same change, so the owner reviews the whole look in one place. *Judged.*
