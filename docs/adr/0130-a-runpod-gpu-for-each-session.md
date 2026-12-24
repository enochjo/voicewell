# 130. A RunPod GPU for each session

Each session rents a RunPod GPU of its own, started from RunPod's PyTorch template with our pinned libraries and models, so a GPU costs money only while a session uses it. It is rented on the cheapest suitable Card in RunPod's live catalog, with RunPod's scheduled stop set, so it stops on time even if our own code hangs. The Benchmark rents its GPUs the same way.
