# 200. The page fills the screen, and tests prove it

On a screen whose content is taller than the phone, what scrolls passes under the clock and under Safari's controls, nothing covers it there, and at its end the newest words rest just above the controls. Agents kept breaking this, as an ordinary browser window has neither a clock nor floating controls.

So the Tests open every Moment and play whole sessions in Android's browser engine and in Safari's, both on Linux, with room taken for the clock and the controls. Whenever a Screen is pictured and scrolls, what is drawn in those two places must move exactly as the rest does. A new Moment is held to this without anyone adding it. A change that fails can't be merged.

Safari's engine on Linux isn't Safari: it draws no controls and has its own fonts. Nothing here imitates how the real Safari's toolbars come and go, how a scroll runs on after the finger lifts, or how the keyboard takes room. What depends on those is tried on a real iPhone.

We rejected a simulated iPhone on GitHub's Macs. As the only screen it held up each change until a Mac was free. Kept for when the owner asked for it, it was still slow, and its code had to be kept working. We also rejected lint alone: it refuses what is known to break this, but can't see the page.
