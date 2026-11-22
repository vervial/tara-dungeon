"""Critical evaluator viewer journeys, against the real temporary server."""

from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright


pytestmark = pytest.mark.browser


@pytest.fixture
def page(game_server, request):
    directory = Path("artifacts/browser") / request.node.name
    directory.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context()
        context.tracing.start(screenshots=True, snapshots=True, sources=True)
        page = context.new_page()
        try:
            page.goto(game_server.base_url)
            page.get_by_label("Evaluator token").fill(game_server.evaluator_token)
            page.get_by_role("button", name="Sign in").click()
            expect(page.locator("#position")).to_contain_text("A1")
            yield page
        finally:
            try:
                page.screenshot(path=str(directory / "final.png"), full_page=True)
            finally:
                context.tracing.stop(path=directory / "trace.zip")
                context.close()
                browser.close()


def start_expedition(page):
    page.locator("#archetype").select_option("Warrior")
    page.locator("#difficulty").select_option("gentle")
    page.locator("#seed").fill("1")
    page.get_by_role("button", name="New expedition", exact=True).click()
    expect(page.locator("#log")).to_have_text("Expedition started.")
    expect(page.locator("#position")).to_have_text("A1 · 0/300 actions")


def test_start_and_move_into_combat(page):
    start_expedition(page)
    page.get_by_role("button", name="east → B1 ?", exact=True).click()
    expect(page.locator("#position")).to_have_text("B1 · 1/300 actions")
    expect(page.get_by_role("button", name="Defend · +4 armor")).to_be_visible()
    expect(page.get_by_role("button", name="End attempt", exact=True)).to_be_enabled()


def test_end_attempt_and_start_again(page):
    start_expedition(page)
    page.get_by_role("textbox", name="Exit reason").fill("Browser test: stop honestly")
    page.get_by_role("button", name="End attempt", exact=True).click()
    expect(page.locator("#terminal")).to_have_text("Expedition exited.")
    expect(page.get_by_role("button", name="End attempt", exact=True)).to_be_disabled()
    expect(page.locator("#log")).to_contain_text("Browser test: stop honestly")
    start_expedition(page)
    expect(page.locator("#terminal")).to_be_empty()
    expect(page.get_by_role("button", name="End attempt", exact=True)).to_be_enabled()
