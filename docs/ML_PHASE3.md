# Phase 3 starting guide: name matching

You write this part. Everything around it is ready.

## The problem

OpenAlex says "J. Smith" wrote a paper. Is that our Dr. Jane Smith, or somebody
else? One person can appear under several spellings, and one spelling can cover
several people. Your function gives each pair a score from 0 (different people) to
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

## What you fill in

`score_name_match(person, record)` in `matching/scoring.py`.

- `person` has `name` and `department`.
- `record` has `system` ("openalex" or "nsf"), `name`, and `evidence`, a
  dictionary described in `docs/INTERFACES.md`. Evidence is often missing.

Get labeled pairs with `load_labeled_pairs(conn, "train")` from
`labeling/dataset.py`, where `conn` comes from `connect()` in `db/connection.py`.
Each has `person`, `record` and `is_same`. Unsure pairs are left out.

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

## Small steps

| Step | Done when |
|---|---|
| 1. Label the pairs | Every pair has an answer, and you can describe three hard ones |
| 2. Read 20 training pairs and list what helped you decide | You have a written list of clues, and know which are in `evidence` |
| 3. Choose, before coding, which mistake is worse: a wrong match or a missed one | You wrote one sentence with your reason |
| 4. Write the simplest score you can explain, using only the names | The skipped tests in `tests/test_name_matching.py` pass with the skips removed |
| 5. Write your own precision and recall code | It gives the right answer on 5 made-up pairs you worked out on paper |
| 6. Measure on the training pairs and read every mistake | You have grouped the mistakes by cause |
| 7. Add one clue at a time and measure again | You can say what each clue changed, and you removed any that did not help |
| 8. Pick the score that counts as a match, using training pairs only | The number and the reason are written down |
| 9. Load `"test"` and measure once | Precision and recall are written down with the number of pairs, even if they are low |

## Traps

- **Do not tune on the test group.** If you change the code after step 9, that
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
