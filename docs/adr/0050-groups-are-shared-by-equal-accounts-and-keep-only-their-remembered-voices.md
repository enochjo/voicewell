# 50. Groups are shared by equal Accounts and keep only their Remembered voices

**Status:** Fixed by the owner (ADR 61).

A Group, such as the English ministry, belongs to every Account invited into it, and each has the same say: any of them may host its sessions, invite another Account, remove Remembered voices or delete the Group. So the Group's Remembered voices carry over whoever hosts this week. An Account joins only by an invite made for its own Google address, which the inviter passes on however they like; a forwarded invite lets no one else in. Every session is held for one Group, and a Group has at most one live session: a second member starting it is sent into the running one as a guest.

What a Group keeps between sessions is its Remembered voices, each a name and how it sounds, and nothing else: no words, Saved lines, photos or backups. A session's words stay on each Phone's screen until its page is closed and are never kept. Each Group's Remembered voices are kept apart from every other's, and a session's GPU fetches and puts back only its own Group's. Joining a session is agreeing to be remembered; nobody is asked. We chose this because the owner wants groups that run themselves, like a team in a video meeting app, with no owner role and no feature that one person has and others don't, and because keeping only voices removes the copies, backups and restore that the earlier build needed only to protect everything else.

## Considered options

- **Group admins beside ordinary members.** Rejected: two sets of rules, where the owner wants everyone equal.
- **A Group invite link anyone holding it can use, or joining a Group by signing in from inside its session.** Rejected: people must be invited, and a link can be passed to strangers.
- **Undoing a Group's past sessions from backups.** Rejected: with only voices kept there is little to undo, and nobody edits a past meeting.
- **Keeping deleted Groups for a while so they can be brought back.** Rejected: one more feature to build; deleting asks for the Group's name to be typed instead.
- **Sessions with no Group.** Rejected: an edge case not worth a second kind of session; a one-off meeting is a Group of its own.
- **One store of every Group's voices, as before.** Rejected: a GPU would fetch other Groups' people, and two Groups meeting at once would overwrite each other.

## Consequences

- Removing a Remembered voice forgets it entirely, its sound included.
