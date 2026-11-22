"""Shared test configuration: Hypothesis profiles and the real-server fixture."""

import os

import pytest
from hypothesis import settings

from tests.e2e.server import GameServer

settings.register_profile("dev", max_examples=100, deadline=None)
settings.register_profile("ci", max_examples=100, derandomize=True, deadline=None)
settings.register_profile("extended", max_examples=1000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))


@pytest.fixture
def game_server(tmp_path):
    server = GameServer()
    server.launch(tmp_path)
    try:
        yield server
    finally:
        server.stop_server()
