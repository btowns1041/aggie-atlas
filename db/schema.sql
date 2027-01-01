-- Every table in Aggie Atlas, for all phases. Names match ontology/ontology.yaml.
-- Run with:  python -m db.create_tables
--
-- Safe to run again: it adds what is missing and leaves existing tables and
-- data alone. It does not change a table that already exists.
--
-- "source_id" says where a fact came from: a web address and when we read it.

CREATE TABLE IF NOT EXISTS sources (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    url        text NOT NULL UNIQUE CHECK (url ~ '^https?://'),
    name       text NOT NULL,
    license    text,  -- empty when the site does not state one
    fetched_at timestamptz NOT NULL
);

-- People at A&T

CREATE TABLE IF NOT EXISTS researchers (
    id               integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name             text NOT NULL,
    department       text NOT NULL,
    profile_url      text CHECK (profile_url ~ '^https?://'),
    takes_undergrads text NOT NULL DEFAULT 'unknown'
                     CHECK (takes_undergrads IN ('yes', 'no', 'unknown')),
    -- Where the professor confirmed it. Without this, the answer stays unknown.
    takes_undergrads_source_id integer REFERENCES sources (id),
    source_id        integer NOT NULL REFERENCES sources (id),
    UNIQUE (name, department),
    CHECK (takes_undergrads = 'unknown' OR takes_undergrads_source_id IS NOT NULL)
);

-- "Is this outside record our professor?" Code may only suggest. A person
-- confirms or rejects. Hidden from the ontology, because a guess is not a fact.
--   openalex: outside_id is an author ID such as A123, one row per author record
--   nsf:      outside_id is an award number, one row per award, because NSF
--             gives no ID for co-leaders
CREATE TABLE IF NOT EXISTS name_matches (
    id             integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    researcher_id  integer NOT NULL REFERENCES researchers (id) ON DELETE CASCADE,
    outside_system text NOT NULL CHECK (outside_system IN ('openalex', 'nsf')),
    outside_id     text NOT NULL,
    outside_name   text NOT NULL,
    evidence       jsonb NOT NULL DEFAULT '{}',  -- shape: docs/INTERFACES.md
    score          double precision CHECK (score BETWEEN 0 AND 1),  -- Phase 3
    status         text NOT NULL DEFAULT 'suggested'
                   CHECK (status IN ('suggested', 'confirmed', 'rejected')),
    decided_at     timestamptz,
    source_id      integer NOT NULL REFERENCES sources (id),
    UNIQUE (researcher_id, outside_system, outside_id),
    CHECK ((status = 'suggested') = (decided_at IS NULL))
);
-- Who decided: a person, or the rule in matching/clear.py. Empty when nobody has, and
-- for what people decided before this column existed. An undo by a person stays
-- "person", so that the rule does not accept the match again.
ALTER TABLE name_matches ADD COLUMN IF NOT EXISTS
    decided_by text CHECK (decided_by IN ('person', 'rule'));

-- One OpenAlex author cannot be confirmed as two different professors.
CREATE UNIQUE INDEX IF NOT EXISTS name_matches_one_openalex_owner_idx
    ON name_matches (outside_id)
    WHERE outside_system = 'openalex' AND status = 'confirmed';

-- Phase 3: Brandon's hand labels, used to measure name matching.
CREATE TABLE IF NOT EXISTS match_labels (
    id            integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name_match_id integer NOT NULL UNIQUE REFERENCES name_matches (id) ON DELETE CASCADE,
    label         text NOT NULL CHECK (label IN ('same', 'different', 'unsure')),
    labeled_by    text NOT NULL CHECK (labeled_by <> ''),
    -- Pairs set aside for the final measurement, never used for tuning.
    set_aside     boolean NOT NULL DEFAULT false,
    labeled_at    timestamptz NOT NULL DEFAULT now()
);

-- Papers and topics

CREATE TABLE IF NOT EXISTS papers (
    id          integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    openalex_id text NOT NULL UNIQUE,  -- such as W123
    title       text NOT NULL,
    year        integer,
    abstract    text,
    source_id   integer NOT NULL REFERENCES sources (id)
);

CREATE TABLE IF NOT EXISTS topics (
    id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS paper_topics (
    id       integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    paper_id integer NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    topic_id integer NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    score    double precision,  -- how sure OpenAlex is
    UNIQUE (paper_id, topic_id)
);
CREATE INDEX IF NOT EXISTS paper_topics_topic_id_idx ON paper_topics (topic_id);

-- Which outside record lists which paper. This stays after a match is rejected,
-- so two records can support one paper and a decision can be changed later.
-- Hidden from the ontology, because the match may be a guess.
CREATE TABLE IF NOT EXISTS match_papers (
    id              integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name_match_id   integer NOT NULL REFERENCES name_matches (id) ON DELETE CASCADE,
    paper_id        integer NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    name_on_paper   text,  -- evidence for checking the paper by eye
    school_on_paper text,
    UNIQUE (name_match_id, paper_id)
);
CREATE INDEX IF NOT EXISTS match_papers_paper_id_idx ON match_papers (paper_id);

-- Holds only links made through a confirmed match and not marked wrong, so a
-- page can show every row here. loaders/matches.py works these rows out from
-- match_papers, name_matches and paper_checks. Nothing else should write them.
CREATE TABLE IF NOT EXISTS researcher_papers (
    id             integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    researcher_id  integer NOT NULL REFERENCES researchers (id) ON DELETE CASCADE,
    paper_id       integer NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    name_match_id  integer NOT NULL REFERENCES name_matches (id) ON DELETE CASCADE,
    name_on_paper  text,  -- evidence for checking the paper by eye
    school_on_paper text,
    UNIQUE (researcher_id, paper_id)
);
CREATE INDEX IF NOT EXISTS researcher_papers_paper_id_idx ON researcher_papers (paper_id);

-- For a database made before match_papers: copy the links it already has.
INSERT INTO match_papers (name_match_id, paper_id, name_on_paper, school_on_paper)
SELECT name_match_id, paper_id, name_on_paper, school_on_paper FROM researcher_papers
ON CONFLICT (name_match_id, paper_id) DO NOTHING;

-- A person's check of one paper. OpenAlex can merge several people into one
-- author, so a confirmed author can still have papers that are not theirs.
-- "wrong" removes the row from researcher_papers and keeps it from coming back.
CREATE TABLE IF NOT EXISTS paper_checks (
    id            integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    researcher_id integer NOT NULL REFERENCES researchers (id) ON DELETE CASCADE,
    paper_id      integer NOT NULL REFERENCES papers (id) ON DELETE CASCADE,
    verdict       text NOT NULL CHECK (verdict IN ('correct', 'wrong')),
    note          text,
    checked_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (researcher_id, paper_id)
);

-- Grants already won

CREATE TABLE IF NOT EXISTS grants (
    id           integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    award_number text NOT NULL UNIQUE,
    title        text NOT NULL,
    abstract     text,
    funder       text NOT NULL,
    starts_on    date,
    ends_on      date,
    source_id    integer NOT NULL REFERENCES sources (id)
);

CREATE TABLE IF NOT EXISTS researcher_grants (
    id            integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    researcher_id integer NOT NULL REFERENCES researchers (id) ON DELETE CASCADE,
    grant_id      integer NOT NULL REFERENCES grants (id) ON DELETE CASCADE,
    name_match_id integer NOT NULL REFERENCES name_matches (id) ON DELETE CASCADE,
    role          text NOT NULL CHECK (role IN ('lead', 'co-lead')),
    UNIQUE (researcher_id, grant_id)
);
CREATE INDEX IF NOT EXISTS researcher_grants_grant_id_idx ON researcher_grants (grant_id);

-- Phase 5: open grants that people can still apply for

CREATE TABLE IF NOT EXISTS opportunities (
    id                 integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    grants_gov_id      text NOT NULL UNIQUE,
    opportunity_number text NOT NULL,
    title              text NOT NULL,
    agency             text NOT NULL,
    description        text,
    eligibility        text,
    opens_on           date,
    closes_on          date,  -- empty when Grants.gov gives no deadline
    award_floor        bigint CHECK (award_floor >= 0),
    award_ceiling      bigint CHECK (award_ceiling >= 0),
    -- False once Grants.gov drops it, even before the deadline.
    still_listed       boolean NOT NULL DEFAULT true,
    source_id          integer NOT NULL REFERENCES sources (id)
);
CREATE INDEX IF NOT EXISTS opportunities_closes_on_idx ON opportunities (closes_on);

-- Phase 6: companies, typed in by hand

CREATE TABLE IF NOT EXISTS companies (
    id              integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name            text NOT NULL UNIQUE,
    job_page_url    text NOT NULL CHECK (job_page_url ~ '^https?://'),
    description     text,
    last_checked_on date NOT NULL,
    source_id       integer NOT NULL REFERENCES sources (id)
);

CREATE TABLE IF NOT EXISTS majors (
    id   integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS company_topics (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id integer NOT NULL REFERENCES companies (id) ON DELETE CASCADE,
    topic_id   integer NOT NULL REFERENCES topics (id) ON DELETE CASCADE,
    UNIQUE (company_id, topic_id)
);
CREATE INDEX IF NOT EXISTS company_topics_topic_id_idx ON company_topics (topic_id);

CREATE TABLE IF NOT EXISTS company_majors (
    id         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id integer NOT NULL REFERENCES companies (id) ON DELETE CASCADE,
    major_id   integer NOT NULL REFERENCES majors (id) ON DELETE CASCADE,
    UNIQUE (company_id, major_id)
);
CREATE INDEX IF NOT EXISTS company_majors_major_id_idx ON company_majors (major_id);

-- Phases 4 to 6: a tester marks one result good or bad. Never store who the
-- tester is: no name, no email, no student record. Hidden from the ontology.
CREATE TABLE IF NOT EXISTS result_ratings (
    id          integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tester_type text NOT NULL CHECK (tester_type IN ('student', 'professor')),
    query       text NOT NULL CHECK (length(query) BETWEEN 1 AND 500),
    result_type text NOT NULL CHECK (result_type IN ('Researcher', 'Opportunity', 'Company')),
    result_id   integer NOT NULL,
    rating      text NOT NULL CHECK (rating IN ('good', 'bad')),
    rated_at    timestamptz NOT NULL DEFAULT now()
);

-- Numbers that stand for the meaning of a paper or grant, for the search. Made by
-- search/index.py from the text itself, so they can be deleted and made again.

CREATE TABLE IF NOT EXISTS text_vectors (
    id       integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    text_key text NOT NULL UNIQUE,  -- a hash of the model name and the text
    vector   real[] NOT NULL
);
