# Data sources

Checked on 2026-12-29 with small live calls. Counts will change over time.
All three answered without a key.

## OpenAlex (papers)

Base: `https://api.openalex.org`. Docs: https://help.openalex.org/api/authentication/

- N.C. A&T is `I35777872`, ROR `https://ror.org/02aze4h65`, about 14,398 works.
- Authors: `/authors?filter=last_known_institutions.id:I35777872&per_page=100`
- Works by author: `/works?filter=authorships.author.id:<id>`
- Topics: `primary_topic` and `topics[]` on each work.
- Abstracts come as `abstract_inverted_index`, `{word: [positions]}`. Sort by
  position to rebuild the text.
- Allowance: $0.10 a day without a key, $1 with a free key. Per the docs, paging
  past the first page with a cursor needs a key, a list call costs $0.0001 and a
  search costs $0.001.
- License: CC0, per the docs.
- **Watch out:** an author's institution list is noisy, and one "author" can be
  several people merged. Check the `authorships` on each paper too.

## NSF Award Search (grants already won)

Base: `https://api.nsf.gov/services/v1/awards.json`.
Docs: https://resources.research.gov/common/webapi/awardapisearch-v1.htm

- School search works: `?awardeeName=%22North%20Carolina%20Agricultural%20%26%20Technical%20State%20University%22&rpp=100&offset=0`
  finds 533 awards.
- **Watch out:** use `&` (`%26`) in the name. Spelled with "and", it finds 0.
- Lead researcher: `?pdPIName=%22First%20Last%22`
- Active only: `ActiveAwards=true` (70 awards). Each record has `activeAwd`.
- Fields: `id, title, abstractText, startDate, expDate` (MM/DD/YYYY), `pdPIName`,
  `coPDPI[]`.
- Records include researcher emails. Do not store them.
- `printFields` is ignored: every field comes back, emails and phone numbers too.
  `loaders/nsf.py` drops them before saving anything.
- Awards from the 1960s and 70s can have no title, no investigator and letters in
  the number.
- 100 results a page works, and all 533 awards were collected that way.
- Not confirmed: rate limits, terms.

## Grants.gov (open grants, Phase 5)

Docs: https://www.grants.gov/api/api-guide

- List: `POST https://api.grants.gov/v1/api/search2` with
  `{"rows":25,"oppStatuses":"posted","eligibilities":"06"}`. Code 06 is public
  colleges. It found 448. Phase 5 found that this misses every open NSF grant,
  because NSF uses codes 25 and 99, so ask for `06|25|99`.
- Details: `POST https://api.grants.gov/v1/api/fetchOpportunity` with
  `{"opportunityId":<id>}`. Description and eligibility are only here.
- **Watch out:** the two calls write dates differently, and `awardCeiling` can be
  the word "none".
- Not confirmed: rate limits, terms, largest `rows`.

## N.C. A&T websites

`profiles.ncat.edu` refused automated reading (403). On `www.ncat.edu`, some
requests were refused and others worked. Do not scrape either site or work around
a block. Type in what is needed by hand, and link to it.

The university's [copyright notice](https://www.ncat.edu/dlarc/copyright-notice.php)
generally allows non-profit educational use, but not commercial use without
written permission. Ask the university before a public launch.
