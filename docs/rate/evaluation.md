# How well does LM6 read a review?

**The test.** 700 full reviews from independent critics' sites, each by a critic who also gave the film a mark. The marks were turned into a scale of 0 to 10. 370 reviews were used to choose between the methods and to fit the final scale. The other 330 were kept back and looked at once. Reviews that still spelled out their mark in the text are left out below, which leaves 303.

| On the 303 held-back reviews | LM6's own two models (`classic`) | Strands Decider v2 E2B (`decider`) | Both mixed |
|---|---|---|---|
| Agreement with the critics' order (Spearman, 1 is perfect) | 0.74 | 0.85 | 0.86 |
| The same, inside one site at a time | 0.74 | 0.85 | 0.85 |
| Average miss, out of 10 | 0.91 | 0.69 | 0.68 |
| Agreement on reviews over 600 words (85 reviews) | 0.58 | 0.89 | 0.88 |
| Dark films against light ones with the same marks | 0.00 | +0.12 | +0.14 |

Mixing the two gained almost nothing, so the `decider` engine gives the rating by itself.

The `classic` column uses the fixes in 0.4.0 and weights fitted on the same 370 reviews, so it is better than what 0.3.x gave.

**What this doesn't show.**
- All the reviews are in English and about films.
- It measures how well LM6 reads what a critic thinks. Whether a film is good is another matter.
- One review can still be read wrongly, by about 0.7 points out of 10 on average. A film's rating needs several reviews. We use at least 10.
- Ratings of films close together can swap places when reviews are added.
