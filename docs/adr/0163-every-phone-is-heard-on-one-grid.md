# 163. Every Phone is heard on one fixed grid

Every Phone's audio is placed on the session's clock and heard on a fixed grid of overlapping windows, and the word scorer combines every Phone's words, so one Phone can fill in a word another misheard. Because the grid is fixed, the Benchmark can replay a session from Stored model outputs and hear it as the live app does.

A Recording has no gaps: when a phone stops the mic, as for a call or a lock, its Recording ends, and a tap begins another. Before, a session could fill a gap with silence, but the page counted only the sound it had, so words after a pause were placed too early. The cost is that a known person may show as a new Voice for a moment after.
