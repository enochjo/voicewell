# 19. People are recognised only within the session's Group

**Status:** Fixed by the owner (ADR 61).

Every session is held for one Group, such as the English ministry (ADR 50), and a Temporary voice is matched only against that Group's Remembered voices. Fewer candidates means fewer voices mistaken for a similar one, and anyone who matches none stays an unnamed Temporary voice. Joining a session asks nothing, and is agreeing to be remembered (ADR 50). Removing a Remembered voice forgets it entirely, its sound included.

## Considered options

- **Matching against every Remembered voice, or the Group first and then everyone.** Rejected: a larger pool brings back the confusions the Group prevents, and a fallback is a second way to recognise someone.
- **A consent form on joining, or a tick box when a voice is named.** Rejected: one more step for every person, where the owner wants naming a voice to be one step (ADR 50).
