---
name: design-sheet
description: Show the owner how a Screen could look better, as one picture to choose from. Use when the owner asks how a Screen looks or could look better, or after changing how one looks.
---

A design sheet is one picture: today's Screen, marked, beside up to three ideas for it, each really built. **You propose; the owner chooses by eye.** The owner is neither a designer nor a programmer, so use plain words, with no pixels in them.

1. **Picture today's Screen.** Commit your work, then run `scripts/picture "<moment>" ["<name to tap>"...]`. It prints the paths of the picture and of its measurements, which give each thing's id and edges.
2. **Look at the picture** against `DESIGN_STANDARDS.md`. A broken rule isn't an idea: fix it if it's yours to fix, picture the Screen again, and otherwise tell the owner.
3. **Propose up to three ideas, or none.** An idea is a matter of taste that makes the Screen feel better at a glance. "No ideas" is a complete answer: the sheet is then today's Screen alone.
4. **Build each idea**, one at a time, in a throwaway checkout: `git worktree add --detach .claude/worktrees/ideas`.
   - Change the code there and run that checkout's own `scripts/picture`, with the same names.
   - Copy the picture to this checkout's `phone_page/pictures/idea-1.png`, as the next idea's would replace it.
   - Look at it beside today's. Drop the idea if it is no better, breaks a rule or can't be told apart at a glance.
   - Save its change with `git add -A && git diff --cached > <this checkout>/phone_page/pictures/idea-1.patch`, so the chosen one can be built. Then run `git reset --hard` there for the next idea.
5. **Draw the sheet.** Write `phone_page/pictures/<name>-sheet.json` as below and run `scripts/design-sheet` on it. It prints the path of the sheet. Look at it, and make its words plainer where you can.
6. **Show the sheet to the owner**, with one plain sentence for each idea, and ask for a number or "leave it". On GitHub, post it as `docs/agents/pull-requests.md` says.
7. **Remove the checkout**: `git worktree remove --force .claude/worktrees/ideas`. Build the chosen idea properly from its patch, as a change of its own. If the owner's reason is a rule for every Screen, write it into `DESIGN_STANDARDS.md`; a choice about one Screen doesn't go there.

## The sheet's file

```json
{
  "picture": "webkit/in-session.png",
  "lines": [
    { "edges": ["surface-3.left", "surface-5.left"], "says": "where the widest Bubbles start" }
  ],
  "boxes": [
    { "idea": 1, "around": ["words-4", "words-5"] },
    { "idea": 2, "between": ["surface-4.bottom", "surface-5.top"] }
  ],
  "ideas": [
    { "picture": "idea-1.png", "says": "Easier to follow, even with the phone lying on the table." },
    { "picture": "idea-2.png", "says": "Calmer, with more room between people." }
  ]
}
```

- Pictures are found from the file's own folder, and today's measurements beside its picture.
- **`lines`**, five at most, show what lines up. Each stands on two or more measured edges in one place, `left` and `right` or `top` and `bottom`; one that doesn't is refused. Never change a measurement to get a line drawn.
- **`boxes`** show where each idea changes something: round measured things, or the gap between two edges. Box one or two places for an idea, not every one.
- With no ideas, `boxes` and `ideas` are `[]`.
