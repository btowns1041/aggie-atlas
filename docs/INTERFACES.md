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
| match_labels | 3 | hand labels (`same`, `different`, `unsure`), who labeled, and some `set_aside`. Hidden |
| papers, topics, paper_topics, researcher_papers | 2 | papers of confirmed matches |
| match_papers | 2 | which outside record lists which paper, also for undecided and rejected matches. Hidden |
| paper_checks | 2 | a person's verdict on one paper. Hidden |
| grants, researcher_grants | 2 | grants already won |
| opportunities | 5 | grants people can still apply for |
| companies, majors, company_topics, company_majors | 6 | companies, typed in by hand |
| result_ratings | 4, 5, 6 | good or bad, and the kind of tester. Hidden |

Rules:

- Every table has an integer `id`. Every fact has a `source_id`, and the web
  address points to a page a person can open to check it.
- `name_matches.status` starts as `suggested`. Only a person changes it, through
  `loaders/matches.py`. Code may fill in `score` and nothing else.
- Labeling a pair in Phase 3 adds a `name_matches` row if there is none, as
  `suggested` with no score. So `loaders.review list` can show extra rows, some of
  them random pairs. A label never confirms or rejects a match.
- `researcher_papers` and `researcher_grants` hold only confirmed links, minus
  papers marked wrong. A page can show every row. Only `loaders/matches.py` writes
  them. A paper stays linked while any confirmed match lists it.
- `result_ratings.query` is what was searched for. For grant matches, write
  `grant match`. Never put a person's name in it.
- An open grant is one with `still_listed` true and no deadline in the past. The
  loader sets `still_listed` to false when Grants.gov drops a grant.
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
| 2 | `db/`, `ontology/`, `loaders/`, `requirements.txt`, `ruff.toml`, CI, `docs/PLAN.md`, this file |
| 3 | `matching/`, `labeling/` |
| 4 | `search/`, `web/` (the app, shared layout and CSS), except the parts below |
| 5 | `grants/`, `web/routes/grants.py`, `web/static/grants/` |
| 6 | `internships/`, `web/routes/internships.py`, `web/static/internships/` |

Need a change in another phase's file? Ask that phase.

Each `web/routes/<name>.py` exports a FastAPI `router`. `web/app.py` already
includes all of them, under `/api/research`, `/api/grants`, `/api/internships`,
`/api/ratings` and `/api/review`, and serves `web/static/`. So `web/static/grants/index.html` opens
at `/grants/`.

## Shared code

| Use | For |
|---|---|
| `loaders.fetch.fetch_json(api, url, params, body=, secret_params=, clean=, refresh=)` | every API call. Saves each answer once under `data/<api>/` and removes emails |
| `loaders.sources.save_source(conn, url, name, fetched_at, license)` | returns a `source_id` |
| `loaders.names.read_name(name)` | `first` and `last` as written, without "Jr." or "Ph.D.". Reads names only, never compares them |
| `ontology.loader.load_ontology()` | types, labels and tables |
| `web.database.Database` | a route argument that is a database connection. Changes are saved when the route returns, before the answer is sent. A route never commits |
| `web.guards.NoZeroByte` | every text input: `Annotated[str, NoZeroByte, ...]` |
| `web.reasons.with_reasons(conn, matches)` | the reason behind each match, and how many had none |
| `web/static/common.js` | `el`, `link`, `showDate`, `sourceLine`, `notice`, `getJson`, `postJson`, `ratingButtons`. Never put outside text in `innerHTML`, and use `link` for every outside address |

`web/app.py` refuses POST, PUT, PATCH and DELETE requests that do not come from the
app's own pages, on every route. A new route needs nothing extra, but a GET route
must never change data.

People and outside records, for phase 3:

```text
loaders.add_researcher.add_researcher(conn, name: str, department: str,
    source_url: str, fetched_at: datetime, profile_url: str | None = None,
    source_name: str = ...) -> int
  safe to run twice, returns the researcher id
loaders.openalex.find_candidates(conn, researcher_id: int, wide=False, refresh=False)
  wide=True looks for everyone at A&T with the same last name
loaders.openalex.fetch_author_papers(author_id: str, limit: int = 5) -> list[dict]
  title, year and url of a few papers, before a match is confirmed. Saves
  nothing in the database
loaders.nsf.find_candidates(conn, researcher_id: int, refresh=False)
  every A&T award with an investigator who has the same last name
```

Match decisions, for the review command and the review page (`loaders/matches.py`):

```text
list_matches(conn, researcher_id=None, status="suggested", system=None) -> list[dict]
  id, system, outside_id, outside_name, status, decided_by, evidence, score, researcher_id,
  researcher, department, url, source_name, fetched_at. In id order, never by
  score. status=None gives every status. papers_to_remove and grants_to_remove
  are what rejecting or undoing this one match would remove
list_progress(conn) -> list[dict]
  researcher_id, researcher, department, matches_decided, matches_total,
  papers_checked, papers_total, one row for every researcher
decide(conn, match_ids: list[int], status, by="person") -> Decision
  status: "confirmed", "rejected", or "suggested" to undo
  Decision: matches (id, system, outside_name, researcher_id, researcher),
  papers_removed, grants_removed. Changes nothing if any id is wrong
list_papers(conn, researcher_id, show_all=False) -> list[dict]
  id, year, title, linked, name_on_paper, school_on_paper, verdict, note, url,
  source_name, fetched_at, topics. Only unchecked papers, unless show_all
check_papers(conn, researcher_id, paper_ids: list[int], verdict, note=None) -> list[int]
  verdict: "correct" or "wrong". Returns the papers that are not linked afterwards
list_grants(conn, researcher_id) -> list[dict]
  id, award_number, title, funder, starts_on, ends_on, role, name_match_id, url
get_researcher(conn, researcher_id) -> dict
  id, name, department
```

`MatchError` means nothing was changed, such as for an unknown id. Its text can be
shown to the person. Two changes never run at once: the second waits until the
first one commits. Confirming links papers and grants that are already saved. New
ones still need the loader.

The loaders use three more: `suggest`, `link_papers` and `link_grants`. They save
what a source says and never decide.

Run `python -m db.create_tables` after pulling a change to the tables. It is safe to
run again.

A loader function takes `conn` and does not commit. The command line part opens
the connection, which commits at the end if nothing failed.

## Tests

`TEST_DATABASE_URL` in `.env` names the test database. Use `aggie_atlas_test_p2` to
`aggie_atlas_test_p6`, one for each phase. It is created on the first run. Use the
`db` fixture, or `saved_db` when the code opens its own connection. The internet
is blocked. Label made-up data FAKE.

## Name matching

`matching.scoring.score_name_match(person: Person, record: OutsideRecord)` returns a
`float` from 0 to 1. Nothing in the app uses it yet.
`python -m matching.evaluate` measures it. Results are in `docs/ML_PHASE3.md`.

- `Person`: `name: str`, `department: str`
- `OutsideRecord`: `system: str`, `name: str`, `evidence: dict` (above)

`matching.clear` accepts the matches that are clear, with `decide(..., by="rule")`. Run
`python -m matching.clear` to look and add `--save` to accept. A person decides the rest.
`name_matches.decided_by` is "person", "rule" or empty.
It reads the papers of the records it may accept, from saved copies or from OpenAlex.

## Search

`search.ranking.rank_researchers(conn, query: str, limit: int = 5)` returns a
`list[RankedResearcher]`, best first. Run `python -m search.index` after loading papers,
past grants or open grants. How it works and how good it is: `docs/ML_PHASE4.md`.

- `RankedResearcher`: `researcher_id: int`, `score: float`, `paper_ids` and
  `grant_ids: tuple[int, ...]`

## Parts Brandon writes

Each is a stub that raises `NotImplementedError`, with a skipped test. Nobody else
writes these, not even a simple version. Other code must say "not built yet" when
it catches that error, and never show made-up scores.

| Phase | File | Function | Returns |
|---|---|---|---|
| 5 | `grants/matching.py` | `match_grants(conn, researcher_id: int, open_opportunity_ids: Sequence[int], limit: int = 10)` | `list[GrantMatch]`, best first |

- `GrantMatch`: `opportunity_id: int`, `score: float`, `paper_ids` and
  `grant_ids: tuple[int, ...]`

The `paper_ids` and `grant_ids` are the records that made it fit. Claude's code
turns them into the reason shown on the page. Claude's code also removes closed
grants before calling `match_grants`.
