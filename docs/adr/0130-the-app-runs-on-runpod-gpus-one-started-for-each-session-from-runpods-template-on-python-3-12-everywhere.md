# 130. The app runs on RunPod GPUs, one started for each session from RunPod's template, on Python 3.12 everywhere

**Absorbs:** ADRs 24, 26, 35 and 62. Where they disagree, the later one is kept: ADR 62 replaced ADR 35's line that the pin moves only with the speech model's library. ADR 35 also said the Bench's GPU gets the Hugging Face key over its remote login, against its own line that the Bench needs no remote login; the code sends the key with the Bench's command, so that is what is written here.

**Status:** Fixed by the owner: the models run on a RunPod GPU (old 24); a RunPod GPU is started for each session (old 26); Python 3.12 everywhere with PyTorch 2.8.0, held by RunPod's template (old 62). The rest is today's approach, open to change by a new ADR (ADR 103).

## The app's home is a GPU on RunPod

The app is designed for, and tuned against, a GPU on RunPod running the GPU listener, whose speech model and Diarizer (the full-size NVIDIA Nemotron 3 Diarization) are chosen in ADR 121. A Listener is always a whole set of models that belong together, never mixed: one speech model and one Diarizer, with the voiceprint model that credits each turn. The speech model and the Diarizer run only on the GPU: a GPU listener that finds no working GPU refuses to start and says why, and never falls back to the CPU.

The Mac is a reduced development machine. It runs no live session and never listens. The Bench's Recorded hearings are made on a RunPod GPU and brought home, and all tuning happens on the Mac from them (ADR 140). Only the voiceprint model, the small model that tells voices apart, runs there. Tuning means changing the app's settings or logic after listening; retraining a model is never part of it.

We chose this because designing for the Mac was distorting the app. Only picked Phones were heard, because the Mac couldn't hear more, which kept sessions with several Phones from being replayed (ADR 120). The models were compressed copies chosen to fit the Mac rather than the ones the app should use. The owner tested the delay from Phones to a RunPod data center and it is not a concern.

## Each live session gets a GPU of its own

A live session runs on a RunPod GPU running the GPU listener, started for that session and always ended when the session ends. A session can't be started anywhere else, because the GPU listener is the only Listener. Booking a GPU ahead of time is not offered; a session is started when someone asks for it.

The Card comes from one list the owner approved, kept in one settings block in Renting, cheapest first. Each Card on it is one of RunPod's Secure Cards (ADR 132) that RunPod's template can run, with the memory the GPU listener's models need, enough for a Shared trip carrying the most Phone beats a trip may: at least 16 GB (ADR 121). The Card picker rents the first Card on the list that has one free, in any data center, in the list's order, comparing no prices. Sold-out Cards stay on the list, since stock comes back, and changing it is a reviewed change to the code. The Bench rents on its own one Card (ADR 155). If no Card on the list is free, the session is refused with a plain message; it never falls back to another machine or another pair of models. What a Group keeps lives on Tigris, off RunPod, so no session is tied to a data center (ADR 110).

We chose this because the GPU listener is what the app is tuned for, one Listener is one to tune, the Mac is for tuning from Recorded hearings, and a GPU billed only while a session runs costs a few cents an hour of meeting rather than about $200 a month.

## A GPU installs its software and downloads its models as it starts

Every GPU the app rents, for a session or for the Bench, starts from RunPod's template `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404`, installs the app's software on top, and downloads the GPU listener's models from their publishers at pinned versions. There is no image of the app's own, and nothing is built for a GPU on GitHub. A session's GPU takes the app's code from the Front desk (ADR 110), so a merge reaches the next session at once. A download that fails is tried once more. If it fails again, the start fails and shows the Host's Phone its Startup step and log, and the GPU is ended.

A start installs the exact versions the lock file pins for the GPU's libraries, with PyTorch's CUDA build named explicitly, into the template's own Python. It keeps the template's PyTorch and the CUDA libraries it brings, because they already match, so a start downloads only the app's other libraries and the models. On a real GPU that install took 4 s, against 44 s for a fresh environment (docs/research/gpu-start-times.md). There is one way: a start never looks at what the template carries and chooses between two. Should the template's library ever stop matching the pin, the same install replaces it, and its Startup step shows what that costs. The CUDA build is the oldest that runs RunPod's Blackwell Cards, the cheapest; a newer build rules out every machine whose driver is older, which narrows the Card picker for nothing the listener uses.

We chose this because a ready-made image of our own made the workflow heavier and starts slower. It needed a build on GitHub, a deploy that waited for it, and a size check, and its starts took about twice as long, because RunPod's template is already on its machines while our image had to be downloaded onto each one. A newer library installed over the template added about 3 GB to every start for a version the listener was not shown to need. The owner accepted an older library and a re-check on the Bench as the price of not downloading one.

## Python 3.12 and PyTorch 2.8.0 everywhere, held by RunPod's template

Every part of the app off the Phone runs on Python 3.12, the GPU, the Front desk and the owner's Mac alike, with PyTorch pinned to 2.8.0. One tool installs Python and every library, pinned exactly in one lock file. Each program installs only its own groups of libraries from that file: the Front desk installs no machine-learning library (ADR 131), and a GPU names PyTorch's CUDA build, where the Checks and Tests take its CPU-only build.

Python and PyTorch are held at the versions RunPod's template carries, and nothing else holds them there. Both of the GPU listener's models load through one library that accepts these versions. Everything moves to a newer Python or PyTorch together: the pin moves only with a newer RunPod template, in one change for every program, and the Bench's Recorded hearings are remade then to see whether hearing changed.

We chose one version for every program because the Session app and the Front desk share code, such as the Phone link's definitions, the Front desk asks and the clock. One version keeps one setup to learn and nothing that breaks on one side only. An earlier reason, that the speech model's library `omnilingual-asr` held Python and set the PyTorch pin, fell away when that library was dropped (it couldn't share a lock file with a `transformers` able to load the pinned models). The versions didn't change; only the reason did.

## Considered options

- **Keeping the Mac as the app's home.** Rejected: its limits decided which Phones were heard and which models were used, and every Bench run waited minutes for the models.
- **Falling back to the CPU when the GPU can't be used.** Rejected: a session would hear many times slower with nothing saying why. Failing at start names the fault, and tests use the models' fakes, so nothing needs a CPU path.
- **Listening for the Bench on the Mac.** Rejected: it costs minutes on every try for hearing that hasn't changed, and the Mac can't run the models the app uses.
- **Tuning on RunPod as well as listening there.** Rejected: every try of a setting would be billed, while trying settings after listening needs no GPU.
- **A second full-size listener beside the GPU listener, such as one with the 300M speech model.** Rejected by the owner, together with the comparison it was for. Recording with another build of the speech model returns to the Bench when a question needs it, and nothing is tuned against it (ADR 121).
- **A mixed Listener, such as the full-size speech model with a compressed Diarizer.** Rejected: scores must always describe one known pair of models.
- **A GPU that is always on, or kept warm between meetings.** Rejected: about $200 a month at the cheapest Card, almost all of it idle between meetings.
- **Falling back to a smaller pair of models when no Card is free.** Rejected: a different pair of models would be behind the app without anyone noticing.
- **Keeping sessions in one data center beside their storage.** Rejected: it narrowed the Cards to one data center's, and distance to the Phones turned out not to matter.
- **The cheapest free Card, by price alone.** Rejected: it never checked memory, so a session could land on a Card too small for the GPU listener, and when the cheap Cards sold out it could rent an unexpected expensive one. A fixed list settles both, at the cost of editing it when the models need more memory.
- **Owner-set minimums on GPU memory, CPU or system memory.** Rejected: GPU memory belongs to the models, and what limits how many Phones a GPU keeps up with is the GPU's own work, not the CPU around it (ADR 120), so a minimum on the machine would only rule out cheap Cards that do fine.
- **Keeping a compressed pair of models on the Mac for local sessions with a few Phones.** Removed once its speech model's built-in 10 s window blocked hearing each moment fewer times.
- **Choosing from a list of every Card at each start.** Rejected: the Card picker would choose the same way anyway, and a Card picked by hand often isn't there by the time it is rented, so the choice either fails in front of the Host or is overridden without the Host seeing.
- **Choosing RunPod's Secure or Community machines per session.** Replaced by Secure only (ADR 132).
- **Starting the GPU with a command run from the Mac.** Rejected: the Mac is for tuning, and sessions are started at the Front desk from any device (ADR 110).
- **A ready-made image holding the software and the models, without the app's code.** Built, measured and removed: starts took about twice as long, and it added a build, a gate on every deploy and a size limit to watch.
- **A thin image of our own built on RunPod's template.** Measured and rejected: RunPod's machines reuse the template only for RunPod's exact image, so ours downloaded the whole template and started slower than the old image did.
- **Every library installed from the lock file into a fresh environment at every start.** Measured and rejected: 44 s against 4 s, downloading again the PyTorch the template already holds.
- **A newer Python or PyTorch than the template carries.** Rejected: a GPU would download its own PyTorch and CUDA libraries on every start, about 40 s and 3 GB more, for nothing the listener is shown to need. RunPod's templates trail the library's releases by a few months, which the owner accepted.
- **A newer Python for the Front desk, or the Mac, than for a GPU.** Rejected: shared code would have to work on two versions, and a difference would surface on one side only.
- **A newer CUDA build than the oldest that runs every Card the app uses.** Rejected unless it rules out no Card.
- **A check that refuses a start if the app's software replaces the template's library.** Rejected by the owner: the library has never changed unnoticed, so the rule is written down instead of enforced.
- **Running the checks inside RunPod's template.** Rejected for now: the checks run none of the models, and every program is already on the one pinned Python. Reconsidered the first time a GPU fails on something the checks missed.
- **Working on the Mac inside the GPU's container.** Rejected: the container is built for another kind of processor.
- **The models downloaded from a copy on Tigris.** Rejected for now: every model change would need a copy put there by hand. Reconsidered if the publishers' downloads prove unreliable.
- **The models on a RunPod storage volume.** Rejected: a volume lives in one data center and would tie every session to it again.

## Consequences

- Every way the Bench starts a paid GPU quotes the price and an estimate and always ends the GPU, even on failure. When it starts without a yes is ADR 132's.
- Every Phone comes in through the Front desk (ADR 110).
- A session waits while its GPU installs its software and downloads its models, the speech model the largest of them (ADR 121). There is no target for how long a start takes: every start reports its timed Startup steps to the Front desk, which shows the Host's Phone every step still under way and a wait estimated from how long recent whole starts took.
- Every start depends on RunPod's template, the package index and the models' publishers being reachable while someone waits.
- A GPU downloads from Hugging Face with the owner's read-only key, because anonymous downloads get the lowest rate limits and a refused download fails the start. A session's GPU gets the key through its Boot token, like its other secrets, and the Bench's GPU gets it among the secrets sent with the command that runs on it. Only those downloads are given the key.
- A GPU downloads only the files the GPU listener loads from each model, before the speech model's toolkit is installed, and the Session app then loads them without reaching the publishers, so the start's download is the only one.
- GitHub only deploys the Front desk (ADR 110); it builds nothing for a GPU.
- The template's library is built for NVIDIA's Cards from Turing on, so the Card picker leaves out AMD's Cards and NVIDIA's Volta, whatever their memory.
- The Bench runs its commands on its GPU through RunPod's own way of running a command in a GPU, with no remote login to set up. Only a RunPod key with All access may use it: a restricted key with Pods read and write was refused.
- A session and the Bench reach their GPU through one startup, which differs only in where the code and secrets come from.
- A Bench GPU takes its code from the Mac that rents it, never from the Front desk: the code being played, main's or a branch's, sent with the command that runs it, so a branch's Recorded hearings are heard by the branch's own code (spec #58). It is given nothing else but access to the Bench's folder on the Home shelf and the models' download key.
- A package that behaves differently in a GPU's software than on the Mac shows only on a GPU, at a start or on the Bench.
