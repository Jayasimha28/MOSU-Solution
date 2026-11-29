"""Tests for 01-python-agent-basics/tools.py. No LLM needed: thresholds are plain Python."""

import sys
from pathlib import Path

import pytest

# The module folder starts with a digit, so it can't be a package; add it to the path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01-python-agent-basics"))

from tools import ALL_TOOLS, assess_cpu, assess_disk, assess_memory


# --- CPU: 5-min load per core --------------------------------------------------
@pytest.mark.parametrize(
    ("load5", "cores", "expected"),
    [
        (1.4, 12, "ok"),  # today's laptop: ~0.12 per core
        (9.6, 12, "ok"),  # exactly 0.8 per core is still ok
        (10.0, 12, "warning"),  # 0.83 per core
        (15.0, 12, "critical"),  # 1.25 per core
        (1.0, 12, "ok"),  # the same load of 1.0 is nothing on 12 cores...
        (1.0, 1, "warning"),  # ...but busy on 1 core
        (1.3, 1, "critical"),
    ],
)
def test_assess_cpu(load5, cores, expected):
    assert assess_cpu(load5, cores)[0] == expected


# --- Memory: available RAM first, swap only matters when RAM is low --------------
@pytest.mark.parametrize(
    ("ram_available_gb", "swap_used_percent", "expected"),
    [
        (11.5, 29.0, "ok"),  # today's laptop: the false swap alarm must NOT fire
        (11.5, 90.0, "ok"),  # lots of swap but plenty of RAM: still harmless
        (3.0, 60.0, "warning"),  # swap heavy AND RAM getting low
        (3.0, 40.0, "ok"),
        (1.5, 0.0, "warning"),
        (0.5, 0.0, "critical"),
    ],
)
def test_assess_memory(ram_available_gb, swap_used_percent, expected):
    assert assess_memory(ram_available_gb, swap_used_percent)[0] == expected


# --- Disk: used percent ------------------------------------------------------------
@pytest.mark.parametrize(
    ("used_percent", "expected"),
    [(75.0, "ok"), (84.9, "ok"), (85.0, "warning"), (94.9, "warning"), (95.0, "critical")],
)
def test_assess_disk(used_percent, expected):
    assert assess_disk(used_percent)[0] == expected


def test_every_verdict_has_a_reason():
    for status, reason in (assess_cpu(1.0, 12), assess_memory(10.0, 0.0), assess_disk(50.0)):
        assert status in {"ok", "warning", "critical"}
        assert reason


# --- Real tools against this machine (smoke test, read-only) -----------------------
@pytest.mark.parametrize("tool", ALL_TOOLS, ids=lambda t: t.name)
def test_real_tool_returns_status_and_reason(tool):
    result = tool.invoke({})
    assert result["status"] in {"ok", "warning", "critical"}
    assert result["reason"]
