# The full remake on two kinds of Card

**Conclusion: the whole Test clip set, 180 clips, was remade and scored twice, on RTX 2000 Ada and on RTX 4000 Ada Cards, for $1.34 in all. Each remake cost $0.60–0.74 and took about an hour on the 2 or 3 GPUs RunPod had free. The two Cards' scores agree to a tenth of a word in 100, so the Card noise is far too small to hide a change of 2 words in 100 in any Scenario. A Bench run on the Mac with nothing to remake takes about 33 minutes. Every Scenario gets more than one word wrong for each word said, mostly extra words from Phones overhearing each other.**

Spec #92's one full remake (#102), 29 November 2026, after the work around the models was redone (#98–#101, #103), and the first scoreboard per Scenario of the code that becomes main.

## How it was run

Both remakes ran the Bench's own path: the Remaking within the owner's limits (ADR 132), `--card` naming the kind of Card, and every clip replayed and scored on the Mac. The Bench was played on this branch alone, as `scripts/bench` plays main, rather than against main. Main's code is the CPU-bound hearing of `the-first-full-remake.md`, so the same rental would have remade main's 180 clips too, at 0.34 GPU seconds per Phone second against a quote at 0.07: each GPU hears main's share first, would have stopped at its quote, and so never reached the branch's clips.

No run asked for the owner's yes. RunPod had only 3 RTX 2000 Adas and 2 RTX 4000 Adas free, so each remake took about an hour rather than the 45 minutes 4 GPUs would.

## What each remake cost and took

| | RTX 2000 Ada, $0.247/h | RTX 4000 Ada, $0.287/h |
|---|---|---|
| GPUs | 3 | 2 |
| Time from asking for the GPUs to the last ending | 58 min | 64 min |
| GPU time in all | 2.8 GPU hours | 2.1 GPU hours |
| Cost by price × time | $0.69, plus $0.05 for the 4 clips it didn't reach | $0.60 |
| Quote | $0.71, and it stopped there | $0.81 |
| GPU seconds per Phone second, start included | 0.070–0.071, and about 0.075 on the GPU stopped at its quote | 0.053–0.054 |
| Inside the Shared trips alone | 0.052 | 0.031 |
| Cores offered | 5 | 7 and 13 |
| A trip carrying 8 Phones, median | 0.89–0.91 s | 0.50–0.52 s |
| GPU busy, median trip | 87% | 73–75% |
| CPU busy, median trip | 29% | 29–36% |

RunPod had billed $1.30 of the day's rentals by the end, against $1.34 by price × time.

- **The RTX 4000 Ada is the cheaper Card for a remake**, $0.60 against $0.74, though dearer by the hour: it hears about a third faster. The Bench picks the Card with the cheapest quote, and its quote assumes every Card hears at the same speed, so it rents RTX 2000 Adas. The difference is about 15 cents a full remake.
- **One RTX 2000 Ada reached its quote** with 4 of its 60 clips unheard (Echoey room 20, 23, 26 and 29). Its share was 47,218 Phone seconds, quoted at 0.07 per Phone second plus 3 minutes for its start: 58 minutes. The other two finished in 54 minutes, at 0.070–0.071. A second Bench run remade the 4 clips on 4 GPUs for $0.05. **[inferred]** Its host was about 7% slower; it printed nothing, as a GPU stopped at its quote keeps no output, so why is not known.
- **The quote's hearing speed is raised from 0.07 to 0.08** GPU seconds per Phone second, so a full remake on the slowest of these hosts finishes inside its quote. A remake still pays only for the time it uses. The full set is now quoted at about $0.82 on RTX 2000 Adas.
- **About a third of a GPU's time is outside the Shared trips**, on both Cards: 0.019–0.022 GPU seconds per Phone second for installing, loading the models, fetching the clips and the session around hearing (the Clock match, converting each Phone's audio, the Transcript, keeping the hearing on the Home shelf).
- The trips on the RTX 2000 Ada match the check rental (`a-full-table-on-the-smallest-card.md`): 0.9 s for 8 Phones, the GPU the busiest part.

## The Bench's time on the Mac

| Bench run | On the Mac before renting | Renting | Replaying and scoring the remade clips | In all |
|---|---|---|---|---|
| RTX 2000 Ada, nothing heard yet | 1 min | 58 min | 25 min | 85 min |
| RTX 4000 Ada, nothing heard yet | 8 min | 64 min | 35 min | 108 min |
| RTX 2000 Ada again, 4 clips to remake | 33 min | 3.5 min | 1 min | 38 min |

A Bench run replays every clip before it rents, so the third run's first 33 minutes are **a whole Bench run with nothing stale: about 33 minutes**, within spec #58's 20 to 40 (story 89). That is replaying and scoring 180 clips, about 11 s each, as in `the-first-full-remake.md`. With a full remake, a run takes about 1½–2 hours.

## The scoreboard per Scenario

The share of the words said that the Transcript got wrong, by tcpWER (ADR 142), each Scenario's mean over its 30 clips, on each Card; and beside it, from the RTX 2000 Ada run, what makes it up. Speed is when a word became final after being said, the typical delay and the slowest word in ten, the same on both Cards to 0.01 s.

| Scenario | RTX 2000 Ada | RTX 4000 Ada | Wrong person | Missed | Extra (of it Overheard) | Misheard | Speed |
|---|---|---|---|---|---|---|---|
| Typical table | 113.4% | 113.5% | 19.7% | 17.2% | 76.3% (57.8%) | 20.0% | 1.74 s, 2.62 s |
| Talking over each other | 139.4% | 139.4% | 35.4% | 28.8% | 78.0% (51.0%) | 32.6% | 1.79 s, 2.67 s |
| Big table | 141.3% | 141.2% | 21.2% | 16.0% | 105.3% (80.5%) | 20.0% | 1.74 s, 2.60 s |
| No Phone nearby | 110.9% | 110.9% | 18.4% | 17.0% | 74.0% (57.0%) | 19.9% | 1.76 s, 2.62 s |
| Noisy room | 202.5% | 202.5% | 55.6% | 44.8% | 131.6% (66.5%) | 26.1% | 1.80 s, 2.72 s |
| Echoey room | 134.2% | 134.1% | 22.5% | 17.3% | 96.8% (68.8%) | 20.1% | 1.78 s, 2.63 s |

- **Every Scenario gets more words wrong than were said.** Extra words are most of it, 74–132 in 100, and Overheard words are most of those: the same words kept from several Phones. This is what `the-first-full-remake.md` found on three clips. It is the work of linking and picking (#91), not hearing.
- **The Noisy room is the hardest by far**, 2 wrong for each word said, with the most words missed (45 in 100) and credited to the wrong person (56 in 100).
- **No Phone nearby scores like the Typical table**, so distance from the Phones barely matters yet beside the extra words.
- Clips differ a great deal: within a Scenario, one clip's score sits typically 37–49 points from the Scenario's mean.

## The Card noise

The same code's scores on the two Cards, compared clip by clip as the Bench compares a branch with main (ADR 142):

| Scenario | RTX 4000 Ada less RTX 2000 Ada | 95% range | Spread of the per-clip difference, in 100 |
|---|---|---|---|
| Typical table | +0.02 in 100 | −0.11 to +0.13 | 0.34 |
| Talking over each other | +0.02 | −0.13 to +0.20 | 0.47 |
| Big table | −0.08 | −0.16 to −0.01 | 0.21 |
| No Phone nearby | +0.04 | −0.05 to +0.14 | 0.28 |
| Noisy room | +0.00 | −0.19 to +0.21 | 0.56 |
| Echoey room | −0.09 | −0.28 to +0.04 | 0.47 |

Hearing the same clip on another kind of Card changes a clip's score by about a third of a word in 100, and a Scenario's by under a tenth. The Big table's −0.08 is marked real by the Bench's own test: the Cards differ measurably, but by a twenty-fifth of a 2-in-100 change. So a branch's hearing made on another Card than main's barely moves its score, and story 65's same-Card remake of main is not needed.

## Can each Scenario show a change of 2 wrong words in 100?

**Yes, all six, as far as the Card noise goes; not yet tested against a real change.** The Bench marks a move real when the 95% range of the mean per-clip difference excludes zero (ADR 142). With 30 clips, a move of 2 in 100 is marked real when the change's effect differs from clip to clip by less than about 5.6 points (the spread of the per-clip difference). The Card noise's spread is 0.2–0.6 points, a tenth of that or less, in every Scenario.

How evenly a real change acts across clips is not measured yet. The first change compared with main, linking and picking (#91), will show its spread, and with it whether 30 clips are enough. **No clips were added**: no Scenario falls short on what is measured, and adding clips means remaking the Test clip set on the Mac (40 minutes) and its hearings (about $0.80 a Card) to size a spread no one has measured.

## What a GPU's printed output keeps

RunPod returns only the last 1 MB of a GPU's output. Each GPU's `gpu-N.log` here is cut to exactly 1 MB, keeping about 3,390 Shared trip App log entries, about the last 53 of its 60 or 90 clips; the earliest clips' entries and the install's lines are lost. Nothing above needs them: each GPU's time comes from the Bench's own record of its rental and the GPU's last line, and the trip figures from the entries kept. A GPU stopped at its quote keeps no output at all, which is why the slow RTX 2000 Ada's speed is inferred.
