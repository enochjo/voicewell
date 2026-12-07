# 153. Stage 2 waits in RunPod's own queue, and the GPU's self-delete is its time limit

**Changed by:** ADR 155, which names one Card, `CARD`, in place of `CARDS`: one request, and no cancelling of the others.

**Status:** Today's approach, open to change by a new ADR (ADR 103).

**Replaces:** the Bench's $2/hour Price limit, its memory check and its cheapest-Card walk for Hearings remaking (spec #433, #531). Live sessions keep the Card picker and their own Price limit (ADR 130).

Stage 2 runs from a job file, `src/voicewell/bench/stage2_remake_hearings/job.py`, read like an `sbatch` script's header (spec #582, #584; decided on the map #570 in #571, #573 and #580). Its four settings sit on top and nowhere else:

- `NAME`, the GPU's name on RunPod.
- `TIME`, 1 hour: the GPU deletes itself this long after it boots, finished or not. RunPod has no run-time limit of its own, so the GPU's existing self-delete (ADR 144) is the `--time`. It needs neither the Mac nor any server awake.
- `CARDS`, the RTX A5000 then the RTX A4500, like a partition list. Named Cards fix both the price and the memory, so the price cap and the memory check went.
- `WAIT`, 12 hours: how long RunPod keeps the request in its own line when no named Card is free (30 days at most). RunPod checks for a free Card about every 5 minutes, with the Mac off, and rents at once when one is free.

Stage 2's `run.py` builds RunPod's create-a-GPU request from them; where that code sits is set by the Bench's layout (ADR 154). The request is built by the same RunPod adapter code sessions use, plus RunPod's `queue.expiresAt`. `scripts/bench remake-hearings` prints it, secrets hidden, and returns as soon as RunPod accepts it. If RunPod refuses outright, it stops with RunPod's reason and keeps nothing.

One request is queued per Card, in order; one RunPod rents at once ends the list. The first step of the GPU's hearing work cancels this job's requests still waiting, with the GPU's own key, so normally only one GPU runs (#585). Accepted worst case (#573): a second Card frees up in the minutes before that cancel runs and starts a second GPU, which its own 1-hour timer caps.

## Considered options

- **dstack.** Rejected (#571): it has the most SLURM-like file, but its queue waits only while its server runs, and deleting the GPU is done by that server, so a sleeping Mac leaves the GPU billing. A hosted server or an always-on machine costs extra.
- **SkyPilot.** Rejected (#571): the same, its queue and its GPU delete need its server awake.
- **Keep "no Card free, try again later".** Rejected: the owner retried by hand, and both Cards were out of stock the day the queue was confirmed (#580).

## Consequences

- A request that waits starts a GPU hours later, with the Mac off; hearing back is RunPod's job, not the Bench's.
- A Card's price is no longer checked: it is whatever RunPod charges for the Cards the job file names.
