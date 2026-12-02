# How long a session's GPU takes to start

Measurements behind ADR 130, read from the Front desk's record of its recent starts on 2026-11-21, with one start's GPU log. Times are in seconds, rounded, as the Front desk timed each Startup step.

## Starts from our own ready-made image versus RunPod's template

| Startup step | Six starts from the ready-made image | One start from RunPod's template |
|---|---|---|
| Renting | 2–5 | 3 |
| Starting the machine | 169–210 | 3 |
| Fetching the code | 1–2 | 1 |
| Installing the software | — | 54 |
| Downloading the models | — | 24 |
| Fetching what sessions keep | — | 6 |
| Loading the models | 11–17 | 14 |
| **Total** | **about 190–235** | **about 104** |

Starting the machine took about three minutes from the ready-made image because the image had to be downloaded onto each machine; RunPod's template was already there ("Image is up to date" in the GPU's log). Conclusion: installing at start is about twice as fast, and RunPod's own part of a start is now about 7 seconds.

## Where the template start's time went

From the GPU's log of the start above (session 3c1c2f97):

- About 44 s installing one library, the speech model's toolkit, from a GitHub commit not yet in any release; 35 s of that was copying the project's whole history.
- About 20 s downloading the GPU listener's models by loading each fully, only for the Session app to load them again.
- About 12 s on the speech detection and Voice models, the tunnel program and what sessions keep, each waiting for the one before though none needs the installs.
- Up to 10 s more before the Front desk noticed the Session app answering, as it checks only every 10 s.

## A thin image of our own on top of RunPod's template

Tried on 2026-11-21 to see whether an image of ours could start as fast as RunPod's template if it was built on it. The trial image was RunPod's template at the exact version sessions use, pinned by its digest, plus one 198-byte layer; all 42 of the template's layers were unchanged. The template's layers are 9.7 GB compressed, more than our old ready-made image's 7.5 GB.

| GPU | Data center | Image | What the GPU's log showed |
|---|---|---|---|
| A40, secure | CA-MTL-1 | ours, on the template | downloaded and unpacked the template's layers; still unpacking after 2.5 minutes |
| RTX 4090, secure | US-NC-1 | ours, on the template | the same; still unpacking after 2 minutes |
| A40, secure | EU-SE-1 | RunPod's template alone | "Image is up to date"; container starting about 2 s after creation |
| A40, secure | EU-SE-1 | ours, on the template | downloaded the template's layers again |

Three community Cards (RTX 3090, RTX 4090, RTX A5000) had none free at the time, so community machines weren't tried. RunPod's own agent guide says its machines already hold the official base images, so only the layers added on top are downloaded; that is not what happened. Conclusion: a machine reuses RunPod's template only when a GPU starts RunPod's exact image, so an image of ours, even one built on the template, downloads the whole template first and starts slower than the old ready-made image.

## What RunPod offers

RunPod's cached models and FlashBoot are for Serverless endpoints only; nothing lets a Pod ask for a machine that already holds a model or an image. A global volume can be read from any data center, but would need the models copied to it by hand on every change, and the owner declined it.

## The start with the 3B at half precision

Read from one Bench start on 2026-11-21, on an RTX 5080 (community), timed from the GPU's "Getting ready" lines as they reached the Mac. A Bench start gets ready the same way as a session's (ADR 130), but sends the code over its remote login rather than fetching it from the Front desk, so the code step and what sessions keep are left out.

| Startup step | The 1B, one session's start above | The 3B at half precision, one Bench start |
|---|---|---|
| Renting | 3 | 16, after 15 Cards had none free |
| Starting the machine | 3 | 99 |
| Installing the software | 54 | 18 |
| Downloading the models | 24 | 24 |
| Loading the models | 14 | 10 |

The 3B's 12.3 GB file, about 8.4 GB more than the 1B's, downloaded inside the same 24 s, overlapping the install, so this machine pulled it at about 500 MB/s or more. Starting the machine took 99 s here, against 3 s on a machine that already held RunPod's template, so this community machine probably had to download the template first. Conclusion: on this one start the 3B added no time to downloading the models, and starting the machine, not the model, was the slow step; one machine's download speed is not a promise, so the Startup steps of the next sessions are the real measure.

## A whole Bench listening rental, 23 Nov

Read from the Bench's own output of one `--listen-on-runpod` run on 2026-11-23 at about 20:20. It made the 100 Recorded hearings of Test clip set `18e74d09` with the 3B at half precision, at the default window. Those 100 Test clips hold 1,736 Phone seconds, counting each Phone's audio.

- RunPod refused the 23 cheaper Cards in the quote, from $0.16/h up to $0.69/h, because none was free. The 24th, an RTX PRO 6000 Blackwell Server Edition MIG 1g.24gb, secure, at $0.69/h, started as pod `9nrfojqns04b1d`.
- Hearing all 100 Test clips took 136 s, about 0.08 s for each Phone second.
- The Pod ran 4.6 min in all, about $0.05. Renting, getting ready and bringing the Recorded hearings home took the other 140 s.

The quote had said about 41 min on every Card, so about $0.11 on the cheapest and $0.47 on the Card that started. The Bench's listening estimate now uses the 140 s and the 0.08 s per Phone second, which quote this rental at about 5 min.

**[inferred]** Hearing speed varies by Card. The A40 rental on 21 Nov in the note on windows and speech models took 9 to 12 minutes for each 100 Test clips, about five times slower. The estimate fits the Card that ran most recently, not every Card.

## The remake after hearings went stale by behaviour, 24 Nov

Read from the Bench's own output of one `--listen-on-runpod` run on 2026-11-24 at about 12:15, started with no one at the keyboard. It remade the same 100 Recorded hearings of set `18e74d09` with the 3B at half precision, because the saved hearings' form had changed. The quote fit the Rental limit and the Day limit, so it started without asking.

- RunPod refused the 5 cheapest Cards in the quote because none was free. The 6th, an RTX 2000 Ada Generation, secure, at $0.24/h, started as pod `pdve8rvwwdrsdr`.
- Hearing all 100 Test clips took 235 s, about 0.14 s for each Phone second.
- The Pod ran 7.3 min in all, about $0.03 at its hourly price. Renting, getting ready and bringing the Recorded hearings home took the other 203 s or so.
- RunPod's billing hadn't posted the charge when this was written.

The quote said about 5 min, so the run took about half again as long. The RTX 2000 Ada heard at about half the speed of the 23 Nov Card. A second `--listen-on-runpod` replayed every hearing on the Mac and rented nothing.

## Where a GPU gets PyTorch, 28 Nov

Read from the output of one run of `scripts/try-gpu-install` on 2026-11-28, the walking skeleton's install trial (issue #23). It rented one GPU, installed the GPU's group of libraries from the lock file two ways, timed each, loaded both of the GPU listener's models with each, and ended the GPU.

- RunPod started an RTX 2000 Ada Generation, secure, at $0.24/h, as pod `px46zqe58ukslo`. It ran 2.2 min in all, about $0.01 at its price; the work on the GPU took 107 s.
- RunPod's template `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404` carries Python 3.12.3 and PyTorch 2.8.0 and torchaudio 2.8.0 built for CUDA 12.8, exactly the versions the lock file pins.

| Step | Into the template's own Python | Into a fresh environment |
|---|---|---|
| Installing the libraries | 4 s | 44 s |
| PyTorch and CUDA libraries downloaded | none; every one already matched | torch, torchaudio and 14 `nvidia-*-cu12` packages |
| Downloading and loading both models | 38 s, models loaded in 30 s | — |
| Loading both models, already downloaded | — | 18 s, models loaded in 8 s |

Installing uv took 1 s. Both models, the 3B at half precision and the Diarizer at full precision, heard 2 s of silence in both environments; GPU memory peaked at 6.2 GiB of the Card's 16 GiB. Conclusion: the template carries the pin, and keeping its PyTorch saves about 40 s of downloading on every start, so a GPU gets PyTorch from the template (ADR 130). One machine's download speed is not a promise.
