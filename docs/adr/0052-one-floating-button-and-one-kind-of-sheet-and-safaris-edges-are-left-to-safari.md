# 52. One floating button, one kind of sheet, and Safari's edges are left to Safari

**Status:** Fixed by the owner (ADR 61). ADR 91, also fixed by the owner, removes its journey tests while the Bench is the work; the rest stands.

The Phone page has no tab bar and no bar of controls. One floating button at the top right opens a sheet: Groups, Credits and You first, then what belongs to the screen, such as the mic, the people, the invite, the reading language and ending or leaving in a session. Every interruption is that same kind of sheet, a card that slides up and is flicked down from anywhere: confirmations, the session's end, the Credits warning and every task. In a session the button shows the mic's state as a ring around it.

The strip around the camera and clock, and the band around Safari's own bottom bar, are left to Safari. Nothing is designed to be drawn there. Each screen's top and bottom edges are one flat colour, so whatever Safari paints there blends with the page. Sheets don't dim the page behind them; they sit flush on the bottom edge and carry a shadow. A sheet with a text box keeps its button directly under the box and stays above the keyboard.

Screen parts come from an established, maintained kit, never built by hand when the kit has one: sheets, lists, buttons, text boxes, notices, icons and keyboard handling. Only what no kit offers is our own, such as the chat-style bubbles and the mic button. The kit is chosen by one test page on the owner's iPhone. Ionic is the candidate. It is maintained, behaves like an iPhone app out of the box, and handles the keyboard in sheets. Its cost is that it scrolls a box inside the page, which keeps Safari's full bottom bar on screen instead of shrinking it to a small pill while reading, about one line of words less in a session.

Safari on the iPhone is the one browser the page is designed, polished and checked by hand on, but not the only one it serves. A guest arriving by link may hold an Android phone, so the page must work well in Chrome on Android, with the same iPhone-style look rather than the kit's Android style, so there is one design to keep cohesive. On a laptop the page is a phone-width column in the middle of the screen, usable for a Host managing Groups or Credits but not designed for it. No screen asks people to add the page to their Home Screen, because few would take the extra step and guests always arrive by a link.

The buttons are in English, with few words and familiar icons. Each reading language is shown in its own script, such as 한국어 or Español, and a reader's language starts as the phone's own whenever that is one of the session's Spoken languages, so a guest who reads no English reads in their language without a tap.

We chose this because what the owner cares about is a page that feels like a good iPhone app and keeps working, not squeezing the last strip of screen. Safari decides what happens at its own edges and only a real iPhone shows it, so a design that doesn't depend on them can be checked automatically, while a design that does would need the owner's phone for every change. One button and one kind of sheet mean one pattern to build and nothing decided case by case.

## Considered options

- **Drawing into the camera strip and under Safari's bottom bar.** Rejected: Safari paints those areas itself while the page is still, and only a real iPhone shows the result, so every change would need a check on the owner's phone.
- **Vaul for sheets.** Rejected: its maintainer has marked it unmaintained.
- **Hand-built sheets, lists and buttons.** Rejected: established kits have already fixed keyboard, focus and dragging problems that hand-built parts would meet one by one.
- **shadcn/ui.** Not chosen while Ionic is the candidate: it looks like a website rather than an iPhone app, and its sheet is Vaul.
- **Konsta UI.** Not chosen: it also scrolls a box inside the page, with less included than Ionic.
- **A tab bar, or meeting controls in a bar at the bottom.** Rejected: a pinned bar takes 10 to 20% of the screen.
- **The floating button at the bottom right.** Rejected: new words arrive at the bottom, where the button would cover them.
- **Alerts, sheets, banners and notices as separate kinds.** Rejected: four pieces to build and a rule to choose between them, for no gain people would notice.
- **Translating the buttons into the phone's language.** Put off: every wording change would need translating, and longer words in other languages can break a screen. It returns if guests struggle.
- **Figma for designing screens.** Rejected: it can't show how Safari, the keyboard and scrolling behave, and it would be a second copy of the design that drifts from the code.

## Consequences

- The meeting's name and clock live in the button's sheet, not in a header.
- Behaviour is checked by journey tests in Playwright, one per thing a person does, start to finish, with a shorter screen standing in for the keyboard wherever there's typing; their screenshots are what the owner reviews. They run in Safari's engine and in Android's Chrome. They are the one kind of test outside the three seams, with a time limit of their own (ADR 39). The owner checks on a real iPhone once per milestone.
