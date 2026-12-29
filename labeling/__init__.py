"""Everything around name matching except the matching itself."""

from pathlib import Path

from loaders.fetch import data_dir

DEPARTMENT_TEMPLATE = Path(__file__).resolve().parent / "files" / "department_template.csv"


def pairs_file() -> Path:
    """In the shared data folder, so it outlives a phase's worktree."""
    return data_dir() / "labeling" / "pairs.jsonl"
