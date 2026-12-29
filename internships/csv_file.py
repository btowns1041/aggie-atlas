"""Read a CSV of companies and sort its rows into good and bad."""

import csv
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from internships.validate import FIELDS, CompanyEntry, parse_entry


class BadFile(Exception):
    """The file cannot be read as a company CSV at all."""


@dataclass
class ReadResult:
    good: list[tuple[int, CompanyEntry]] = field(default_factory=list)
    bad: list[tuple[int, str, list[str]]] = field(default_factory=list)


def read_companies(lines: Iterable[str], today: date) -> ReadResult:
    """Check every row. Numbers are the line in the file where the row ends."""
    reader = csv.DictReader(lines, strict=True)
    result = ReadResult()
    seen: dict[str, int] = {}
    try:
        header = [(name or "").strip() for name in reader.fieldnames or []]
        if sorted(header) != sorted(FIELDS):
            raise BadFile(
                "The first line must have exactly these columns: " + ", ".join(FIELDS)
            )
        reader.fieldnames = header
        for row in reader:
            extra = row.pop(None, None)
            if not extra and not any((value or "").strip() for value in row.values()):
                continue
            line = reader.line_num
            entry, problems = parse_entry(row, today)
            if extra:
                problems = [
                    "too many columns. Put quotes around any value with a comma in it"
                ]
            elif None in row.values():
                problems = ["too few columns"]
            elif entry and entry.name.casefold() in seen:
                problems = [
                    f"same company as line {seen[entry.name.casefold()]}"
                ]
            if problems or entry is None:
                result.bad.append((line, row.get("name") or "", problems))
            else:
                seen[entry.name.casefold()] = line
                result.good.append((line, entry))
    except csv.Error as error:
        raise BadFile(f"Line {reader.line_num}: {error}") from error
    except UnicodeDecodeError as error:
        raise BadFile("The file is not UTF-8. Save it as 'CSV UTF-8'.") from error
    return result
