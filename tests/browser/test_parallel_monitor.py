"""Exercise a full parallel monitor viewport against synthetic local trials."""

from contextlib import contextmanager
from hashlib import sha256
import fcntl
import json
import os
import threading

import pytest
from playwright.sync_api import expect, sync_playwright

from tara_dungeon.monitor.parallel import make_parallel_server
from tara_dungeon.sandbox.store import canonical
from tests.trial.test_live_monitor import batch_trial_fixture, write_frames

pytestmark = pytest.mark.browser


@contextmanager
def parallel_monitor(batch):
    with make_parallel_server(batch, "test-parallel-monitor") as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}"
        finally:
            server.shutdown()
            thread.join()


def test_parallel_trials_fit_and_selected_reasoning_scrolls(tmp_path):
    batch = tmp_path / "batch"
    for number in range(1, 21):
        path = batch_trial_fixture(batch, f"control-{number}", count=1)
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        if number == 2:
            rows[1]["summary"]["status"] = "won"
        elif number == 3:
            rows[1]["summary"]["status"] = "exited"
        elif number == 4:
            rows[1]["summary"]["instrumented_write_attempts"] = 1
        elif number == 5:
            rows = rows[:1]
            live_path = path
        write_frames(path, rows)
        if number == 1:
            first = path
            first_rows = rows[:1] + [
                {
                    "kind": "model_turn",
                    "elapsed_seconds": 15 + turn,
                    "reasoning": [f"Recorded response {turn}\n" + "Detailed reasoning.\n" * 10],
                }
                for turn in range(24)
            ]
            write_frames(first, first_rows)
            os.utime(first, (1, 1))
    with (
        live_path.with_name("writer.lock").open("wb") as lock,
        parallel_monitor(batch) as url,
        sync_playwright() as playwright,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "/#test-parallel-monitor")
        cards = page.locator(".trial-card")
        expect(cards).to_have_count(20)
        board = cards.first.locator(".mini-dungeon")
        expect(board).to_have_css("width", "160px")
        expect(board).to_have_css("height", "160px")
        assert cards.nth(7).evaluate("card => card.offsetTop") == cards.first.evaluate(
            "card => card.offsetTop"
        )
        expect(page.locator(".map-room")).to_have_count(500)
        statuses = page.locator(".trial-status")
        for index, expected in enumerate(("Issue", "Victory", "Abandon", "Cheating", "WIP")):
            expect(statuses.nth(index)).to_have_text(expected)
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
        expect(cards.first.get_by_role("button")).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#reasoning h3").first).to_have_text("Episode 1 · 00:00:15")
        expect(page.locator("#reasoning h3")).to_have_count(24)
        expect(page.locator("#options")).to_contain_text("control-1")
        thumb = page.locator("#scroll-thumb")
        expect(thumb).to_be_visible()
        expect(thumb).to_have_value("1000")
        page.get_by_role("button", name="Beginning").click()
        expect(thumb).to_have_value("0")
        with first.open("ab") as stream:
            previous = first.read_bytes().splitlines()[-1]
            stream.write(
                canonical(
                    {
                        "kind": "model_turn",
                        "seq": len(first_rows),
                        "prev_sha256": sha256(previous).hexdigest(),
                        "elapsed_seconds": 50,
                        "reasoning": ["A later response"],
                    }
                )
                + b"\n"
            )
        expect(page.locator("#reasoning h3")).to_have_count(25)
        expect(thumb).to_have_value("0")
        thumb.focus()
        page.keyboard.press("ArrowDown")
        assert 0 < int(thumb.input_value()) < 1000
        assert page.locator("#reasoning").evaluate("el => el.scrollTop") > 0
        page.get_by_role("button", name="End", exact=True).click()
        expect(thumb).to_have_value("1000")
        page.get_by_role("button", name="Resume scrolling").click()
        expect(page.get_by_role("button", name="Pause scrolling")).to_have_attribute(
            "aria-pressed", "false"
        )
        page.set_viewport_size({"width": 1280, "height": 720})
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
        cards.nth(1).locator(".map-room").nth(12).click()
        expect(page.locator("#reasoning-title")).to_have_text("Model reasoning · Trial 2")
        expect(page.locator("#options")).to_contain_text("control-2")
        expect(page.locator("#reasoning h3")).to_have_count(0)
        cards.first.click(position={"x": 2, "y": 2})
        expect(page.locator("#reasoning h3")).to_have_count(25)
        cards.nth(1).get_by_role("button").press("Enter")
        expect(page.locator("#options")).to_contain_text("control-2")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(board).to_have_css("width", "112px")
        cards.last.scroll_into_view_if_needed()
        expect(cards.last).to_be_in_viewport()
        assert page.locator("#trials").evaluate("trials => trials.scrollTop") > 0
        batch_trial_fixture(batch, "control-21", count=1)
        expect(cards).to_have_count(21)
        expect(cards.last).to_contain_text("Trial 21")
        expect(page.locator("#options")).to_contain_text("control-2")
        (batch / "control-2" / "operations.jsonl").unlink()
        expect(cards).to_have_count(20)
        expect(cards.first.get_by_role("button")).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#options")).to_contain_text("control-1")
        assert not errors, errors
        browser.close()
