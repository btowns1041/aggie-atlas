# Aggie Atlas (working name)

Helps people at NC A&T find opportunities that fit them, using public data.
The first goal: a student types an interest and gets labs that fit, each with a
reason they can check.

**Status:** search works for 17 Computer Science professors, and is still being tested. See [the plan](docs/PLAN.md).

This is a student project, not an official NC A&T site.

## Run it on a Mac

You need [uv](https://docs.astral.sh/uv/) and Postgres 17 running locally.

```bash
uv venv --python 3.12
uv pip install -r requirements.txt
createdb aggie_atlas
cp .env.example .env
.venv/bin/python -m db.create_tables
.venv/bin/pytest
```

To search by meaning, and not only by words, install [Ollama](https://ollama.com) and run:

```bash
ollama pull all-minilm
.venv/bin/python -m search.index
```

Tests use their own database, named by `TEST_DATABASE_URL` in `.env`.

## Open the app

```bash
.venv/bin/uvicorn web.app:app
```

Then open http://127.0.0.1:8000. There is no sign-in, so keep it on this computer.

To decide which suggested matches are the right person, and to check their papers, open
http://127.0.0.1:8000/review/. No other page links to it, because it is only for the
people who run the project.
