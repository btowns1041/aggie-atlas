# Phase 4: your part, the search

The page, reasons and rating buttons are done. You write the part that decides
**which professors fit an interest**, and the part that **measures it**.

| File | You write |
|---|---|
| `search/test_set.csv` | About 20 real interests and the professors that fit each |
| `search/evaluation.py` | `score_results`: how good is one list of results? |
| `search/ranking.py` | `rank_researchers`: up to five professors, best first |

`rank_researchers` also returns the `paper_ids` and `grant_ids` that made each
person fit. The page shows them as the reason. A result with none is not shown.

## Why the test comes first

If you label after seeing results, you tend to call whatever came up "good". Then
the score measures your search agreeing with itself. So read the professors'
papers and grants, write down who fits, and commit the file before any search
code. Git then proves the order.

Beware of an easy score. With about 15 professors, five random ones will
include some good ones. Work out what random picks would score, and always report
your number next to it.

## Small steps

1. **Collect interests.** Use students' exact words from `docs/problem-notes.md`
   and later interviews. Never make one up.
   *Done when:* about 20 rows are in, each marked `practice` or `final`.
2. **Label them** by reading, with no search. Write `none` when nobody fits.
   *Done when:* `python -m search.test_set` reports no unknown names, and the
   file is committed.
3. **Choose the measure.** One option is the share of the results shown that are
   good (precision at 5). If only 2 professors fit, can a perfect search reach 1?
   What should an interest with nobody good score? Write your answers down.
   *Done when:* the tests in `tests/test_search_evaluation.py` run and pass,
   with your own cases added.
4. **Learn full-text search** in `psql`, with no Python. Look up `to_tsvector`,
   `websearch_to_tsquery` and `ts_rank` in the Postgres manual. Try "I like drones
   and know Python". Why might it find nothing?
   *Done when:* you can explain what each one does to that sentence.
5. **Build the baseline** in `rank_researchers`. The hard question: a professor
   has many papers, so how do they become one score? If you add them up, who wins
   unfairly? Pass the query as a parameter, never glued into the SQL.
   *Done when:* the tests in `tests/test_search_ranking.py` run and pass.
6. **Measure on `practice`.** Look at each bad result and write down why it
   happened. Change one thing at a time.
   *Done when:* you have a score, the random score, and a list of failures.
7. **Try embeddings, only if the failures call for them.** They turn text into
   numbers so that "UAV" lands near "drone", which word search misses. A small
   open model that runs on this Mac is `all-MiniLM-L6-v2` from the
   `sentence-transformers` package. Read its model card for the license and how
   much text it reads before cutting off. It is free, but a large download.
   *Done when:* both searches have a score on the same `practice` rows.
8. **Score `final` once** with each search, then stop changing things.
   *Done when:* the numbers are in the docs, even if they are bad.

## A fair comparison

- Same interests, same labels, same five results, same text for both searches.
- Pick the measure before you see any scores.
- Give both the same amount of tuning, on `practice` only.
- 20 interests is few. Count on how many each search won, lost and tied. If it is
  close, say "no clear difference" and keep the simpler one.
- Embeddings always find a "nearest" professor, even for "opera". Decide when to
  return nobody.
- They cost something too: a slower start, a big package, and reasons that are
  harder to explain. Beating the baseline has to be worth that.

The ratings from testers are a second, separate measure. They only cover results
that were shown, so they cannot tell you about a good professor the search missed.
