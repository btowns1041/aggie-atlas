"""Do the papers in one OpenAlex record belong together?

OpenAlex sometimes puts several people with one name into one record. The name cannot
show that, and neither can the subjects, because many professors work on several.

So this starts from the papers that name A&T as the author's school. A paper is linked
when it shares a co-author or a narrow subject with a linked paper, and so on until
nothing new links up. Papers left over may be somebody else's. They may also be the
professor's own from an earlier job, so this only sends a record to a person.
"""

from collections.abc import Sequence


def unlinked_share(author_id: str, school_id: str, papers: Sequence[dict]) -> float:
    """The share of papers, 0 to 1, with no link to the author's papers at the school.

    1.0 when no paper names the school, because then nothing can be linked.
    """
    linked_by: set[str] = set()
    waiting = []
    for paper in papers:
        marks, at_school = _read_paper(author_id, school_id, paper)
        if at_school:
            linked_by |= marks
        else:
            waiting.append(marks)
    if not papers:
        return 1.0
    found = True
    while found:
        still_waiting = []
        for marks in waiting:
            if marks & linked_by:
                linked_by |= marks
            else:
                still_waiting.append(marks)
        found = len(still_waiting) < len(waiting)
        waiting = still_waiting
    return len(waiting) / len(papers)


def _read_paper(author_id: str, school_id: str, paper: dict) -> tuple[set[str], bool]:
    """The co-authors and narrow subject of a paper, and if it names the school."""
    marks, at_school = set(), False
    for authorship in paper.get("authorships") or []:
        person = _short((authorship.get("author") or {}).get("id"))
        if person == author_id:
            schools = authorship.get("institutions") or []
            at_school = at_school or any(_short(s.get("id")) == school_id for s in schools)
        elif person:
            marks.add(person)
    subfield = ((paper.get("primary_topic") or {}).get("subfield") or {}).get("id")
    if subfield:
        marks.add(subfield)
    return marks, at_school


def _short(address: str | None) -> str:
    return (address or "").rsplit("/", 1)[-1]
