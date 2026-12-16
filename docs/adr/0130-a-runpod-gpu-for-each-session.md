# 130. A RunPod GPU for each session, started from RunPod's template

The models run on a RunPod GPU, one rented for each live session and ended with it. The Mac tunes from Stored model outputs the Benchmark brings home. Each GPU starts from RunPod's PyTorch template, installs our pinned libraries into the template's Python and downloads the pinned models. Every program off the Phone runs Python 3.12 and PyTorch 2.8.0 from one lock file, and these move together with the template.

We chose this so the app is designed for the hardware it runs on, a GPU costs money only while a session uses it, and a GPU starts quickly.
