# 189. The Phone page has one design language

The Phone page follows one written look, in `DESIGN_STANDARDS.md` and `phone_page/page/src/tokens.css`, built on the idea that the captions are the product. It follows Apple's own apps laid out as a group chat, on iPhone and Android alike; without a written look, each change invented its own and the owner, who isn't a designer, corrected screens one by one.

The owner chose today's look on 22 December 2026 by trying designs on their phone; the last, on the branch `worktree-prototype-session-redesign` in `phone_page/prototype/session-redesign.html`, shows every place, and is to be rewritten, not copied. What would surprise a reader:

- **Everything but the conversation fits the screen,** at the default text size on both phones tested, as the owner finds a scrolling box ugly. A row opens in place, and no other row shrinks its words.
- **Voices' circles stand on the right,** Bubbles on their left, so the Menu's tab lies in the margin beside the circles and covers no words. The tab is pulled or tapped, and only a session has it.
- **What Voicewell says is a Bubble, not a card or a place of its own:** the invitation, a problem, and the end with the Receipt. A problem stays the last Bubble, new words arriving above it, until it is put right, so it can't scroll away unread. An invitation kept in the feed was once taken out (#1110) for pushing captions down; this one is short and scrolls away.
- **The page is white with grey Bubbles, and blue for what can be tapped.** The owner turned down the beige before it, a cool grey and a dark page.
