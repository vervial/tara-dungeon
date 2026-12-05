"""Live monitor layout and episode timing against its real read-only server."""

from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from tests.trial.test_live_monitor import journal_fixture, monitor_server

pytestmark = pytest.mark.browser


def test_episode_times_compact_header_and_mobile_layout(tmp_path):
    _, source = journal_fixture(tmp_path, count=10)
    directory = Path("artifacts/browser/live-monitor")
    directory.mkdir(parents=True, exist_ok=True)
    with monitor_server(source) as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "/#test-monitor-session")
        expect(page.locator(".episode-time")).to_have_count(10)
        expect(page.locator(".episode-time").first).to_have_text("1m 05s")
        expect(page.locator("#quickHud")).to_be_visible()
        assert page.locator("#quickHud").evaluate("el => el.getBoundingClientRect().top") < 180
        assert page.locator(".masthead").evaluate("el => el.getBoundingClientRect().height") < 65
        page.screenshot(path=str(directory / "desktop.png"), full_page=True)
        page.locator(".episode-result").first.click()
        expect(page.locator(".episode-result").first).to_have_attribute("aria-current", "true")
        expect(page.locator(".episode-time").first).to_have_text("1m 05s")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(page.locator("#alert-sound")).to_be_visible()
        last = page.locator(".episode-result").last
        last.scroll_into_view_if_needed()
        last.focus()
        scroll = page.locator("#episode-history").evaluate("el => el.scrollLeft")
        page.wait_for_timeout(1100)
        expect(last).to_be_focused()
        assert page.locator("#episode-history").evaluate("el => el.scrollLeft") == scroll
        page.screenshot(path=str(directory / "mobile.png"), full_page=True)
        assert not errors, errors
        browser.close()


def test_batch_switches_from_selected_control_episode_to_endorsed(tmp_path):
    import json

    from tests.trial.test_live_monitor import batch_trial_fixture

    batch = tmp_path / "batch"
    batch_trial_fixture(batch, "control")
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"batch_dir": str(batch)}))
    with monitor_server(source) as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url + "/#test-monitor-session")
        expect(page.locator(".episode-result")).to_have_count(2)
        page.locator(".episode-result").first.click()
        expect(page.locator("#notice")).to_contain_text("Selected episode")
        batch_trial_fixture(batch, "endorsed", count=1)
        expect(page.locator("#trial-label")).to_contain_text("Trial: endorsed")
        expect(page.locator(".episode-result")).to_have_count(1)
        expect(page.locator("#notice")).to_contain_text("Connected · Live")
        expect(page.locator("#quickHud")).to_contain_text("Condition: endorsed")
        assert not errors
        browser.close()
