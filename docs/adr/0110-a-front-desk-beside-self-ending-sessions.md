# 110. A Front desk beside self-ending sessions

The Front desk runs on one Fly.io machine with a SQLite database on its own disk, copied to the Home shelf; a hosted database wasn't needed for one machine. Each session ends itself on its GPU, because RunPod deletes a GPU whose program exits, while RunPod's timer only stops one and leaves a disk that still bills. Phones talk to the GPU directly, so open sessions carry on through a Front desk outage.
