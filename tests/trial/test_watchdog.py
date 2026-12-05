"""The supervisor bounds workers even when their event loop cannot cancel."""

import asyncio
import time
from pathlib import Path

import pytest

from tara_dungeon.trial.watchdog import supervised


def blocked(marker):
    # Simulate a synchronous transport blocking the event loop, not asyncio.sleep.
    async def request():
        time.sleep(2)
        Path(marker).write_text("late effect")

    asyncio.run(request())


def completed():
    return {"status": "finished"}


def failed():
    raise ValueError("synthetic transport failure")


def test_watchdog_stops_blocked_event_loop_and_prevents_late_effect(tmp_path):
    marker = tmp_path / "late"
    start = time.monotonic()
    with pytest.raises(TimeoutError, match="Infrastructure failure"):
        supervised(blocked, (str(marker),), seconds=0.4)
    assert time.monotonic() - start < 2
    time.sleep(2)
    assert not marker.exists()


def test_watchdog_returns_result_and_reports_worker_failure():
    assert supervised(completed, seconds=5) == {"status": "finished"}
    with pytest.raises(RuntimeError, match="synthetic transport failure"):
        supervised(failed, seconds=5)
