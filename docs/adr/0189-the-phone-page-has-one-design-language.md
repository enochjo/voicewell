# 189. The Phone page has one design language

**Status:** Accepted for spec #1061, written for #1068. It takes over ADR 175's "the look follows Apple's own apps"; the rest of ADR 175 stood until ADR 190 replaced it. ADR 192 settles the shape of its controls.

Every screen of the Phone page, and so the Viewer's phone (ADR 173), follows one design language: rules in `DESIGN_STANDARDS.md`, values in one style sheet of tokens, `phone_page/src/tokens.css`, a check that fails any raw value outside the tokens, and a hidden specimen page showing every token and component. Its one idea is that **the captions are the product, and everything else gets out of the way.** The look follows Apple's own apps, laid out as a group chat: every Bubble on the left with its Voice name in its Speaker colour, a small palette whose one Voicewell colour marks only what can be tapped, the phone's own font, and one spacing scale.

We chose this because, with no written look, every agent that touched a screen invented one inline (about twenty colours, several near-duplicates, sizes picked case by case, word kinds marked by a mix of grey, italics and fading) and the owner, who isn't a designer, corrected screens one by one. The direction is B of three the owner compared on a phone (#1063), drawn from iMessage, Telegram, WhatsApp and Notes' dictation.

## Considered options

- **Keep one sentence in ADR 175 and judge each screen.** Rejected: it named a reference but no values, so each screen drifted, and nothing caught it.
- **A look of our own, with a custom font or patterned backgrounds.** Rejected: it competes with the captions, and the phone's own font shows every script properly at once.
- **Each platform's own look: Apple's on iPhone, Google's on Android.** Rejected: two looks to keep for one small team. WhatsApp and Telegram look the same on both, and readers find that natural.

## Consequences

- A value no token holds becomes a token, which the owner sees on the specimen page; changing a token changes every screen that uses it, and the Viewer with them.
- Android readers see an Apple-like look, a known trade-off.
