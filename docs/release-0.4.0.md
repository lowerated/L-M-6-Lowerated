# lowerated 0.4.0

**A decision model you can run on your own computer.** LM6 can now read whole reviews with Strands Decider v2 (E2B), an open model by the Strands Agents team at AWS. On 303 held-back reviews, its agreement with the critics' own marks was 0.85, against 0.74 for LM6's own two models. Install it with `pip install "lowerated[decider]"`. It needs Python 3.11 or newer.

**Ratings will change.** Ratings from 0.4.0 can't be compared with older ones.

Fixed:
- Bad reviews counted as good ones. The sentiment score took the larger of the two answers, whichever it was, so no comment could score under 5.
- A long review counted more than a short one. Now every review counts once.
- Only the words picked out of a sentence were judged. Now the whole sentence is.
- `pip install lowerated` didn't install everything the package needs.
- Reading reviews from a file or a link failed, and the examples in the docs didn't run.

Added:
- `Entity(..., engine="decider" or "classic")`, and `title=` in `rate` and `update_rating`.
- Tests, and a page on how LM6 was measured.
