# Phase 4: the search

Claude wrote the search and the measure. Brandon collected and labeled the searches
used to test it.

| File | What it does |
|---|---|
| `search/test_set.csv` | 12 real student searches and the professors that fit each |
| `search/evaluation.py` | `score_results`: how good is one list of results? |
| `search/ranking.py` | `rank_researchers`: up to five professors, best first |
| `search/model.py` | Asks the small AI model on this computer |
| `search/index.py` | Works out the numbers for every paper and grant |
| `search/measure.py` | Scores both searches |

## How it works

There are two searches. Both give a professor the average of their best five papers
and grants, because adding them all up would only find whoever published the most.

- **By words:** finds papers and grants that contain the words of a topic. A list
  such as "drones, C++ and AI" is split into three topics first.
- **By meaning:** the all-minilm model turns the interest, and every title and
  abstract, into 384 numbers. Similar numbers mean a similar meaning, so "IoT" can
  match "embedded systems". It runs in Ollama on this computer.

The app searches by meaning, and falls back to words when the model is not running.
Nobody is shown when the best score is too low.

```bash
ollama pull all-minilm
.venv/bin/python -m search.index     # after loading papers, past grants or open grants
.venv/bin/python -m search.measure   # score the practice searches
```

## The measure

The share of the places that hold a good professor. There are as many places as
results, or as good professors that could have been shown (at most five), whichever is
more. When nobody fits, an empty list gets 1 and anything else gets 0. It was chosen
before any search was written.

## Results, 2026-12-31

| | Practice (7) | Final (5) |
|---|---|---|
| **By meaning** | 0.84 | 0.60 |
| **By words** | 0.43 | 0.60 |
| Five random professors | 0.30 | 0.26 |
| Never finding anybody | 0.43 | 0.40 |

- **On the final searches there is no clear difference.** Meaning won one, lost one
  and tied three.
- On practice, meaning won four, lost none and tied three. But its cutoff was picked on
  those same searches, so 0.84 is too kind.
- **Both missed the robotics search.** Words showed five wrong people and meaning
  showed nobody.
- Meaning wrongly showed two people for UX design. Words wrongly showed five for the
  medical search.
- 12 searches are few, and four are so broad that random picks do well. Claude helped
  with six of the 12 answers, and had seen the final searches while writing the code.
- Letu Qingge came up for "embedded systems" with papers that seem to fit, but was not
  labeled. The label was not changed after seeing the result.

**Decision.** The plan said to add the AI model only if it beat the word search on the
same test, and it tied. Brandon chose to use it anyway on 2026-12-31. When nobody fits,
it showed fewer wrong people: two in one search, against seven in three searches. That
is a judgment, not something the final test proved.

The final searches are now used up. A changed search needs new ones.

## What could be better

- A professor with fewer than five records gets a lower average, so somebody new, or
  with few papers loaded, is hard to find.
- A long list of topics becomes one blurred meaning. Searching each topic alone may
  help, but was worse on practice at telling when nobody fits.

## Why the test comes first

If you label after seeing results, you tend to call whatever came up "good". Then
the score measures your search agreeing with itself. So read the professors'
papers and grants, write down who fits, and commit the file before any search
code. Git then proves the order.

Beware of an easy score. With about 15 professors, five random ones will
include some good ones. Work out what random picks would score, and always report
your number next to it.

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
