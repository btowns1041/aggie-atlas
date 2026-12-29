# Phase 2: check by eye

Only a person fills this in. This file will be public, so write about records,
not private details.

## Steps

1. See the suggested matches with their evidence. Open each link.

   ```bash
   .venv/bin/python -m loaders.review list --researcher 1
   ```

2. Decide each one. Put the match number in place of ID. One professor can have
   more than one OpenAlex record. `undo` takes a decision back.

   ```bash
   .venv/bin/python -m loaders.review confirm ID
   .venv/bin/python -m loaders.review reject ID
   ```

3. Load the papers and grants of the confirmed matches.

   ```bash
   .venv/bin/python -m loaders.openalex papers
   .venv/bin/python -m loaders.nsf grants
   ```

4. Check each paper. One OpenAlex record can mix several people, so a confirmed
   record can still hold papers that are not theirs. Look at the school and topics.

   ```bash
   .venv/bin/python -m loaders.review papers 1
   .venv/bin/python -m loaders.review paper-correct 1 PAPER_ID
   .venv/bin/python -m loaders.review paper-wrong 1 PAPER_ID --note "why"
   ```

Researchers: 1 is Kaushik Roy, 2 is Xiaohong Yuan, 3 is Letu Qingge.

**Get the free OpenAlex key first** (https://openalex.org/settings/api, no payment
method) and put it in `.env` as `OPENALEX_API_KEY`. Without it only the newest 100
papers of each record load, and the loader warns about the rest.

## What was wrong

| Professor | Record | Wrong or missing | What happened |
|---|---|---|---|

## Known limits of the loaders

- NSF only: grants won while at A&T. Awards from another school are not searched.
- The OpenAlex search uses the full name. Add `--wide` to search the last name only.
- If OpenAlex or NSF later removes a record, the old copy stays here.
