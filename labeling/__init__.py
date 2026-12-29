"""Everything around name matching except the matching itself."""

from pathlib import Path

FILES = Path(__file__).resolve().parent / "files"
PAIRS_FILE = FILES / "pairs.jsonl"
LABELS_FILE = FILES / "labels.csv"
