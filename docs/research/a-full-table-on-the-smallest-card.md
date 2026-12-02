# A full table on the smallest Card a session rents

**Conclusion: hearing keeps up. On the 5-core RTX 2000 Ada a live session rents, a full table of 8 Phones was heard in 53 s for a 120 s clip, 0.063 GPU seconds per Phone second, about a fifth of the 0.34 the remake quote used. A trip carrying all 8 Phones took a median 0.94 s of each 2 s beat. The GPU was the busiest part, working 84% of the time, while the CPU was 29% busy. The quote's hearing speed is lowered to 0.07.**

The one short check rental of spec #92 (#101), 29 November 2026, after the work around the models was redone in the clean-sheet build: the machine-learning library's CPU threads held to the cores offered (#103), the Diarizer's view of the sound made on the GPU (#99), a score beside each guess (#100) and each Shared trip's time written to the App log (#98). That GPU code had never run on a real GPU before; it ran without a fault.

## How it was measured

One rental of an **RTX 2000 Ada Generation, 16 GB, secure, $0.247/h** with its disk, the cheapest Card RunPod offered, so the one a live session rents. Hearing found **5 cores offered** and held the library to 5 threads, as #813 found 5.1 cores on this Card in the earlier build (`phone-ladder.md`).

The Bench remade the Recorded hearing of one Test clip, `typical-table-1`, through its own Remaking, so the owner's limits held (ADR 132): a full table of 8 Phones, 120 s long, 843.6 Phone seconds. It was quoted at $0.03. The Mac waited 153 s from asking for the GPU to ending it: 33 s installing, then the models fetched and loaded, the clip fetched, and the clip heard. **It cost about $0.01** by price × time; RunPod had billed nothing for it when asked straight after. The GPU was ended, and afterwards RunPod listed no GPU on the account at all.

A remake plays the clip as fast as it can be heard rather than at talking speed, so hearing keeps up when the whole clip is heard in less time than it lasts. Every measure below is from the GPU's 67 Shared trip App log entries, one per trip, kept beside the run's results now that a Bench run brings back what each GPU printed.

## What it says

| | |
|---|---|
| Card, cores offered | RTX 2000 Ada, 5 |
| Hearing the clip, from the session's start to its last trip | 53.4 s for 120 s of clip, 0.45 of real time |
| GPU seconds per Phone second | **0.063** (0.057 inside the trips alone) |
| A trip carrying all 8 Phones, median | 0.94 s of a 2 s beat |
| The slowest trip | 1.29 s |
| GPU busy, the whole hearing | **84%** (median trip 87%) |
| CPU busy, share of the 5 cores, the whole hearing | **29%** |

Where the median trip's time went, by how many Phones it carried, in seconds:

| Phones in the trip | Trips | Trip | GPU | CPU preparing | Reading out | CPU busy | GPU busy |
|---|---|---|---|---|---|---|---|
| 1 | 3 | 0.066 | 0.065 | 0.000 | 0.017 | 31% | 57% |
| 2 | 4 | 0.157 | 0.154 | 0.000 | 0.044 | 33% | 86% |
| 3 | 3 | 0.245 | 0.237 | 0.000 | 0.091 | 37% | 80% |
| 5 | 13 | 0.410 | 0.368 | 0.001 | 0.328 | 33% | 83% |
| 6 | 4 | 0.649 | 0.630 | 0.001 | 0.571 | 30% | 88% |
| 7 | 9 | 0.759 | 0.727 | 0.001 | 0.670 | 29% | 87% |
| 8 | 31 | 0.944 | 0.919 | 0.001 | 0.859 | 28% | 87% |

- **The GPU's own work is nearly the whole trip**: 0.92 of 0.94 s at 8 Phones. The CPU's preparing is about a millisecond. Reading out mostly overlaps the GPU's work: it includes waiting for the GPU to finish, since the GPU is now timed by its own marks, so it is not added on top.
- **The GPU's work grows about one-for-one with the Phones**, about 0.11 s per Phone, so the Diarizer's and the speech model's work per Phone, not the cost of a trip, sets the pace. By that, one trip every 2 s would hold about 16 Phones on this Card, in line with the 17 the earlier build reached on the same Card (`phone-ladder.md`). **[inferred]** Not measured past 8 here.
- **The CPU was under a third busy, and little of that is work.** **[inferred]** About one of the 5 cores is likely the CPU waiting on the GPU while reading out, which keeps a core spinning; the rest is the session around the models.
- **Outside the trips**, the session around hearing (the Phone link, the Clock match, converting each Phone's audio, the Transcript) took about 6 s of the 53 s.
- Trips rarely carry fewer than all the Phones present: 31 of the 67 carried 8. The others came where Phones joined late or at a Phone's first beats. The remake's clock jumps ahead rather than waiting, so the trips' `waited` and `behind` figures (at most 0.1 s) say nothing about live timing here.

## Against the first full remake

| | First full remake, 28 Nov (`the-first-full-remake.md`) | This rental |
|---|---|---|
| Card, cores | RTX A5000, 7.65 of 96 CPUs; RTX 4000 Ada, 48 CPUs | RTX 2000 Ada, 5 |
| GPU seconds per Phone second | 0.33–0.34; 0.079–0.083 | **0.063** |
| GPU busy | 0% whenever sampled | 84% |

On the smallest machine, hearing is now faster than it was on a 48-CPU host, and the GPU, not the CPU, sets its pace.

## The quote

The remake quote's hearing speed is lowered from 0.34 to **0.07** GPU seconds per Phone second: the 0.063 measured, rounded up by about a tenth because one clip was measured. A tighter quote stops a remake partway once a GPU's time reaches its share. A looser one costs nothing, since a remake pays only for the time it uses. Clips with 6 or 7 Phones should take no more per Phone second, since a trip's work grows with its Phones (table above).

At 0.07, the full Test clip set, 140,265 Phone seconds, is quoted at about 2.9 GPU hours with four starts: about **$0.72 on RTX 2000 Ada Cards** or $0.84 on RTX 4000 Adas, about 45 minutes on 4 GPUs. That is under spec #58's $1–1.50 and well within the owner's $5 Rental limit. The full remake (#102) will measure what it really costs.
