# 222. A RunPod GPU for each session

Each session rents a RunPod GPU of its own, started from RunPod's PyTorch template with our pinned libraries and models, so a GPU costs money only while a session uses it. It is rented on the cheapest Card in RunPod's live catalog with room for the session's Speech models (ADR 225), at $1 an hour at most, with RunPod's scheduled stop set, so it stops on time even if our own code hangs.

The Benchmark rents its GPUs the same way, one at a time, to make Rooms and play them. The GPU fetches its code and files from the Home shelf, and leaves the Rooms and its log there, by links that each open one file until the job must be over. So it holds no storage key, and its work isn't lost if the owner's computer sleeps. Working over SSH was tried by hand first: it needs a port open to the internet, a key for each rental, and a connection that lasts the whole job.

A Benchmark's GPU is deleted as soon as its files are back or anything goes wrong. It also stops by itself once done or out of time, in case the owner's computer can't delete it. Some of RunPod's machines have a CUDA that doesn't start, so each GPU tries that before anything else, and another Card is rented if it fails.
