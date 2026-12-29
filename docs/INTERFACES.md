# Interfaces

What each phase can count on, so phases 3 to 6 can be built at the same time.
Tables are defined in `db/schema.sql`. The ontology (`ontology/ontology.yaml`)
lists the ones that may be shown to users.

## Tables

| Table | Filled by | Holds |
|---|---|---|
| sources | every loader, with `save_source` | web address, name, license, when it was read |
| researchers | 2, 3 | professors. `takes_undergrads` stays `unknown` without a source for the answer |
| name_matches | 2, 3 | "is this outside record our professor?" Hidden from users |
| match_labels | 3 | Brandon's hand labels, with some `set_aside`. Hidden |
| papers, topics, paper_topics, researcher_papers | 2 | papers of confirmed matches |
| paper_checks | 2 | a person's verdict on one paper. Hidden |
| grants, researcher_grants | 2 | grants already won |
| opportunities | 5 | grants people can still apply for |
| companies, majors, company_topics, company_majors | 6 | companies, typed in by hand |
| result_ratings | 4, 5, 6 | good or bad, and the kind of tester. Hidden |

Rules:

- Every table has an integer `id`. Every fact has a `source_id`, and the web
  address points to a page a person can open to check it.
- `name_matches.status` starts as `suggested`. Only a person changes it, with
  `loaders/review.py`. Code may fill in `score` and nothing else.
- `researcher_papers` and `researcher_grants` hold only confirmed links, minus
  papers marked wrong. A page can show every row. A rejected match loses its rows.
- `result_ratings.query` is what was searched for. For grant matches, write
  `grant match`. Never put a person's name in it.
- `topics` is shared. Add one with `INSERT ... ON CONFLICT (name) DO NOTHING`.

`name_matches.evidence` for each system. A missing value is `null` or `[]`:

```text
openalex  outside_id is an author ID, such as A123
  other_names: [text]    orcid: text    works_count: number    topics: [text]
  schools: [{name: text, years: [number]}]

nsf       outside_id is an award number, one row for each person on each award
  role: "lead" or "co-lead"    award_title: text    school: text
  starts_on, ends_on: "YYYY-MM-DD"    investigators: [text], lead first
  nsf_person_id: text, only known for the lead
```

## Who owns which files

A phase edits only its own files. Put tests in `tests/test_<file>.py`.

| Phase | Owns |
|---|---|
| 3 | `name_matching/`, `labeling/`, `loaders/department.py` |
| 4 | `search/`, `backend/graph.py`, `backend/reasons.py`, `backend/routes/research.py`, `frontend/index.html`, `frontend/research*` |
| 5 | `grant_matching/`, `loaders/grants_gov.py`, `backend/routes/grants.py`, `frontend/grants*` |
| 6 | `companies/`, `backend/routes/companies.py`, `frontend/companies*` |

Shared, so change these only in a small commit of their own and tell the other
phases: `db/`, `ontology/`, `loaders/fetch.py`, `loaders/sources.py`,
`backend/app.py`, `backend/database.py`, `backend/routes/ratings.py`,
`frontend/common.js`, `frontend/style.css`, `tests/conftest.py`,
`requirements.txt`, this file.

## Shared code

| Use | For |
|---|---|
| `loaders.fetch.fetch_json(api, url, params, body=, secret_params=, clean=, refresh=)` | every API call. Saves each answer once under `data/<api>/` and removes emails |
| `loaders.sources.save_source(conn, url, name, fetched_at, license)` | returns a `source_id` |
| `ontology.loader.load_ontology()` | types, labels and tables |
| `backend.database.Database` | a route argument that is a database connection |
| `frontend/common.js` | `element`, `link`, `getJson`, `ratingButtons`. Never put outside text in `innerHTML` |

A loader function takes `conn` and does not commit. The command line part opens
the connection, which commits at the end if nothing failed.

## Tests

`TEST_DATABASE_URL` in `.env` names the test database. Give each worktree its own
name, such as `aggie_atlas_test_phase3`. It is created on the first run. Use the
`db` fixture, or `saved_db` when the code opens its own connection. The internet
is blocked. Label made-up data FAKE.

## Parts Brandon writes

Each is a stub that raises `NotImplementedError`, with a skipped test. Nobody else
writes these, not even a simple version. Other code must say "not built yet" when
it catches that error, and never show made-up scores.

| Phase | File | Function | Returns |
|---|---|---|---|
| 3 | `name_matching/scoring.py` | `score_name_match(person: Person, record: OutsideRecord)` | `float`, from 0 to 1 |
| 4 | `search/ranking.py` | `rank_researchers(conn, query: str, limit: int = 5)` | `list[RankedResearcher]`, best first |
| 5 | `grant_matching/matching.py` | `match_grants(conn, researcher_id: int, open_opportunity_ids: Sequence[int], limit: int = 10)` | `list[GrantMatch]`, best first |

- `Person`: `name: str`, `department: str`
- `OutsideRecord`: `system: str`, `name: str`, `evidence: dict` (above)
- `RankedResearcher`: `researcher_id: int`, `score: float`, `paper_ids` and
  `grant_ids: tuple[int, ...]`
- `GrantMatch`: `opportunity_id: int`, `score: float`, `paper_ids` and
  `grant_ids: tuple[int, ...]`

The `paper_ids` and `grant_ids` are the records that made it fit. Claude's code
turns them into the reason shown on the page. Claude's code also removes closed
grants before calling `match_grants`.
