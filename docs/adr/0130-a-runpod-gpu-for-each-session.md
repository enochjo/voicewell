# 130. A RunPod GPU for each session

Each session rents its own RunPod GPU, started from RunPod's PyTorch template with our pinned libraries and models, so a GPU costs money only while a session uses it. It is the cheapest suitable card in RunPod's live catalog, rented with RunPod's scheduled stop set, so it stops on time even if our own code hangs.
