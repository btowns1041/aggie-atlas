# Aggie Atlas (working name)

Helps people at NC A&T find opportunities that fit them, using public data.
The first goal: a student types an interest and gets labs that fit, each with a
reason they can check.

**Status:** loading data for the first 3 professors. There is no search yet. See [the plan](docs/PLAN.md).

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

Tests use their own database, named by `TEST_DATABASE_URL` in `.env`.
