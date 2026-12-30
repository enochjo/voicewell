# 219. Words that stay don't fade or slide past each other

One corrected word can wrap a Bubble's lines anew. The words that differed used to fade into the new ones while the rest slid to their places, and any that changed lines faded in again. So one word blanked half a paragraph and drew the rest over each other. The owner saw that as flicker.

So words that differ are replaced at once and the new ones fade in. The rest are where they belong at once. Words are typed in order: a better word waits while one before it is still being typed, as it left a hole between them.

A Bubble that changes size moves as one. Its outline, its words and the Bubbles around it share one motion (ADR 222). Its lines slide together from the side their language starts on, so Arabic, which starts on the side that stays, doesn't move. Nothing shows outside the outline while it grows.

We rejected sliding each word on its own, as words then crossed each other and the edge of the Bubble.

We accept that a word may be cut by the Bubble's edge for a quarter of a second as it slides in.
