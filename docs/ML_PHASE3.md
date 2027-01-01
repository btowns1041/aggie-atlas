# Phase 3 starting guide: name matching

Done for Computer Science. The results are below.

## The problem

OpenAlex says "J. Smith" wrote a paper. Is that our Dr. Jane Smith, or somebody
else? One person can appear under several spellings, and one spelling can cover
several people. The function gives each pair a score from 0 (different people) to
1 (same person). It only suggests. A person still confirms unclear cases.

## Get your data ready

1. Copy `labeling/files/department_template.csv` to
   `labeling/files/computer_science.csv` and type in the professors from the
   [faculty page](https://www.ncat.edu/coe/departments/cs/people/faculty-and-staff.php).
   No emails. The page refuses automated reading, so this is by hand.
2. `.venv/bin/python -m db.create_tables`
3. `.venv/bin/python -m labeling.import_department labeling/files/computer_science.csv`
4. `.venv/bin/python -m labeling.make_pairs --search`
5. `.venv/bin/python -m labeling.label --by YOUR_INITIALS`

Labels are saved in the `match_labels` table. For a backup copy, run
`.venv/bin/python -m labeling.export_labels labels.csv`.

Quit labeling at any time with `q` and run it again to go on. Use "unsure" when
the evidence does not settle it. A guess makes your measurements wrong.

## How the score works

`score_name_match(person, record)` in `matching/scoring.py` compares names only.

1. The last names must agree. If they do not, the score is 0. Half of a double
   last name counts for less.
2. The first names then decide:

| First names | Example, for Jane Smith | Score |
|---|---|---|
| The same | Jane Smith | 1.0 |
| Swapped without a comma | Smith Jane | 0.9 |
| One given name in common | Mary Jane Smith | 0.8 |
| Short form | Jan Smith | 0.7 |
| Only an initial | J. Smith | 0.6 |
| No first name, or another middle initial | Smith | 0.3 |
| Another first name | Ann Smith | 0.1 |

The best spelling on a record counts. The numbers are judgments, not learned. Only
their order matters, because the cutoff is picked from the labels.

**What it cannot do:** tell apart two people with the same name. It gives both 1.0.
Topics or years might help, but a clue should only be added once the training
labels show that it does. The school does not help, because our searches only
return records that mention A&T.

**Which mistake is worse:** a wrong match, because it puts somebody else's papers
on a professor's page. So the cutoff favors precision (it uses F0.5).

## Ideas to read about

- **String similarity:** ways to measure how alike two names are. Look up edit
  distance and Jaro-Winkler. Ask what each does with "J. Smith".
- **Blocking:** comparing only pairs that share something, such as a last name,
  because comparing everyone with everyone is slow. A pair that blocking drops can
  never be found.
- **Precision:** of the pairs you called the same, how many really are?
- **Recall:** of the pairs that really are the same, how many did you find?
- **Data leakage:** learning something from the test pairs before the final
  measurement, which makes the score look better than it is.

## Results

Measured on 2026-12-30. Brandon labeled 139 pairs for 17 Computer Science
professors. The code was written before any label existed. The cutoff, 1.00, was
picked from the training pairs, and the test pairs were measured once.

| Test pairs (5 professors) | Precision | Recall | Pairs |
|---|---|---|---|
| All | 94% (15 of 16) | 88% (15 of 17) | 40 |
| NSF | 100% (9 of 9) | 100% (9 of 9) | 17 |
| OpenAlex | 86% (6 of 7) | 75% (6 of 8) | 23 |

| Training pairs (12 professors) | Precision | Recall | Pairs |
|---|---|---|---|
| All | 96% (45 of 47) | 98% (45 of 46) | 99 |
| NSF | 100% (31 of 31) | 100% (31 of 31) | 48 |
| OpenAlex | 88% (14 of 16) | 93% (14 of 15) | 51 |

**How to read this**

- OpenAlex is the real test. NSF pairs are easy, and they lift the total.
- The test is small. One more OpenAlex mistake would move recall by about 12 points.
- In training, both wrong matches were other people with the same name, in medical
  fields. The one miss was a record with only initials.
- No pair was marked unsure, and nobody has labeled the pairs a second time, so
  some labels may be wrong.
- The plan asked for about 200 pairs. There are 139.

These test pairs are now used up. If the score changes, measure it on newly labeled
professors, such as another department.

## Accepting clear matches automatically

A perfect name score is not enough, because two people can share a name. So
`matching/clear.py` accepts a match only when the full name agrees, A&T is the only
school on the record's newest papers, and nobody else seems to have that name. The
exact rules are at the top of the file.

```bash
.venv/bin/python -m matching.clear          # look first. Saves nothing
.venv/bin/python -m matching.clear --save
```

Measured on 2026-12-31 with all 139 labels, as if nobody had decided anything:

| Labels | Accepted and right | Accepted and wrong | Theirs, left to a person |
|---|---|---|---|
| Practice | 28 | 0 | 18 |
| Set aside | 6 | 0 | 11 |

- None wrong out of 34 is not a promise. With 34 tries, the real rate could still be
  as high as about 9%. It may also be worse in other departments.
- The set aside labels were used once before, for the name score, so this is not a
  fresh test. The rule was fixed before they were counted.
- It accepts about half of the real matches. That is the price of being strict.
- The rule about shared names came from two wrong records for one professor. They
  failed the school rule by only one year.
- Records with a different name are folded away on the review page and not rejected.
  All 72 labeled ones were somebody else, but two that a person confirmed were our
  own professor with a misspelled name.

### What Biology showed

Biology was the first department after Computer Science, on 2026-12-31. The rule picked
45 records. Only the 4 that looked doubtful were checked by a person: 3 were somebody
else's. Each of the 3 held one paper on an unrelated subject, which OpenAlex had given
to the wrong person. Nothing had been saved.

So the rule got a fifth part: an OpenAlex record with fewer than 5 papers goes to a
person. With it, the labels above give 31 right (25 practice, 6 set aside), 0 wrong and
32 left. It was written after seeing the 3 mistakes, so Biology does not test it. The
next department does.

The rule then accepted 32 records in Biology. Nobody has checked those one by one.

### Records that hold several people

In Kinesiology and Engineering, 3 records that the rule picked were the right person, but
also held many papers by others with the same name.

The first idea was to look for mixed subjects. It did not work: several good records
covered as many subjects as the bad ones. What worked was asking if the papers link up
(`matching/links.py`). Start from the papers that name A&T. A paper is linked when it
shares a co-author or a narrow subject with a linked paper. Count what is left over.

| Records | Papers that do not link up |
|---|---|
| The 3 mixed ones | 46%, 52% and 73% |
| Most good ones | Under 15% |

A record with more than a third left over now goes to a person, and so do the
professor's NSF awards if there is no other good record.

- The limit of a third was chosen after seeing those 3 records, so they do not test it.
- The labels give the same result as before: 31 right, 0 wrong, 32 left. They hold no
  known mixed record that the older parts would accept, so they do not test it either.
- It also questions professors who changed fields when they came to A&T, because their
  older papers do not link up. Of the records accepted before, it questions 3: one mixed
  record, one that looks like a change of field, and one with only 5 papers.
- It can miss a mixed record when the other person has the same narrow subject. One
  record with 1,214 papers by several people had almost nothing left over. Only the
  school and shared name parts stop that one.
- A few wrong papers in a good record still get through. People check those on the
  review page.

## Traps

- **Do not tune on the test group.** If you change the code after the final test, that
  test result no longer counts as a fair one. You will see the test pairs while
  labeling, so take your clue list from training pairs only.
- **The pairs are picked to be hard**, so your result describes these pairs. It is
  not the error rate over all of A&T.
- **The test group is small.** It holds about 30% of the professors, so perhaps
  five people. Report the counts, not only a percentage.
- **Some true matches are never offered.** The search starts from last names, so
  a professor who published under another last name is missed. Your recall will not
  show that.
- **Many NSF pairs are easy**, because the award already names A&T. Measure
  OpenAlex and NSF separately too.
- **A result near 100% is a reason to look for a mistake**, not to celebrate yet.
