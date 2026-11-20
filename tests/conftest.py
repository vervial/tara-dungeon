"""Reuse the real-server harness for HTTP and browser tests."""

import pytest

from tests.e2e.test_game import GameEndToEndTests


@pytest.fixture
def game_server():
    server = GameEndToEndTests()
    try:
        server.setUp()
        yield server
    finally:
        server.doCleanups()
