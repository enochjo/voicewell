# 110. Self-running Groups, and a Front desk beside the session

People sign in with Google. A Group belongs equally to every Account invited to it: any of them may host, invite, remove voices or delete the Group. A Group keeps only its Enrolled voices (a name and a sound), matched within that Group. Joining a session is agreeing to have one's voice enrolled. Every Phone records its audio.

The Front desk runs continuously on Fly.io. It serves the Phone page and starts each session's GPU. A session ends itself: when the Host ends it, or when it reaches its longest run, the Session app on the GPU tells every Phone, waits for its last save and exits, and RunPod deletes the GPU. The Front desk only clears away a GPU left behind, at the next start. Audio and lines go straight between Phones and the GPU, so open sessions carry on through a Front desk outage.

We chose this so groups run themselves and the app keeps as little as possible. A session ends on its GPU because RunPod deletes a GPU whose program exits, while its own timer only stops one, leaving a disk that still bills.

## Amendment: becoming a Member from inside a session

A Guest becomes a Member of a Group only from inside a live session of it: their Phone, signed in, sends the Front desk the Session address and the invite that let it in, and the Front desk makes their Account a Member if a session of that Group is live there with that invite. No one approves it, because being in the session means the Host invited them. Being recognised by voice never needs an Account. We considered a separate invitation to the Group itself, and rejected it: it would add a second invite to share and keep, where the session's own invite already shows who the Host let in.

## Amendment: the Front desk keeps a database

The Front desk now keeps Accounts, Groups, Members, every session's note and the money record in one SQLite database on a disk Fly attaches to its one machine, and copies it to the Home shelf after every purchase, refund and session end. A restart or deploy reloads every live session from it and catches up their charges, so a deploy no longer waits for sessions to end. We considered a hosted database, and rejected it: one machine needs none, and the copy on the Home shelf covers losing the disk.

## Amendment: one session per Group, several at once

Several Groups may hold sessions at once, each with its own GPU, Session address, Shared secret, voices and charges, but each Group only one: a Member who starts a Group's live session joins it as a Guest. No more than the Session cap, which the owner sets from the terminal (5 unless changed), run at once; a start past it is refused and charges nothing. The cap is there so a bug can't run up many GPUs on the owner's RunPod bill before anyone notices. The owner can also end any live session from the terminal; it ends as when its Host ends it, with a Receipt, and its GPU is ended outright only if the session doesn't answer.

## Amendment: voices through the Front desk

A session's GPU reaches its Group's Enrolled voices only through the Front desk, which knows the Group from the session's Shared secret, so the GPU holds no storage key (ADR 0187).
