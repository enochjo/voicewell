# 197. A session is written down before its GPU is rented, and it is rented once

The Front desk saves a session, with the name its GPU and its tunnel will have, before it asks RunPod for a GPU. If RunPod's answer is lost, or the Front desk restarts meanwhile, it never asks for another. It looks for a GPU of that name for 2 minutes, and carries on with the one it finds. If it finds none, the start fails and costs its Host nothing.

Asking again could rent a second GPU for one session, as RunPod can't tell a repeated ask from a new one. The session was saved only after renting before, so until then nothing said whose a GPU was, and other jobs had to wait while one was rented. Now any GPU or tunnel that no session has is found by its name and removed, within the hour. The cost is that a start may fail though a GPU was free, and that Start answers before it is known whether a GPU is free.
