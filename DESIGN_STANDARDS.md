# Design standards

The rules the Phone page's look is held to at review, on every place: Start, the session with its Waiting, Ended and You're invited, and the Viewer's phone, which draws the real Phone page (ADR 173); the rest of the Viewer is outside them. Each ends with how it is held: *checked* when a check in `scripts/check` or a test in `scripts/test` fails on a breach, naming the rule; *judged* when only review can tell. A reviewer never accepts a breach of a ★ rule. ADR 189 records why the look is this one.

The **specimen page** shows every token and component together, in light and dark: `phone_page/specimen.html`, served at `/specimen.html` and linked from nowhere. Open it before changing the look, to see what already exists.

**Words.** A **token** is a named value in `phone_page/src/tokens.css`, the one place a raw colour, size, spacing step, corner, shadow or timing is written. The **Voicewell colour** is the teal token `--accent`. Product concepts use the glossary's words.

**Sources.** Where a rule comes from a book, it cites it, as the coding standards cite theirs. Four sources stand behind these rules, each for its own part:

- **Refactoring UI** (Wathan and Schoger) for the look: hierarchy, spacing and alignment. It isn't free to read, so a rule taken from it says the whole rule here, never only its chapter.
- **The Design of Everyday Things** (Norman) for behaviour: what can be tapped shows that it can, and every action answers where the reader is looking.
- **Practical Typography** (Butterick, free at practicaltypography.com) for type and figures.
- **Apple's Human Interface Guidelines** (free at developer.apple.com/design/human-interface-guidelines) for iPhone's own conventions, such as the safe areas, the keyboard and text size. Where these rules are silent, the Guidelines decide.

## The captions are the hero

★ **Everything else gets out of the way.** The captions are the product: a screen in a session is its Bubbles, on the plain page tint, with as little around them as a reader can manage with (Refactoring UI, "Hierarchy is everything": what is secondary steps back). Controls float over the captions rather than taking a strip of their own (ADR 190). A new element on the session screen earns its place by what a reader would miss without it, said in the pull request. *Judged.*

★ **Four places, no loading screen.** The Phone page is four places, Start, the session, Ended, and You're invited for a Guest, each with its title top left. Waiting for a session to start happens inside the session, on the start-up bar where the first Bubble will appear (ADR 191); a problem is a calm message on the place the reader is on, never a screen of its own. *Judged.*

★ **One menu button, the reader's to place.** Every place has the same one round menu button, ringed green while the mic is on. The reader drags it anywhere and it docks to the nearer side edge, never into the clock area or onto the home-swipe bar, and it stays where it was put, on every place and on later visits. Its menu grows from it toward the middle of the screen, with its ✕ where the button was; its rows depend on the place (ADR 190). *Judged.*

## Foundations

★ **Tokens only.** Every colour, text size, spacing step, corner, shadow and timing is a token, and the look lives in the style sheets. A value no token holds becomes a new token in `tokens.css`, with a light and a dark value for a colour, under one of its titled comments so the specimen page shows it. *Checked (Stylelint holds the style sheets to tokens; Biome holds styles out of code); which token, and whether a new one was needed, judged.*

★ **No words are ever cut off.** Every word on every place, and on every pop-up open on one, shows whole in every stress state (see *Seeing it rendered*): nothing ends in "…", nothing is clipped by the edge of what holds it or by the screen's edge, and once the reader has stopped scrolling nothing is hidden under the clock, Safari's bar or the keyboard. What doesn't fit on one line wraps; a place that runs long scrolls. *Checked (the drawn Phone page's test fails on words ended in an ellipsis, clipped by what holds them, or reaching past the screen's edge); words covered by a floating control, such as the menu button, or hidden under the clock, Safari's bar or the keyboard, judged.*

★ **One spacing scale and one shared margin.** Space comes from the six steps `--space-xs` to `--space-xxl` (Refactoring UI, "Layout and spacing": a fixed spacing scale). The page runs edge to edge, under the clock and Safari's bar, and scrolls on under them; the margin applies to content, not to the page: no content sits closer than `--margin` (20px) to the edge of the visible area, so at rest each place starts just below the clock and ends just above Safari's bar (Guidelines, "Layout": safe areas). What scrolls under the clock or Safari's bar meets them in their own tint, with no hard edge between the page and the frosted bar, at any scroll and with the keyboard up. A gap that looks wrong takes the nearer step. *Judged.*

## Shapes and layout

★ **Controls share one shape.** Every control (main, quiet and danger buttons, a text field, the start-up bar) is `--button` tall with the corner `--control-r` (12px). Two shapes a reader already knows keep iPhone's own: the round menu button and the switch (ADR 192). *Judged.*

★ **Every button has a shape.** A main button is filled with the Voicewell colour; a quiet button is the same shape tinted with it; a danger button is filled red. No button is bare words, except an action ending a list, so what can be tapped looks it (The Design of Everyday Things, signifiers). *Judged.*

★ **Corners nest.** A surface holding controls (a card, a list, a panel, the open menu) has the corner `--container-r`: the controls' corner plus the gap between them and its edge (12 + 12 = 24px), so their edges run parallel. A QR code in a card nests like a control. A Bubble is a line of chat, not a surface: it keeps its own corners. *Judged.*

**Words sit a step in.** Inside a surface, controls sit `--gap-in` (12px) from its edge and words `--text-in` (16px), so every title, row and message in it starts on one line. *Judged.*

★ **Lists line up.** In a list either every row has an icon or none does, and the hairline between rows starts where the words do. An action that adds to a list ends it as teal words, as in Settings, with no icon. *Judged.*

**A Receipt is printed like a till receipt.** It is set in the phone's monospace and reads top to bottom: a centred head, "Voicewell" and the date and time; a dashed rule; the session, as Computer, Start-up and Session; a dashed rule; the costs, as Computer cost, Tokens in, Tokens out and Translation cost; a dashed rule; the Total, indented right and bold; a double rule; then Credits before and Credits after. It has no foot. Each line is a label on the left and its value on the right; a label or value too long for its line wraps under itself, as an item's second line does on a till, the value on its last line, and a figure's detail, such as a token count's rate, is that second line. Figures are tabular, so their digits line up down the right edge (Practical Typography, "Alternate figures"). The rules are drawn lines, never typed dashes, so they span the Receipt at any width. The same Receipt shows on Ended and in the menu's Receipts. *Judged.*

**Fields say what they are for inside themselves.** A text field shows its purpose as its placeholder ("Group name", "Their name"), with no label above it; a form is a title, its fields, and one main button. Tapping outside closes it. *Judged.*

★ **One grid per screen.** Everything on a screen hangs off the same lines. In a session that is a mark column and a Bubble column: every item of the feed, the Invite card included, sits in the Bubble column with its mark beside it. The start-up bar is not an item of the feed: it spans the page, with no mark. *Judged.*

**Space has a hierarchy.** The gap between groups is a clear step larger than the gap inside one, so the space itself shows what belongs together (Refactoring UI, "Layout and spacing"). A place's title sits top left, and its one main action comes last in its content. *Judged.*

## The eight parts

★ **Every place is built from the eight shared parts.** They live in `phone_page/src/parts.tsx`, styled by `parts.css`, and the specimen page shows each in light and dark. A place that needs something none of them gives adds to a part, or adds a part here and to the specimen page, rather than drawing its own. *Judged.*

1. **Main button**: the one big action on a place, filled with the Voicewell colour.
2. **Quiet button**: a secondary action, the same shape tinted with the Voicewell colour; two may sit side by side.
3. **Danger button**: End session, Delete Account; filled red.
4. **Row**: one line of a list (the menu, Groups, languages, a Receipt), with an icon or none, words, and an optional value, switch, arrow, tick or fold. Rows sit together on one surface.
5. **Panel**: the shape that grows out of what was tapped, such as the Group and I speak choices on Start and You're invited.
6. **Screen title** and **calm message**: one title size, and one style for "what happened, what to do", problems included.
7. **Text field**: its purpose is its placeholder.
8. **Start-up bar**: fills in a neutral colour while the session starts, then turns to the Voicewell colour and becomes Start session for the Host or Join for a Guest.

The round menu button (`menu.tsx`) and the session's Bubbles and marks (`session_view.tsx`) are drawn apart from the parts, since each has one shape of its own; the open menu's rows and buttons are parts.

**The phone's own font, at the phone's own size.** Text is the system font, sized by the text-size tokens, which are in em of the body size, so on iPhone it grows with the phone's text-size setting like a normal app's (Guidelines, "Typography"). The one exception is a Receipt, printed in the phone's monospace as a till prints. *Judged.*

★ **Colour says one thing each.** The Voicewell colour marks what can be tapped. Red marks danger only, such as End session and deleting; green only that the mic is on; Speaker colours only Voices; amber only a Bubble not translated; yellow only a correction's glow. Everything else, including tappable rows and Bubbles, is neutral. *Judged.*

**Light and dark follow the phone.** Every colour token has a light and a dark value, and the Phone page follows the phone's setting; the Viewer stays light. *Judged.*

## Captions

★ **Bubbles read like a group chat.** Every Bubble sits on the left, with its Voice name in that Voice's Speaker colour, since a Phone belongs to no one Voice. The name always shows with the colour, so a reader who can't tell colours apart still knows who spoke. *Judged.*

**One quiet mark per word kind.** Final words are plain; Partial words have a dotted underline. A new word kind gets one quiet mark of its own, drawn from tokens. *Judged.*

**A correction marks only what it changed.** The words a correction changed glow softly and fade in where they stand; a Bubble whose Voice changed marks its name and colour instead. *Judged.*

**Effects live in the runner.** Typing, glowing and every other effect are drawn by the Phone page's runner alone, so a change to the look moves no Benchmark Metric. *Judged.*

## Motion

★ **What is tapped grows from what was tapped.** A pop-up opens out of the thing tapped, keeping its corners, and closes back into it: the menu from its button, the naming card from its Bubble, a choice from its row (ADR 190). *Judged.*

★ **Two motions: open with the spring, close with the snap.** What opens grows with `--spring`. What closes snaps straight back with `--snap`, slowing into place without passing it, solid: it doesn't fade, and what it grew from takes its place in the same frame. Only words inside a shape fade, quickly: out first as it closes, in last as it opens; and only the frosted page behind it fades. A panel springs to its new height when what it holds changes, and the page under it holds still. *Judged.*

**Short, and only to help a reader follow.** Motion uses the `--motion-*` timings; each motion shows where something came from or went. The phone's Reduce motion setting stills every motion: its timing token is set to `0s` in the Reduce motion block of `tokens.css`, or, for a mark that must still show, as the correction glow does, its own Reduce motion block shows it still. *Raw timings checked; the rest judged.*

## Icons

★ **One icon set.** Icons are Phosphor in its Light weight, taken only through `phone_page/src/icons.tsx`, each drawn in the colour of the text around it. A new icon is added there and to its `EVERY_ICON`, so the specimen page shows it. *Where icons come from checked (Biome); the rest judged.*

## Words on screen

★ **Short, plain and calm.** A button's label is a short verb phrase, such as "Invite people" or "End session". A message says what happened and what to do, in a calm sentence ending in a full stop. *Judged.*

**Each thing has one name.** A screen calls a thing by its glossary name wherever the glossary has one a person would know, such as Voice name, and by the same name on every screen. *Judged.*

## Seeing it rendered

★ **A change to the look is seen before it is done.** Reading the code can't show how a place looks, so a change that touches the Phone page is drawn and looked at: `scripts/shoot` draws every place, and every pop-up open on one, in WebKit as an iPhone, in each stress state, and writes a picture of each to `phone_page/shots/`, named for the place or pop-up and the state. The one who made the change opens the pictures of every place and pop-up it touches and looks at each before calling it done, and a reviewer does the same. *Judged.*

The **stress states** are where a look breaks first:

1. At rest, on an iPhone 15 Pro, in light.
2. Scrolled to the middle and to the bottom, on a place that scrolls.
3. With the keyboard up, on a place with a text field.
4. Dark.
5. At the largest text size the phone's setting offers without Larger Accessibility Sizes.
6. On the smallest phone (iPhone SE) and the largest (iPhone 15 Pro Max).
7. With the longest real values: a long computer's name, five-figure token counts, a long Voice name and a long Group name.

**What the pictures can't show.** WebKit drawing as an iPhone is not iPhone: it has no Dynamic Island, no real keyboard and no Safari bar, and it stands in for the keyboard by shortening the screen. So the keyboard states, and what meets the clock and Safari's bar, are looked at on a real phone too before a change to them merges. *Judged.*

## Changing the look

**The specimen page shows it.** A change that adds a component, or a new state of one, adds it to the specimen page in the same change, so the owner reviews the whole look in one place. *Judged.*
