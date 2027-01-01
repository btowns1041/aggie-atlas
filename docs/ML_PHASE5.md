# Phase 5: matching grants to professors

`match_grants` in `grants/matching.py` picks the open grants for one professor. It
compares each grant with every paper and past grant of theirs, by meaning, and averages
the best three. Without the AI model it falls back to shared words. How good it is:
"Results so far", below. The rest of this page is the guide it was built from.

Run this after loading new grants, or they cannot be matched by meaning:

```bash
.venv/bin/python -m grants.load
.venv/bin/python -m search.index
```

**In:** a professor's id, the ids of grants that are still open, and a limit.
**Out:** a list of `GrantMatch`, best first. Each has a score, plus the ids of the
professor's own papers and past grants that made it fit. The page turns those ids
into the reason. A match with no ids is hidden, because nobody could check it.

## The data you have

| Table | Useful columns | Watch out |
|---|---|---|
| `opportunities` | title, description, agency, eligibility | Some descriptions are one line, others are pages of rules |
| `papers`, through `researcher_papers` | title, abstract, year | Some papers have no abstract |
| `topics`, through `paper_topics` | name, score | Open grants have no topics |
| `grants`, through `researcher_grants` | title, abstract, funder, ends_on | NSF only, so NIH or Army work is missing |

- More than half of the open grants on 2026-12-29 were from NIH and other health
  agencies. Think about what that does to a Computer Science professor's list.
- Eligibility is a rule, not a matter of taste. Decide whether it belongs in your
  score, or only on the page, where it is shown now.

## What carries over from Phase 4

Phase 4 compares a student's few words with a professor's records. Here a whole
grant description is compared with the same records. Ask yourself: which parts of
your Phase 4 code expect a short question? What happens to them with 1,000 words?

## Testing it fairly

- Write down which grants fit 2 or 3 professors **before** looking at your
  results. Otherwise you will tend to agree with your own code.
- Keep one professor aside, and do not look at their results while tuning.
- Compare with something simple. A score means little without one.
- Measure the share of the top 5 or 10 that are good, and always say how many were
  rated. Two professors is a small test, so do not claim more than that.
- Professors only rate what they are shown, so ratings cannot reveal a good grant
  that you missed. Your own list from the first point can.
- `result_ratings` stores the grant and good or bad, but not which professor it
  was for. Test one professor at a time and note the start and end times yourself.
- Only real professors' ratings count. Delete your own test clicks first.

## Small steps

1. **Read by eye.** Pick one professor and read 20 open grants.
   *Done when* you have written down 3 that fit, 3 that do not, and why.
2. **Return something valid.** Read the professor's records with SQL, passing
   values as parameters. *Done when* you can print their titles and abstracts.
3. **The simplest score you can explain.** *Done when* the tests in
   `tests/test_grant_matching.py` pass with the skip lines removed.
4. **Reasons.** Return the records that really raised the score, not every record.
   *Done when* you can open 5 matches and agree with each reason.
5. **Look at mistakes.** *Done when* you have written down 5 bad matches and the
   cause of each.
6. **One change at a time.** Fix the most common cause and measure again.
   *Done when* you have before and after numbers on the same list, including one
   change that did not help.
7. **Professors.** Have at least 2 rate their matches on the page.
   *Done when* the share marked good, and how many were rated, are written down.

## Be ready to explain

Why this score and not another? What does it get wrong? How do you know it is
better than the simple version? Who is left out, such as a new professor with no
papers?

## Results so far

On 2026-12-31 Claude wrote both versions, by meaning and by words, at Brandon's
request. Brandon labeled open grants for two practice professors. The page was shuffled
and did not say where each grant came from. He labeled the second professor after
hearing how the first one turned out, but without seeing any scores for the second.

| Top 10 that fit | Professor 1 | Professor 2 | Both |
|---|---|---|---|
| By meaning, used by the app | 8 of 10 | 7 of 10 | 15 of 20 |
| By words | 5 of 10 | 7 of 10 | 12 of 20 |
| Random grants | 2 of 6 | 2 of 6 | 4 of 12 |

- Two professors is a small test. 15 against 12 could be luck. Both look better than
  random grants.
- A student made the labels, not the professors.
- The labels only cover grants that one version picked, plus the random ones. Good
  grants that neither version found are not counted.
- By meaning missed the NSF grant for historically Black colleges for Professor 1. It
  was in place 16, and by words put it third.
- The Tribal colleges grant shows that a topic can fit when the college may not be
  allowed to apply. Eligibility has to be checked apart from the match.

**A change that did not clearly help.** The two versions make different mistakes, so
their rankings were combined (reciprocal rank fusion with the usual setting of 60). It
got 5 of 10 for Professor 1 with 2 not labeled, and 8 of 10 for Professor 2 with 1 not
labeled. That is between 13 and 16 of 20, so it was left out.

**Final test, run once on 2026-12-31.** Professor 3 was kept aside. Their labels were
committed before the test ran, and no code changed after it.

| Top 10 that fit | Professor 3 | All three professors |
|---|---|---|
| By meaning, used by the app | 10 of 10 | 25 of 30 |
| By words | 6 of 10 | 18 of 30 |
| Random grants | 2 of 6 | 6 of 18 |

10 of 10 looks too good, so do not read it as "always right":

- It is one professor, and the labels came from a student who leaned towards yes. 15
  of the 23 grants were marked as fitting.
- Some matches are weak. A grant for recording endangered languages was marked as
  fitting, but the reason shown is a review of AI for medical images.
- Some of the ten may not be open to a university. For 6 of them the eligibility on
  Grants.gov does not clearly say, and the page tells the professor to check.
- By meaning was ahead for two professors and tied for one.

The final professor is now used up. Changing the code and testing on them again would
not be fair.

**Next.** At least two professors rate their own matches. They know their work, so
their answers count for more than these.
