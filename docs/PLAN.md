# Plan

**Current phase: 2.** The code of phases 3 to 6 is being built at the same time, on
top of [the shared interfaces](INTERFACES.md). The Phase 1 interviews are still open.

Each phase is one chat and one worktree folder. Merge it to `main` before
starting the next, because a new folder only contains committed work. `.env` is
not committed, so copy it into each new folder.

Saved API responses are not committed either. Keep them in the main folder,
`~/AI_Projects/aggie-atlas/data/`, so they survive when a phase folder is deleted.

## Why this and not a faculty directory

A&T already has N.C. A&T Scholars (https://profiles.ncat.edu), with faculty
profiles and a tool that finds experts from pasted text. Do not copy it. This
project starts from the student: "I like drones and know Python, which labs fit,
and why?"

## Who does what

| Phase | Brandon | Claude |
|---|---|---|
| 1 | Interviews, department choice | Setup, database, test, CI, background research |
| 2 | Checks each record by eye | Ontology, tables, OpenAlex and NSF loaders |
| 3 | Typing in professors, labels | Department loading, labeling tool, name matching and measuring code |
| 4 | The search test: collecting and labeling real searches | Search ranking, AI model, measuring code, page, link graph, showing reasons, rating buttons |
| 5 | **Matching grants to people** | Grants.gov loader, deadlines, page |
| 6 | Company choices from career fair lists | Tables, entry form, page |

## Keeping it free

- Postgres runs on this Mac. Code and tests use a public GitHub repo with Actions.
- OpenAlex: free key, $1 of use a day. Do not buy credit. Save every response.
- Search starts with Postgres. If embeddings are tried, use a small open model
  on this Mac.
- Reasons are built from real papers and grants with normal code, no paid AI API.
- Students test in person on a laptop, so no hosting is needed.

## Phase 1: setup and problem check

Both halves run side by side.

Setup:

- [x] Python environment and a Postgres database on this Mac
- [x] `db/connection.py`, adapted from Brother Eye
- [x] One passing test that connects to the database
- [x] Public GitHub repo, with the same test passing in Actions

Problem check, written in `docs/problem-notes.md`:

- [ ] Spend 20 minutes on A&T Scholars. Write down what it does well and badly.
- [ ] Ask 3 students how they would find a lab. Write down the interests they
      would type in, and ask if they would test the app later.
- [ ] Ask 1 professor how students find them. If they are slow to reply over
      winter break, go on without them and add the answer later.
- [ ] Ask around A&T whether anybody already uses the name Aggie Atlas. (One web
      search on 2026-12-29 found nothing by that exact name. Texas A&M has an
      "Aggie Map".)
- [x] Pick one department to start with: Computer Science.

**Done when:** the test passes on GitHub, the notes say what students struggle
with, and a department is picked. If students do not struggle, change the plan
before Phase 2.

## Phase 2: three professors

Start with 3 on purpose. Wrong matches are easy to see at that size.

- [x] Write `ontology.yaml` and the tables, with a test that they agree
- [x] Enter 3 professors, with source links (read from the department page)
- [x] Build the OpenAlex and NSF loaders and the review tool
- [x] Fetch suggested matches: 13 OpenAlex records and 25 NSF awards
- [ ] Confirm or reject each match by hand, following [the check sheet](phase2-check.md)
- [ ] Load their OpenAlex papers and check each by eye
- [ ] Load their NSF grants and check each by eye
- [ ] Write down every wrong or missing record found

**Done when:** every record was checked by eye and the errors are written down.

### Data sources

| Source | Gives | Check first |
|---|---|---|
| OpenAlex | Papers, authors, topics | Free API key. Look up A&T's institution ID, do not guess it |
| NSF Award Search | Grants by school and lead researcher | Read the [API documentation](https://resources.research.gov/common/webapi/awardapisearch-v1.htm). Confirm that it can search by school |
| Department web page | Who works there now | Site terms. One department can be typed in by hand |

### Draft tables

This was the first draft. The real tables are in `db/schema.sql` and explained in
[INTERFACES.md](INTERFACES.md).

| Table | Main columns |
|---|---|
| sources | url, name, license, fetched_at |
| researchers | name, department, profile_url, takes_undergrads (yes, no, unknown), source_id |
| papers | openalex_id (unique), title, year, abstract, source_id |
| grants | award_number (unique), title, abstract, funder, starts_on, ends_on, source_id |
| topics | name (unique) |
| researcher_papers | researcher_id, paper_id |
| researcher_grants | researcher_id, grant_id, role |
| paper_topics | paper_id, topic_id |
| name_matches | researcher_id, outside_system (openalex, nsf), outside_id, outside_name, score, status (suggested, confirmed, rejected) |

- `grants` holds awards already won. Open grants get their own `opportunities`
  table in Phase 5.
- `grant_topics` is left out until there is a way to fill it. OpenAlex topics
  will not come attached to NSF grants. Until then, search the grant text.
- Labs are left out at first. A professor stands in for their lab until there is
  a reliable list of labs.

## Phase 3: whole department and name matching

- [x] Load the whole department
- [x] Name matching: is this "J. Smith" our Dr. Smith?
- [x] Hand-label about 200 pairs (139 done). Include hard ones, such as shared last names
      and initials, because random pairs make the score look too good
- [x] Set some pairs aside, and never use them for tuning

**Done when:** precision and recall on the set-aside pairs are written down. They
are in `docs/ML_PHASE3.md`.

## Phase 4: search and student test

- [ ] First, build the search test: about 20 real student interests, with good
      answers labeled before any search code exists
- [x] Postgres full-text search as the baseline. Add embeddings only if they beat
      it on the same test. They tied, and are used anyway. `docs/ML_PHASE4.md` says why
- [ ] A reason with every result, built from real papers and grants
- [ ] Simple search page, then the link graph
- [ ] Test with about 10 students and 2 professors. They mark each result good
      or bad

**Done when:** a student types an interest and gets five good labs, each with a
reason, and the share of results marked good is measured and written down.

## Phase 5: grant finder

- [x] Load open federal grants from Grants.gov into `opportunities` (check its
      current API)
- [x] Match them to researchers, with a reason and the deadline. Results are in
      `docs/ML_PHASE5.md`
- [x] Hide grants that have closed
- [ ] Have at least 2 professors rate their matches

**Done when:** 2 professors have rated their matches.

## Phase 6: internship map

Last, because postings expire and many job sites do not allow scraping.

- [ ] Enter 30 to 50 companies by hand from career fair lists
- [ ] Store majors, topics and a link to the company's own job page
- [ ] Show the date each entry was last checked
- [ ] Connect companies to labs that share a topic

**Done when:** each company has a job page link and a last checked date.

## Later

- Campus operations dashboard: a demo with clearly labelled fake data, then ask
  Facilities for repair records with names removed
- "Everything that flies" stays an idea for Brother Eye

## Numbers to collect for the resume

Fill these in only with measured results: researchers, grants and companies
connected; name matching precision and recall; students who used it; share of
matches rated useful.
