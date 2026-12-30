# 222. Only the reader's hand stops the page following

The page follows the newest words. It once guessed from each scroll whether the reader had left, and chased the end frame by frame. Browsers also scroll by themselves, so it stopped when nobody had touched it, and jumped.

So following is kept as a fact of its own. It ends only when a finger, wheel or key scrolls up by more than a finger's jitter, and begins again when the reader scrolls back to the end, or when a conversation is first drawn.

When anything on the page changes size, the page is scrolled once, before that frame is drawn. While following, the end stays put. While rereading, the first words in view do. Then each Bubble is drawn where it stood and glides to its new place, without another layout. All share one motion, so what grows and what makes room keep step.

While the reader's hand is scrolling, a needed scroll is drawn instead, and made once the page rests, as Safari may stop a flick when a page scrolls itself.

A scroll that no hand made is undone while following. We accept that a tap on the iPhone's clock, or a screen reader that scrolls without touch, can't leave the newest words. The page can't tell them from the browser's own scrolls.

We rejected the browser's scroll anchoring, as the browsers differ in it, and a per-frame scroll, which falls behind when people talk fast.
