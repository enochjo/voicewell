# 218. The page is never laid out shorter than what is on it

A phone's browser keeps the scroll within the page. If the page is laid out shorter for an instant, even only to measure it, the browser moves the reader up at once and never back. In a screen recording from an iPhone, it jumped by exactly the height of the newest Bubble's words. The page took that for the reader scrolling away, and stopped following.

Safari did this because each Bubble's row was a size container. Safari lays out a container before it styles what was just put in it, so for an instant the words weren't there. Chromium doesn't.

So nothing around the conversation is a size container, and a width that depends on the screen is worked out from the screen. Words that stay in a Bubble stay in the page, and only those that come or go are touched. A Bubble that changes height keeps its old room until its motion has begun, and that motion moves what is below it too.

We rejected making the scrolling code tell such a jump from a reader's scroll, as the reader has already been moved by then.

We accept that the page is laid out on each frame for the quarter of a second that a Bubble grows. When a Bubble above the newest one gains a line, the newest dips softly by up to a line before the page catches up.
