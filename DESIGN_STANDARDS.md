# Design standards

Every change to the Phone page's look is reviewed against these rules. A reviewer never accepts a breach of a ★ rule.

## Look

★ **Proximity: space shows what belongs together.** The gap between groups is a clear step larger than the gap inside one (Williams, *The Non-Designer's Design Book*, "Proximity"; Refactoring UI, "Layout and spacing": start with too much white space). Inside a group it is 4 to 8 px, or 12 to 16 between words and the control they explain, and between groups about 20 to 28. Where one box holds two jobs, a hairline parts them. Bubbles, the Menu, the naming card and small phones have less room, so their gaps are smaller.

★ **White space: the more something matters, the more space it has around it** (Refactoring UI, "Layout and spacing"; Tschichold, *The New Typography*). Empty space is left empty, not filled because it is there.

★ **Alignment: one grid per screen.** Everything on a screen lines up on the same few lines, and things of the same kind share one. Words in rows line up with words, and icons with icons. On a 393 px wide phone, the page's edge is at 20, what a box holds at 34, and words beside an icon at 68, with the first two mirrored on the right. On Start and You're invited, what a row opens starts at 68 too, where the row's words start. A title starts where what it heads starts. Lining up with another kind's line isn't enough (Müller-Brockmann, *Grid Systems in Graphic Design*; Williams, "Alignment").

★ **Nested corners are concentric.** A rounded shape inside another has the outer shape's corner minus the gap between them.

★ **Edge to edge: the page fills the whole screen.** What scrolls runs on under the clock and Safari's controls, from the top of the screen to its bottom, and no blank strip or fade covers it on the way. A panel that opens makes the page longer. Only the Menu's list scrolls inside itself, when it is too long for the screen, and only the row of other Groups swipes sideways, fading out at the screen's edge. Only the Menu, the naming card and the "Latest" button are pinned, clear of Safari's controls. Nothing ends in a visible cut, a shadow included (the owner, 22 December 2026; ADR 194 for where Safari cuts).

**Consistency: same job, same look.** Two things that do the same job look and behave the same everywhere (Nielsen, "10 Usability Heuristics", 4; Williams, "Repetition"). A better look replaces the old one everywhere, or isn't brought in. Google's sign-in button is the one that looks like Google's, not like the page's.

## Hierarchy and type

★ **Visual hierarchy: one thing comes first** (Refactoring UI, "Hierarchy is everything"; Nielsen Norman Group, "5 Principles of Visual Design in UX"). Each screen has one focal point, its large title if it has one, and at most one primary action, a filled blue button. In a session, the focal point is the QR code until people talk, and then the newest Bubble. Everything else is plainly secondary, or tertiary in grey. What is inside a row or panel never outshines its title. While the Account is open, or a Group is being named, the page shows nothing else of Start but the message that the last session is still ending. To make something stand out, first quiet what competes with it. The squint test checks this: in a blurred picture, the focal point is still seen first (Nielsen Norman Group, "Squint Test").

★ **Type scale: every text has one of five text styles** (Bringhurst, *The Elements of Typographic Style*, "Harmony and Counterpoint"; Refactoring UI, "Designing text"). They are named as Apple names its own. On a phone at its usual text size, they are large title 38 px, title 20, body 17, subheadline 15 and footnote 13. A small phone's large title is smaller. The Privacy page's title and the receipt have their own sizes.

**Contrast: different things look clearly different** (Williams, "Contrast"). Two texts of different importance differ at a glance, in size, weight or colour. A slight difference looks like a mistake.

**Typeface: there is one, the phone's own** (Apple, Human Interface Guidelines, "Typography": minimize the number of typefaces). Only the receipt has another, to look printed.

**Emphasis: bold is for what matters, and italics for an aside** (Lidwell, Holden and Butler, *Universal Principles of Design*, "Highlighting"; Butterick, *Practical Typography*, "Bold or italic"). There are two weights, regular and bold. Bold marks titles, speakers' names, buttons, the chosen option and totals. Two kinds of button are quieter, with regular words: the Account's, and a choice that isn't chosen, such as another Group. Italics mark only Voicewell's own asides, never what people said. Nothing is both. Only a link among other words is underlined.

## Meaning

★ **Signifiers: what can be tapped looks tappable** (Norman, *The Design of Everyday Things*). A button has a shape. A choice in the heading is large blue words with a down arrow in a light circle, and large words there that aren't a choice are black with no arrow. A name typed in place of a title is a field without a box: a grey placeholder in the large title's style, and black words once typed. The Account's button stays grey with no arrow: that it is open shows in the card it grows into, drawn as one shape with it. An opened row keeps its weight, and only its arrow turns. A choice along a scale, such as a Size, is a sliding switch: a white piece on a grey track, moved by a tap or a finger to the size chosen, whose words are blue. Someone's name that can be chosen is a white pill, blue once chosen. Nothing tappable is bare words or an unmarked area, and nothing that can't be tapped looks as if it can.

★ **Error prevention: removing and refunding take two taps** (Nielsen, "10 Usability Heuristics", 5). For a name, a Group or a refund, both are on the same spot, with no explanation. The first tap on a name's X, or on the red Leave Group row, turns it into a red button that says what it does, such as "Remove Ida" or "Delete Sam". A refund's button is red from the start, and the first tap turns its words, such as "Refund $10.00", into "Confirm refund of $10.00". The second tap does it. A tap on anything else puts it back, and so does another amount to refund. Delete Account and End session open to a red button beneath them.

★ **Each colour means one thing, and never alone.** A colour keeps one meaning everywhere, such as red for danger only, and everything without a meaning is neutral. What a colour says is also said by a word or mark, for readers who can't tell colours apart (WCAG 2.2, 1.4.1 "Use of Color").

## Motion

★ **Feedback and mapping: what opens comes from what was tapped, and closes back into it** (Norman, *The Design of Everyday Things*). What wasn't tapped keeps its place and size, but for what must make room.

## Words

★ **Short, plain and calm.** A button's label is a short verb phrase, but for "Latest" and "Done", the owner's exceptions. "Try again" may stand alone. A message says what happened and what to do, and leaves out what the screen already shows. It stands on the place the person is on, never on a screen of its own. The exception is the tab opened to buy Credits, which says there how that went.

**One name per thing.** A thing is called by its glossary name wherever a person would know it.

## Icons

**An icon has the colour of its words.** Those are the words of its own row or button. The mark that ends a row is as quiet as the value beside it.
