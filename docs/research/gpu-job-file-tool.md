# A SLURM-like job file and a queue for the Bench's GPU step on RunPod

**Conclusion: keep our own code, and add RunPod's own queue to it. No ready-made tool gives what stage 2 needs without something else staying switched on. RunPod's create-a-GPU call (the one the Card picker already makes) takes a `queue` field: when the Card has none free, RunPod itself holds the place in line and starts the GPU when one frees up, up to a deadline we set (at most 30 days), with the Mac off. Our GPU already deletes itself after its hour (the `--time` of a SLURM job), enforced on the GPU, with the Mac off. What is missing is only the file: a short, readable header for stage 2 (time limit, Cards in order, price cap, how long to wait in line) that the Mac reads before renting. dstack and SkyPilot both have such a file and both queue, but their queue is their own server retrying, so the Mac (or a server we pay for and look after) must stay up for the whole wait; they add a large dependency for about 70 lines of ours, and the Card picker stays anyway because live sessions share it.**

Research done on 2026-12-06 for ticket #571 (map #570) from RunPod's REST v2 reference (docs.runpod.io), read-only RunPod account reads, dstack's and SkyPilot's docs and source on GitHub (read at their default branches on 2026-12-06), and the repo's own code. Nothing was created on RunPod and nothing paid was called. Anything a source does not say directly is marked **[inferred]**.

A few words used below:

- **Job file**: one readable file that says what a run needs, like a SLURM batch script's `#SBATCH` lines.
- **Queue**: waiting in line for a Card until one is free, as `sbatch` waits in a partition's queue.
- **Holding the place**: what keeps the job waiting. In SLURM it is the cluster's scheduler; the question here is whether it is RunPod, a tool's server, or the Mac.

## 1. The answer, side by side

| | RunPod's queue + our code | dstack | SkyPilot |
|---|---|---|---|
| Hard time limit in the file, enforced with the Mac off | Yes, our own: the GPU's timer deletes it (`on_a_rented_gpu_at_boot.sh`) [§4] | `max_duration: 1h`; kills the job on the GPU, but deleting the GPU is the server's job [§2] | `autostop: {idle_minutes: 60, down: true, wait_for: none}`, run on the GPU itself [§3] |
| Several Cards, in order, and a price cap | One Card per queued request; our picker gives the order and the $2 cap [§4] | `gpu: [A5000, A4500]` and `max_price: 2` [§2] | `accelerators: ['A5000:1', 'A4500:1']` (in order) and `max_hourly_cost: 2.0` [§3] |
| Waiting in line, and for how long | RunPod holds the place, up to `expiresAt` (≤ 30 days) [§4] | `retry: {on_events: [no-capacity], duration: 12h}`, retried by the dstack server [§2] | Managed job retries until `wait_for_scheduling_timeout`, by the API server or a jobs controller VM [§3] |
| Does the wait need the Mac awake? | **No** | Yes, unless the server runs elsewhere (dstack Sky, or our own always-on machine) | Yes, unless a remote API server or a jobs controller VM (~$0.25/hour) holds it |
| Secrets and start-up command | `env` and `entrypoint`/`cmd`, as today | `env`, secrets, `commands` | `envs`, `secrets`, `run` |
| Log afterwards | Our `gpu.log` on the Home shelf, as today | `dstack logs`, from the server | `sky jobs logs` / `sky logs`, from the controller/cluster |
| Tool's own cost | None found in the docs | Free to self-host; Sky's fee for bring-your-own RunPod not found | Free; the controller VM ~$0.25/hour while running |
| Our code it replaces | — | ~70 lines (the timer and the renting call); not the Card picker | Same |
| Use and upkeep (GitHub, 2026-12-06) | RunPod's own API, already used | MPL-2.0, ~2.3k stars, ~80 contributors, release 0.22.10 on 2026-12-03 | Apache-2.0, ~10.9k stars, ~300 contributors, v0.15.0rc1 on 2026-12-01 |

## 2. dstack

- **The file.** A task is a `.dstack.yml` with `commands`, `env`, `resources`, `max_duration`, `max_price`, `retry`, `priority` [d1]. dstack's own SLURM migration guide maps `#SBATCH --time=2:00:00` to `max_duration: 2h` ("both enforce walltime") and `--partition` to fleets [d2, "Configuration comparison"]. This is the closest match to what the owner knows.
- **Cards and price.** `resources.gpu.name` is a list of GPU names; `max_price` is "the maximum instance price per hour, in dollars" [d1].
- **Time limit.** `max_duration`: "After it elapses, the run is automatically stopped" [d1]. The timer runs in dstack's runner on the GPU: `context.WithTimeout(..., MaxDuration)` and the job ends with "Max duration exceeded" [d3, executor.go]. Deleting the RunPod GPU, though, is `terminate_instance` → `terminate_pod`, called by the server [d4]. **[inferred]** With the server asleep, the job stops on time but the GPU keeps billing until the server wakes, the risk our own timer was built to remove (ADR 144).
- **Queue.** dstack's guide: queueing is "Set `on_events` to `[no-capacity]` under `retry`"; usage quotas, backfill and preemption are "Not supported" [d2, "Queueing and scheduling"]. `retry.duration` is "the maximum period of retrying the run, e.g., `4h` or `1d`" [d1]. Its RunPod backend creates a pod for one GPU type in one data center and does not use RunPod's `queue` field [d4, `run_job`]. **[inferred]** So the waiting is the dstack server retrying, and stops while the server is off.
- **Where the server runs.** "can run on your laptop or any environment with access to the cloud"; state in SQLite under `~/.dstack/server` by default [d5]. dstack Sky hosts the server and "provisions and manages compute in your own GPU cloud accounts using your credentials" [d6]. Sky's price for that was not found.
- **RunPod backend.** Secure Cloud by default; container-based [d7].

## 3. SkyPilot

- **The file.** A task YAML with `resources`, `envs`, `secrets`, `setup`, `run` [s1].
- **Cards and price.** `accelerators: ['L4:1', 'H100:1']` "try the accelerators in the specified order"; a set `{...}` tries the cheapest first [s1, `resources.accelerators`]. `max_hourly_cost`: "only instances with an hourly price at or below this limit will be considered" [s1].
- **Time limit.** `autostop` with `wait_for: none` "autostop right after `idle_minutes` — useful for … enforcing a hard time limit"; with `down: true` it deletes rather than stops [s2]. "The autostop/autodown logic is executed by the remote cluster. Your local machine does *not* need to stay up" [s2]. SkyPilot copies `~/.runpod/config.toml` onto the GPU [s3, `get_credential_file_mounts`], so the GPU can delete itself, much as ours does. RunPod in SkyPilot can't *stop* (only delete), and can't mount buckets [s3, `_CLOUD_UNSUPPORTED_FEATURES`].
- **Queue.** A managed job (`sky jobs launch`) "that cannot get resources keeps trying indefinitely"; `job.wait_for_scheduling_timeout: 2h` gives up after that [s4]. The retrying is done by the API server, or, with a local API server, by "a dedicated jobs controller -- a small on-demand CPU VM or Kubernetes pod", ~$0.25/hour running [s4]. **[inferred]** Either way, something other than RunPod must stay up for the wait; with a laptop API server that is a VM on another cloud, since the controller needs a cloud SkyPilot can stop. Whether RunPod can host the controller was not confirmed.

## 4. RunPod's own queue, and our code

- **The queue.** `POST /v2/pods` (the call `src/voicewell/renting/runpod/adapter.py` already makes) takes `queue`: "Queue the pod for deploy-when-available instead of failing when the requested GPU has no capacity. The create call still tries to deploy first; only a capacity failure queues the request." It answers `202` with a queued pod instead of today's `400 … no longer any instances available` [r1].
- **Who holds the place.** "A queued pod is placed by a scheduler that retries about every five minutes … until `expiresAt`" [r1]. That is RunPod, so the Mac can be off. `queue.expiresAt` "Defaults to, and is capped at, 30 days"; `allowedHours` limits which hours it may start; `notifyEmail` emails when it starts, fails or expires [r1].
- **Its states.** `QUEUED`, `DEPLOYED` (with the GPU's `podId`), `FAILED` (with a reason such as `INSUFFICIENT_BALANCE`, `SPENDING_LIMIT`), `EXPIRED`, `CANCELLED`; cancel with `DELETE /v2/queued-pods/{id}` [r1, r2].
- **Limits.** Secure Cloud GPU pods only (what we rent). One GPU type per request: the call "does not fall back to a different GPU" [r1]. "A plan without deploy-when-available is refused with `403`, and one whose queue is full with `409`" [r1]. The account's queued-pod list answers (empty) [read-only `list-queued-pods`, 2026-12-06]; whether its plan accepts a queued create was not tested, as that would rent.
- **Price while waiting.** No price for a queued pod is given; it has no cost field [r1, r2]. The GPU bills from when it starts, as now.
- **Time limit stays ours.** The queue has no run-time limit, only the waiting deadline [r1]. Our boot script starts a detached timer that deletes the GPU after `VOICEWELL_DELETE_AFTER_SECONDS`, before anything else can fail, and deletes on any ending [`src/voicewell/bench/on_a_rented_gpu_at_boot.sh`, ADR 144]. It counts from boot, so a GPU that waited in line still gets its full hour **[inferred]**.
- **Several Cards.** One queued request per Card, A5000 then A4500, each under the price cap. **[inferred]** When one starts, the others must be cancelled; the first GPU can do that at boot with its own key, as it already reaches its own delete, or the Mac can on its next look.
- **What would change in our code [inferred].** In `remaking.py`, `Remaking._rented` stops with "Try again later" when no Card is free; it would instead queue on the Cards in order and report "waiting in line until …". In the adapter, `_rent` gains the `queue` field and reads a `202`. Sessions call `RunPod.rent`, not `rent_to_run`, so a queue only on the Bench's path leaves live sessions untouched, as the map requires. The job file itself is a few `key: value` lines (time, Cards, price, wait) read by the Mac in place of today's constants `PRICE_LIMIT` and `DELETES_ITSELF_AFTER`.

## 5. Why not the tools, in SLURM terms

On Perlmutter the scheduler is always on, so `sbatch` and walk away works. RunPod's queue is that always-on scheduler. dstack and SkyPilot bring their own scheduler, which then has to be kept on somewhere: the Mac (asleep half the time), a paid hosted server, or a VM. They are good when one job file must reach several clouds; Voicewell rents only on RunPod.

## Sources

- [r1] RunPod, Create a pod (REST v2): https://docs.runpod.io/api-reference-v2/pods/create-a-pod
- [r2] RunPod, Get a queued pod: https://docs.runpod.io/api-reference-v2/pods/get-a-queued-pod
- [d1] dstack, task reference: https://dstack.ai/docs/reference/dstack.yml/task/ and https://dstack.ai/docs/concepts/tasks/
- [d2] dstack, Migrating from Slurm: https://github.com/dstackai/dstack/blob/master/mkdocs/docs/guides/migration/slurm.md
- [d3] dstack runner: https://github.com/dstackai/dstack/blob/master/runner/internal/runner/executor/executor.go
- [d4] dstack RunPod backend: https://github.com/dstackai/dstack/blob/master/src/dstack/_internal/core/backends/runpod/compute.py
- [d5] dstack, Server deployment: https://dstack.ai/docs/guides/server-deployment/
- [d6] dstack Sky page source: https://github.com/dstackai/dstack/blob/master/website/src/pages/Sky/SkyPage.tsx
- [d7] dstack, Backends: https://dstack.ai/docs/concepts/backends/
- [s1] SkyPilot YAML spec: https://github.com/skypilot-org/skypilot/blob/master/docs/source/reference/yaml-spec.rst
- [s2] SkyPilot, Autostop and Autodown: https://github.com/skypilot-org/skypilot/blob/master/docs/source/reference/auto-stop.rst
- [s3] SkyPilot RunPod cloud: https://github.com/skypilot-org/skypilot/blob/master/sky/clouds/runpod.py
- [s4] SkyPilot, Managed jobs: https://github.com/skypilot-org/skypilot/blob/master/docs/source/examples/managed-jobs.rst
- Repo health: `gh api repos/dstackai/dstack` and `repos/skypilot-org/skypilot`, 2026-12-06.
