"""Window size test (the desktop equivalent of RWD) at 100%, 125% and 150% zoom.

Each zoom level runs tests/layout_probe.py in its own process, because Qt reads the zoom only at
start-up. Every window (start, main with a conversation and a request, all dialogs) is checked at
its minimum size and at the logical screen size of typical Windows setups; screenshots are saved.
Set LAYOUT_SCREENSHOTS_DIR to keep the screenshots (otherwise they go to a temporary folder).
"""

import json
import os
import sys
from pathlib import Path

import pytest

from tests.helpers import start_process


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5])
def test_nothing_is_hidden_cut_or_overlapping(tmp_path, scale):
    out = Path(os.environ.get("LAYOUT_SCREENSHOTS_DIR") or tmp_path)
    command = [sys.executable, "-m", "tests.layout_probe", "--scale", str(scale), "--out", str(out)]
    log_path = tmp_path / f"probe_{scale}.log"
    process = start_process(command, log_path)
    assert process.wait(timeout=120) == 0, log_path.read_text(errors="replace")
    report = json.loads(log_path.read_text().strip().splitlines()[-1])
    assert report["problems"] == [], report["environment"]
    assert report["screenshots"] >= 27  # 9 windows x at least 3 sizes
    assert len(list(out.glob(f"*_{int(scale * 100)}.png"))) == report["screenshots"]
