# 194. A place scrolls as the whole page, and only the Menu, the naming card and "Latest" are pinned

Safari on iOS 26 shows what scrolls with the page under its controls, but cuts off anything pinned to the screen, its shadow too, in a hard line where they start. Apple says full support in portrait isn't possible for now ([WebKit bug 306465](https://bugs.webkit.org/show_bug.cgi?id=306465)). So each place scrolls as the whole page, never inside a box, and what is pinned ends, shadow and all, before that line.

A strip pinned at the bottom was tried and taken out, as it covered the Bubbles behind it.
