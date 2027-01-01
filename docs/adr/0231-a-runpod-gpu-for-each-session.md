# 231. A RunPod GPU for each session

RunPod deletes a GPU whose program exits, while its timer only stops one and leaves a disk that still bills. So each session ends itself, and the timer is there only in case our own code hangs.

Some of RunPod's machines have a CUDA that doesn't start, so each GPU tries that before anything else.

The Benchmark's GPU fetches and leaves its files by links that each open one file. We rejected working over SSH, which needs a port open to the internet, a key for each rental, and a connection that lasts the whole job.
