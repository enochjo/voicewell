# 35. A GPU installs its software and downloads its models as it starts, on RunPod's own template

**Status:** Today's approach, open to change by a new ADR (ADR 61).

Every GPU the app rents, for a session or for the Bench, starts from one of RunPod's own PyTorch templates, installs the app's software on top, and downloads the GPU listener's models from their publishers at pinned versions. The app's code still comes from the Front desk (ADR 28). There is no image of the app's own. Nothing is built for a GPU on GitHub, and a merge reaches the next session at once. A download that fails is tried once more. If it fails again, the start fails and shows the Host's Phone its Startup step and log, and the GPU is ended.

The Python and the machine-learning library are the ones ADR 62 pins, on a GPU, the Front desk and the owner's Mac alike. A GPU starts from RunPod's template `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404`, whose Python 3.12 and PyTorch 2.8.0 for CUDA 12.8 match the lock file exactly. A GPU gets the library from that template: a start installs the exact versions the lock file pins for the GPU's libraries, with PyTorch's CUDA build named explicitly (the lock file also holds a CPU-only build, for the Full checks on GitHub), into the template's own Python, which keeps the template's PyTorch and the CUDA libraries it brings because they already match, so a start downloads only the app's other libraries and the models. On the walking skeleton's run on a real GPU, that install took 4 s and replaced none of them; installing every library from the lock file into a fresh environment instead took 44 s, nearly all of it downloading PyTorch and its CUDA libraries again (docs/research/gpu-start-times.md). There is one way: a start never looks at what the template carries and chooses between two. Should the template's library ever stop matching the pin, the same install replaces it, and its Startup step shows what that costs. The pin moves only with a newer RunPod template (ADR 62), and the Bench's Recorded hearings are remade then to see whether hearing changed. The CUDA build is the oldest that runs RunPod's Blackwell Cards, the cheapest. A newer build rules out every machine whose driver is older, which narrows the Card picker for nothing the listener uses.

We chose this because a ready-made image of our own made the workflow heavier and starts slower. It needed a build on GitHub, a deploy that waited for it, and a size check. The timed Startup steps show that starts from it took about twice as long as installing at start, because RunPod's template is already on its machines, while our image had to be downloaded onto each one (docs/research/gpu-start-times.md). A newer library was installed over the template before, adding about 3 GB to every start for a version the listener was not shown to need. The owner accepted an older library and a re-check on the Bench as the price of not downloading one.

## Considered options

- **A ready-made image holding the software and the models, without the app's code.** Built, measured and removed. Starts from it took about twice as long, and it added a build, a gate on every deploy and a size limit to keep watching.
- **Every library installed from the lock file into a fresh environment at every start, the template's PyTorch unused.** Measured and rejected. It took 44 s against 4 s, downloading again the same PyTorch the template already holds.
- **A newer machine-learning library installed over the template's.** Rejected. It means a second copy of the library, downloaded on every start. RunPod's templates trail the library's releases by a few months, which the owner accepted.
- **A thin image of our own built on RunPod's template**, keeping the benefit of a template already on RunPod's machines while starting from the same bits every time. Measured and rejected. RunPod's machines reuse the template only for RunPod's exact image, so an image built on it downloaded the whole template, which is bigger than our old image, and started slower than the old image did (docs/research/gpu-start-times.md).
- **The Mac, or the Front desk, on a newer Python than a GPU.** Replaced by ADR 62. Code the programs share would have to work on two versions, and a difference would show on one side only.
- **Running the checks inside RunPod's template.** Rejected for now. The checks run none of the models, and every program is already on the one pinned Python (ADR 62). Reconsidered the first time a GPU fails on something the checks missed.
- **Working on the Mac inside the GPU's container.** Rejected. The container is built for another kind of processor.
- **A check that refuses a start if the app's software replaces the template's library.** Rejected by the owner. The library has never changed unnoticed, so the rule is written down instead of enforced.
- **A newer CUDA build than the oldest that runs every Card the app uses.** Rejected unless it rules out no Card. It narrows the Card picker and gives the listener nothing.
- **The models downloaded from a copy on Tigris.** Rejected for now. Every model change would need a copy put there by hand, a packaging step of its own. Reconsidered if the publishers' downloads prove unreliable.
- **The models on a RunPod storage volume.** Rejected. A volume lives in one data center and would tie every session to it again (ADR 26).
- **A GPU kept warm between meetings.** Rejected, as in ADR 26. It bills a GPU while nobody meets.

## Consequences

- Every start depends on RunPod's template, the package index and the models' publishers being reachable while someone waits.
- A GPU downloads from Hugging Face with the owner's read-only key, because anonymous downloads get Hugging Face's lowest rate limits and a refused download fails the start. A session's GPU gets the key through its Boot token, like its other secrets, and the Bench's GPU gets it over its remote login. Only those downloads are given the key.
- A GPU downloads only the files the GPU listener loads from each model, before the speech model's toolkit is installed, and the Session app then loads them without reaching the publishers, so the start's download is the only one.
- There is no target for how long a start takes. Every start reports its timed Startup steps to the Front desk, which shows the Host's Phone every step still under way and a wait estimated from how long recent whole starts took.
- GitHub only deploys the Front desk (ADR 28); it builds nothing for a GPU.
- Moving to a newer template and moving the pin are one change, made for every program together (ADR 62).
- The template's library is built for NVIDIA's Cards from Turing on, so the Card picker leaves out AMD's Cards and NVIDIA's Volta, whatever their memory.
- The Bench runs its commands on its GPU through RunPod's own way of running a command in a GPU, with no remote login to set up. Only a RunPod key with All access may use it: a restricted key with Pods read and write was refused.
- Both reach their GPU through one startup, which differs only in where the code and secrets come from.
- A Bench GPU takes its code from the Mac that rents it, never from the Front desk: the code being played, main's or a branch's, sent with the command that runs it, so a branch's Recorded hearings are heard by the branch's own code (spec #58). It is given nothing else but access to the Bench's folder on the Home shelf and the models' download key.
- A package that behaves differently in a GPU's software than on the Mac shows only on a GPU, at a start or on the Bench.
