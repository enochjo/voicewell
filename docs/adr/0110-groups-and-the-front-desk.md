# 110. Self-running Groups, and a Front desk beside the session

People sign in with Google. A Group belongs equally to every Account invited to it: any member may host, invite, remove voices or delete the Group. A Group keeps only its Remembered voices (a name and a sound), matched within that Group. Joining a session is agreeing to be remembered. Every Phone records its audio.

The Front desk is a server on Fly.io that runs continuously. It serves the Phone page and starts each session's GPU. A session ends itself: when the Host ends it, or when it reaches its longest run, the Session app on the GPU tells every Phone, waits for its last save and exits, and RunPod deletes the GPU. The Front desk only clears away a GPU left behind, at the next start. Audio and lines go straight between Phones and the GPU, so open sessions carry on through a Front desk outage.

We chose this so groups run themselves and the app keeps as little as possible. A session ends on its GPU because RunPod deletes a GPU whose program exits, while its own timer only stops one, leaving a disk that still bills.
