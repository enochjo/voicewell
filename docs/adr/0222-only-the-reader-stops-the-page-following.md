# 222. Only the reader stops the page following

The page follows the newest words. It once guessed from each scroll whether the reader had left, and chased the end frame by frame. Browsers also scroll by themselves, so it stopped when nobody had touched it, and jumped.

So following is kept as a fact of its own. It ends only when the reader scrolls up by more than a finger's jitter, and begins again when they scroll back to the end, or when a conversation is first drawn.

A finger, wheel or key is the reader's. A scroll without one is the browser's if anything changed size within the last two frames, the visible height included, and is undone. Any other is the reader's too, as from a tap on the iPhone's clock or VoiceOver. We accept that such a scroll is lost if it begins just as a message comes.

When anything changes size, the page is scrolled once, before that frame is drawn. While following, the end stays put. While rereading, the first words in view do. Then each Bubble is drawn where it stood and glides to its new place, in one motion.

While the reader is scrolling, a needed scroll is drawn instead, and made once the page rests, as Safari may stop a scroll under way when a page scrolls itself.

We rejected the browser's scroll anchoring, as the browsers differ in it, and a per-frame scroll, which falls behind when people talk fast.
