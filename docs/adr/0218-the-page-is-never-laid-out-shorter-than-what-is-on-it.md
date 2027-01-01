# 218. The page is never laid out shorter than what is on it

If the page is laid out shorter for an instant, even only to measure it, a phone's browser moves the reader up at once.

Safari did this because each Bubble's row was a size container. It lays out a container before it styles what was just put in it, so for an instant the words weren't there. Chromium doesn't. So nothing around the conversation is a size container.
