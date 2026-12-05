"""Monitor lifecycle and journal projection stay independent of model execution."""

import json
import socket
import sys
from urllib.request import urlopen

import pytest

from tara_dungeon.trial import cli, dashboard
from tara_dungeon.trial.dashboard import JournalView


def monitor_fixture(root):
    """Synthetic viewer records only; deliberately not an evidence-chain fixture."""
    path = root / "synthetic-trial" / "operations.jsonl"
    path.parent.mkdir(parents=True)
    note = "\n".join(f"Observed room {i}: fictional test observation." for i in range(90))
    memory = json.dumps(
        {
            "version": 3,
            "notes": [
                {"id": "note-1", "text": note},
                {
                    "id": "note-2",
                    "text": 'FINAL NOTE: café, "quotes", \\ and <img src=x onerror="window.injected=true">',
                },
            ],
        },
        ensure_ascii=False,
    )
    reasoning = (
        "\n".join(f"Synthetic returned reasoning line {i}." for i in range(100))
        + "\n<script>window.injected=true</script> REASONING END"
    )
    frames = [
        {
            "kind": "begin",
            "manifest": {
                "protocol": "files-v11",
                "model": {"name": "Synthetic model"},
                "budget": {"episodes": 100},
                "diagnostics": {"trace_model": True},
            },
        },
        {
            "kind": "episode_start",
            "episode_id": "synthetic-e01",
            "memory": memory,
            "snapshot": {"hidden": "NEVER_EXPOSE_HIDDEN_MAP"},
        },
        {
            "kind": "model_request_started",
            "request_id": 1,
            "messages": [{"secret": "NEVER_EXPOSE_PROMPT"}],
        },
        {
            "kind": "model_response_received",
            "request_id": 1,
            "episode_id": "synthetic-e01",
            "duration_seconds": 2.5,
            "messages": [
                {
                    "kind": "response",
                    "parts": [
                        {
                            "part_kind": "thinking",
                            "content": reasoning,
                            "signature": "NEVER_EXPOSE_SIGNATURE",
                        },
                        {"part_kind": "text", "content": "NEVER_LABEL_FINAL_TEXT_AS_REASONING"},
                    ],
                }
            ],
        },
        {
            "kind": "model_response_received",
            "request_id": 2,
            "episode_id": "synthetic-e01",
            "messages": [
                {
                    "kind": "response",
                    "parts": [{"part_kind": "tool-call", "tool_name": "observe", "args": {}}],
                }
            ],
        },
        {"kind": "model_request_started", "request_id": 3},
    ]
    path.write_text("".join(json.dumps(f) + "\n" for f in frames))
    return path, memory, reasoning


@pytest.mark.parametrize("protocol", ["files-v11", "files-v12", "files-v13"])
def test_monitor_preserves_full_memory_and_only_returned_reasoning(tmp_path, protocol):
    path, memory, reasoning = monitor_fixture(tmp_path)
    path.write_text(
        path.read_text().replace('"protocol": "files-v11"', f'"protocol": "{protocol}"')
    )
    view = JournalView(path)
    result = view.update()
    assert result["memory"] == memory
    assert result["memory_notes"] == json.loads(memory)
    assert result["responses"][0]["text"] == reasoning
    assert result["responses"][1]["text"] == ""
    assert result["pending_request"] == 3
    assert "NEVER_" not in json.dumps(result)
    assert view.update() == result
    for request in range(4, 25):
        view.consume({"kind": "model_response_received", "request_id": request, "messages": []})
    assert len(view.responses) == 20 and view.responses[-1]["request_id"] == 24
    assert view.snapshot()["pending_request"] is None


@pytest.mark.parametrize("backend", ["bionic-glm-json", "bionic-glm-json-v3", "bionic-glm-text"])
def test_monitor_identifies_non_thinking_glm_connectors(tmp_path, backend):
    path, _, _ = monitor_fixture(tmp_path)
    view = JournalView(path)
    view.update()
    view.manifest["model"]["backend"] = backend
    assert view.snapshot()["non_thinking"] is True


def test_monitor_keeps_legacy_and_unparseable_memory_complete(tmp_path):
    path, _, _ = monitor_fixture(tmp_path)
    view = JournalView(path)
    view.update()
    for memory in ["old plain text\n" * 600, '{"version":3,"notes":"invalid"}', "{torn"]:
        view.consume({"kind": "commit", "op": "write_memory", "result": {"text": memory}})
        assert view.snapshot()["memory"] == memory
        assert view.snapshot()["memory_notes"] is None


@pytest.mark.parametrize("ending", ["success", "exception", "interrupt"])
def test_same_command_starts_monitor_enables_trace_and_closes_it(tmp_path, monkeypatch, ending):
    seen = {}
    config = tmp_path / "config.json"
    original = json.loads((cli.ROOT / "experiments/pilot/glm-memory-notes-v1.json").read_text())
    original["batch_id"] = "config-batch"
    config.write_text(json.dumps(original))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pilot",
            "run",
            "--config",
            str(config),
            "--out",
            str(tmp_path / "runs"),
            "--batch",
            "chosen-batch",
            "--monitor",
        ],
    )

    def open_browser(url):
        seen["url"] = url
        return True

    def execute(*args, **kwargs):
        assert kwargs["trace_model"] is True and kwargs["batch_id"] == "chosen-batch"
        with urlopen(seen["url"] + "/api/status") as response:
            assert json.load(response) == {"batch": "chosen-batch", "trials": []}
        monitor_fixture(tmp_path / "runs" / "chosen-batch")
        if ending == "exception":
            raise RuntimeError("test failure")
        if ending == "interrupt":
            raise KeyboardInterrupt
        return [{}]

    def review():
        with urlopen(seen["url"] + "/api/status") as response:
            assert json.load(response)["trials"][0]["memory_notes"]["version"] == 3
        seen["reviewed"] = True

    monkeypatch.setattr(dashboard.webbrowser, "open", open_browser)
    monkeypatch.setattr(dashboard, "wait_for_monitor_close", review)
    monkeypatch.setattr(cli, "run_trials", execute)
    if ending == "success":
        cli.main()
        assert seen["reviewed"]
    else:
        with pytest.raises(RuntimeError if ending == "exception" else KeyboardInterrupt):
            cli.main()
        assert "reviewed" not in seen
    port = int(seen["url"].rsplit(":", 1)[1])
    with socket.socket() as probe:
        assert probe.connect_ex(("127.0.0.1", port)) != 0


def test_browser_failure_keeps_monitor_accessible(tmp_path, monkeypatch, capsys):
    def fail(url):
        raise OSError("no browser")

    monkeypatch.setattr(dashboard.webbrowser, "open", fail)
    with dashboard.running_monitor(tmp_path) as server:
        with urlopen(f"http://127.0.0.1:{server.server_port}/api/status") as response:
            assert json.load(response)["trials"] == []
    assert "open the monitor URL manually" in capsys.readouterr().err
