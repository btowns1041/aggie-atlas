# Internship map

Lists companies by major and topic, and shows A&T labs that share a topic with
each one. A person opens every job page before it is added. Nothing here collects from job boards,
and being listed does not mean a company is hiring.

## Add 30 to 50 companies

1. Create any missing tables: `.venv/bin/python -m db.create_tables`
2. Find a career fair list you are allowed to open, such as one A&T career
   services shares. Read it yourself. Do not run a scraper on it, and do not copy
   the names or emails of recruiters.
3. Copy `internships/template.csv` to `~/AI_Projects/aggie-atlas/data/companies.csv`.
   That folder is not committed and survives when a phase folder is deleted.
4. Fill in one row for each company:

   | Column | What to type |
   |---|---|
   | `name` | the company's name |
   | `majors` | majors it asks for, with `;` between them. `All majors` if it takes everyone. Empty if its page does not say: never guess |
   | `topics` | what it works on, with `;` between them. May be empty |
   | `job_page_url` | the job or careers page on the company's own site |
   | `source_url` | the page where you found the company |
   | `last_checked_on` | the day you opened both links, such as `2027-01-31` |

   Open both links yourself. Leave a company out if it has no job page of its own.
   In Excel or Numbers, make the date column "Text" first, or it changes the dates.
   Save as CSV UTF-8.
5. Check the file without saving anything:

   ```bash
   .venv/bin/python -m internships.import_csv ~/AI_Projects/aggie-atlas/data/companies.csv --check
   ```

6. Fix what it lists, then run it again without `--check`.

Good rows are saved even when others are bad. Fix the bad ones and run the same
file again: rows already saved are not added twice. A row is skipped when the saved
entry has a later check date, so an old file cannot undo newer work. Deleting a row
from the file does not delete the company.

For one company, use "Add a company" on `/internships/` instead.

## Topics

A company links to a lab only when both have a topic with exactly the same name
(capital letters do not matter). Lab topics come from OpenAlex and can be worded
in ways you would not guess. The importer and the form suggest topics that contain
your words, or are contained in them. You choose. Nothing is picked for you.

A topic that matches nothing is still saved, and you can filter by it, but it leads
to no labs. After more professors are loaded, run the CSV again. For a company whose
row is skipped as older, open Edit and save it.

## Check them again

After 60 days an entry shows a warning. For each one:

1. Open the company's job page from the list.
2. If the link works, press "I checked the job page today" on the company's page.
3. If something changed, press Edit, fix it and set the date to today.

Going through the whole list before each career fair is a good habit.

## How it works

| File | Does |
|---|---|
| `validate.py` | the rules for one entry, used by both the CSV and the form |
| `csv_file.py` | reads the file and sorts rows into good and bad |
| `topics.py` | exact topic matches, and suggestions by plain text |
| `store.py` | all the SQL: saving, filters, labs that share a topic |
| `import_csv.py` | the import command and its report |
| `web/routes/internships.py` | the data the pages load and save |
| `web/static/internships/` | the list, company and form pages |

There is no score or ranking. Labs are in alphabetical order. The link is company,
topic, paper, professor, and each step can be opened and checked.
