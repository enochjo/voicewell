# 158. The Bench gains Watching, showing the real Phone page

**Status:** Today's approach.

A score can't say whether the product is pleasant to read along with, so the Bench has Watching, `scripts/bench watch`: a page served on the Mac alone that shows, for a Test clip, a Phone's Recording beside that Phone's screen, rebuilt from the messages it received up to any moment. The screen is the real Phone page's session view, offered by the Phone page as a component, never a lookalike that would drift from the product. Watching lives in the Bench's `watching/` folder with a TypeScript page built by its own build, never with the Phone page's, so it never ships with the Front desk. What it shows is ADR 159's. We chose this so the owner can judge the feel behind a score without a real session in a room.
