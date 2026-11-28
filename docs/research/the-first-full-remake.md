# The first full remake

Measurements from the start of issue #81, 28 November 2026: remaking the Test clip set at its full starting size, and the first attempts to hear it on rented GPUs. The owner stopped the remake partway, to speed the models up first, so the Card noise, a whole Bench run's time and a whole remake's cost are not measured yet.

## The Test clip set

`scripts/remake-test-clip-set` composed 30 clips of 2 minutes for each of the six Scenarios, 180 in all, from 131 people (57 women), on the owner's Mac.

- It took 40 minutes, wall time, uploading to the Home shelf included.
- The set is 5.1 GB: 1,224 simulated Phones, 140,265 Phone seconds (22,793–24,037 per Scenario).
- Clips 1 to 4 of each Scenario came out the same as in the earlier 4-clip set, so their Recorded hearings carried over.

## Fetching clips on a GPU

#78 saw a rented GPU fetch the whole set before hearing anything. On the first A5000 below, with the whole set as its share, the GPU listener's models were loaded and the GPU idle while the files came in one at a time at about 4–5 MB/s. The first hearing was kept 26 minutes after the GPU started.

Each GPU now fetches only its own clips. Fetching 16 files at once, 6 clips (about 180 MB) came to the Mac at 17.7 MB/s, against 5.8 MB/s one at a time.

## Hearing speed

The GPU listener heard whole tables, 6–8 Phones each, at very different speeds on two hosts. In both cases the speed was set by the host's CPU, not the Card: the GPU read 0% busy whenever it was sampled.

| Card, secure | Host | GPU seconds per Phone second | About a clip |
|---|---|---|---|
| RTX A5000, $0.27/h | container capped at 7.65 of 96 CPUs; the hearing used about 3.4 | 0.33–0.34 (3 clips) | 4 min |
| RTX 4000 Ada Generation, $0.28/h | AMD EPYC 7352, 48 CPUs, no cap; the hearing used about 5.4 | 0.079–0.083 (25 clips) | 1 min |

Earlier measurements of 0.08–0.14 (docs/research/gpu-start-times.md) were made before the GPU listener heard whole tables. The quote now uses 0.34, the slower one measured, so a remake on a slow host isn't stopped at its quote. On a fast host the remake costs about a quarter of its quote.

At these speeds a whole remake of the set is about 3.2 GPU hours on a fast host (about $0.90 at $0.28/h) and 13 GPU hours on a slow one (about $3.60). Its cautious quote is about $3.65 on RTX 4000 Ada Cards.

## Renting

Secure stock was low all afternoon. RunPod offered no RTX 4000 Ada at first, then one at a time. Each of the two remakes started got 1 GPU, not 4, so a whole remake would have taken 3–13 hours rather than 1–1½.

## Spend

| Run | Time on the GPU | At its price |
|---|---|---|
| RTX A5000, stopped to correct the quote | about 41 min | about $0.19 |
| RTX 4000 Ada, stopped by the owner | about 33 min | about $0.16 |

These are price × time. RunPod's billing lagged behind and hadn't posted either rental when they ended.

## Scoring real hearings

Replaying and scoring #78's three Typical table hearings on the Mac took 38.5 s in all, about 10 s a clip, so a Bench run of 180 clips with nothing stale should take about 30 minutes. A whole run is not measured yet.

Their tcpWER was 127%, 143% and 152%. Most of it was extra words, 100–110% of the words said, of which Overheard words made up 84–87% of the words said: the same words kept from several Phones. Linking and picking are left as they are for spec #58, per the owner (2026-11-28).
