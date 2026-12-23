# Design review: picturing, measuring and marking Screens

What the `design-review` skill needs to know of this repository. The rules are in `DESIGN_STANDARDS.md`.

## Picturing and measuring

`scripts/design-review draw "<Screen>"…` begins a review of each Screen as it opens. It pictures the Screen, measures what it shows, and says where each file is. Every review has a folder of its own, so none is lost. It refuses a name that isn't a Screen's and lists the ones that are.

**The picture** is the whole phone, the owner's iPhone screen at the default text size. The page starts under the clock and ends where Safari's controls begin; around it is only the page's own colour, with the phone's black island over it at the top. The controls themselves aren't drawn.

**What scrolls only looks cut off in the picture.** On a phone it goes on under the clock and the controls, so scrolling content cut at the page's two ends, `page.top` and `page.bottom`, is no fault. It is one when it stops, fades or is covered before it gets there, or when something that doesn't scroll, or its shadow, is cut there.

The names, figures and what people say are made up: judge the page's own words, and how it shows theirs. "Continue with Google" is a plain stand-in: a phone shows Google's own button in its place, so its look isn't judged.

**The measurements** list the `page` first, then each thing in view, from the top down, by an id:

- `words`: a run of words, however many lines it takes. Lines that wrap or are centred start and end where the longest does.
- `icon`: the square an icon is drawn in. Icons of one size share an edge though their drawings fill the square differently.
- `control`: all that can be tapped as one, which may reach past what shows.
- `surface`: a card, panel or Bubble, or another shape with a look of its own.

`left`, `right`, `top` and `bottom` are places on the phone, for comparing one thing with another. With something open over the page, only that is measured, as the page behind is dimmed and out of reach. Hairlines and shadows aren't measured.

`colour` is what words and icons are drawn in. `fill` is a control's or surface's own colour; a control without one shows no shape of its own. `corners` is how round it is: one number, or four, clockwise from the top left. `tappable: false` is on a control that can't be tapped now.

## Marking

Write each Screen's marks to the file `draw` named for them, then run `scripts/design-review mark <marks file>…`. They are drawn on that review's own picture, even if the page has changed since. It gives the marked picture and each finding under its rule, or refuses, saying what to change.

```json
{
  "keylines": [
    { "edges": ["words-1.left", "surface-1.left", "surface-1.right", "control-5.right"], "says": "the outer edges: title, cards and button" },
    { "edges": ["words-2.left", "words-4.left"], "says": "where the words start" }
  ],
  "groups": [
    { "each": [["words-2", "control-1"], ["words-4", "control-2"]], "says": "a question and its answer" }
  ],
  "wrong": [
    { "things": ["icon-4"], "rule": "One grid per screen", "says": "the bin stands a little right of the icons above it" },
    { "between": ["control-1.bottom", "words-4.top"], "rule": "Space shows what belongs together", "says": "the first answer stands as close to the next question as to its own" }
  ]
}
```

- **`keylines`** are lettered A, B, C in order, five at most. `edges` are the measured edges that stand on the line, at least one of them on something that shows. All its left edges must be at one place, and all its right edges at one place; with both, it is drawn as a pair with one letter.
- **`groups`** are what belongs together, shaded, three kinds at most; `[]` when the Screen is one group. `each` lists the things in each group of one kind. A shade that would cover part of something outside its group is refused.
- **`wrong`** is what looks wrong, boxed in orange; `[]` when nothing does. `things` boxes measured things. `between` boxes the space between two measured edges that face each other, for a gap or for a place where nothing was measured; `page.top` and `page.bottom` are edges too. `rule` is the title of a rule in `DESIGN_STANDARDS.md`, and one that isn't there is refused.
- **`says`** is the caption, in plain words, with no pixels in it.
