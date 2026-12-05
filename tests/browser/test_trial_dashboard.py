"""Read-only trial monitor renders actual journals in Chromium."""

import threading
import json
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from tara_dungeon.trial.dashboard import make_server
from tests.trial.test_recovery_dashboard import interrupted_source
from tests.trial.test_monitor import monitor_fixture

pytestmark = pytest.mark.browser


def test_trial_dashboard_shows_episode_location_and_memory(tmp_path):
    runner, _ = interrupted_source(tmp_path)
    server = make_server(runner.root, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    directory = Path("artifacts/browser/trial-dashboard")
    directory.mkdir(parents=True, exist_ok=True)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 1000})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            expect(page.locator("#status")).to_have_text("Stopped: interrupted")
            expect(page.locator("#map .current")).to_have_text("B1")
            expect(page.locator("#episodes tr")).to_have_count(1)
            expect(page.locator("#cards")).to_contain_text("1 / 3")
            expect(page.locator("#memory")).to_have_text("unfinished notes")
            page.screenshot(path=str(directory / "desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=str(directory / "mobile.png"), full_page=True)
            assert errors == []
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_memory_scroll_reasoning_selection_and_safe_text_on_desktop_and_mobile(tmp_path):
    path, memory, reasoning = monitor_fixture(tmp_path)
    server = make_server(tmp_path, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    directory = Path("artifacts/browser/trial-dashboard")
    directory.mkdir(parents=True, exist_ok=True)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1280, "height": 1100})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            notes = json.loads(memory)["notes"]
            readable = "\n\n".join(f"{n['id']}\n{n['text']}" for n in notes)
            expect(page.locator("#memory")).to_have_text(readable)
            assert page.locator("#memory").evaluate(
                "node => node.scrollHeight > node.clientHeight && node.clientHeight <= 300"
            )
            page.locator("#memory").evaluate("node => {node.scrollTop=400}")
            position = page.locator("#memory").evaluate("node => node.scrollTop")
            page.evaluate("refresh()")
            assert page.locator("#memory").evaluate("node => node.scrollTop") == position
            page.locator("#memory-format").select_option("raw")
            expect(page.locator("#memory")).to_have_text(memory)
            page.locator("#memory-format").select_option("notes")
            expect(page.locator("#reasoning")).to_contain_text("No reasoning text was returned")
            page.locator("#reasoning-response").select_option("1")
            expect(page.locator("#reasoning")).to_have_text(reasoning)
            expect(page.locator("#reasoning-meta")).to_contain_text("Request 3 is in progress")
            assert page.locator("#reasoning").evaluate(
                "node => node.scrollHeight > node.clientHeight"
            )
            assert page.evaluate("window.injected === undefined")
            assert page.locator("#memory img, #reasoning script").count() == 0
            # A new completed response must not switch a manually selected earlier one.
            with path.open("a") as stream:
                stream.write(
                    json.dumps({"kind": "model_response_received", "request_id": 3, "messages": []})
                    + "\n"
                )
            page.evaluate("refresh()")
            expect(page.locator("#reasoning-response")).to_have_value("1")
            expect(page.locator("#reasoning")).to_have_text(reasoning)
            page.screenshot(path=str(directory / "memory-reasoning-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=str(directory / "memory-reasoning-mobile.png"), full_page=True)
            assert errors == []
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
