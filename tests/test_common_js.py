"""Runs tests/common.test.mjs, the tests for the code every page shares."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from web.app import STATIC_DIR

TESTS = Path(__file__).with_name("common.test.mjs")


# Far behind and far ahead of UTC, where a date is most likely to slip a day.
@pytest.mark.parametrize("time_zone", ["Pacific/Honolulu", "Pacific/Kiritimati"])
def test_shared_page_code(time_zone):
    node = shutil.which("node")
    if node is None:
        # GitHub's machines have Node. There, a missing one must not go unnoticed.
        assert not os.getenv("CI"), "Node is needed to test the page code"
        pytest.skip("Node is not installed")
    run = subprocess.run(
        [node, "--test", str(TESTS)], capture_output=True, text=True, timeout=60,
        env={**os.environ, "TZ": time_zone},
    )
    assert run.returncode == 0, run.stdout + run.stderr


def test_our_scripts_never_build_html_from_text():
    scripts = list(STATIC_DIR.rglob("*.js"))
    assert scripts
    for script in scripts:
        text = script.read_text()
        assert not any(word in text for word in ("innerHTML", "insertAdjacentHTML", "outerHTML")), (
            script.name
        )
