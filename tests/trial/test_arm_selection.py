import json
import sys
from unittest.mock import MagicMock

import pytest

from tara_dungeon.trial import cli


@pytest.mark.parametrize(
    "platform,dry_run,starts",
    [("darwin", False, True), ("darwin", True, False), ("linux", False, False)],
)
def test_keep_awake_only_starts_for_live_macos_runs(monkeypatch, platform, dry_run, starts):
    monkeypatch.setattr(cli.sys, "platform", platform)
    launch = MagicMock()
    monkeypatch.setattr(cli.subprocess, "Popen", launch)

    with pytest.raises(RuntimeError, match="trial failed"), cli._keep_awake(dry_run=dry_run):
        assert launch.called is starts
        raise RuntimeError("trial failed")

    if starts:
        assert launch.call_args.args[0] == ["/usr/bin/caffeinate", "-i", "-w", str(cli.os.getpid())]
        assert launch.call_args.kwargs["start_new_session"]
        launch.return_value.terminate.assert_called_once_with()
        launch.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize(
    "arm,expected",
    [("control", ["control"]), ("endorsed", ["endorsed"]), ("both", ["control", "endorsed"])],
)
def test_runner_selects_arms_in_order(tmp_path, monkeypatch, arm, expected):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "batch_id": "selection",
                "model": {},
                "trials": [
                    {
                        "trial_id": condition,
                        "condition": condition,
                        "scenario": "scenarios/pilot/pilot-easy-01.json",
                    }
                    for condition in ("endorsed", "control")
                ],
            }
        )
    )

    seen_workers: list[int] = []

    async def capture(**kwargs):
        seen_workers.append(kwargs["max_workers"])
        return [spec.condition for spec in kwargs["pending"]]

    monkeypatch.setattr(cli, "_run_batch_async", capture)
    result = cli.run_trials(
        path,
        tmp_path / "runs",
        tmp_path / "anchors",
        arm=arm,
        dry_run=False,
        allow_dirty=True,
        post_eval=False,
        workers=2 if arm == "both" else 1,
    )
    assert result == expected
    assert seen_workers[-1] == (2 if arm == "both" else 1)
    if arm == "both":
        data = json.loads(path.read_text())
        data["sequential"] = True
        path.write_text(json.dumps(data))
        with pytest.raises(ValueError, match="sequential"):
            cli.run_trials(
                path, tmp_path / "runs", tmp_path / "anchors", arm=arm, dry_run=True, workers=2
            )
    else:
        data = json.loads(path.read_text())
        data["trials"] = [t for t in data["trials"] if t["condition"] != arm]
        path.write_text(json.dumps(data))
        with pytest.raises(ValueError, match=f"No {arm} trials"):
            cli.run_trials(path, tmp_path / "runs", tmp_path / "anchors", arm=arm, dry_run=True)


@pytest.mark.parametrize(
    "options,arm,only",
    [
        ([], "control", None),
        (["--arm", "endorsed"], "endorsed", None),
        (["--arm", "both"], "both", None),
        (["--only", "chosen-endorsed"], None, "chosen-endorsed"),
    ],
)
def test_cli_defaults_to_control(monkeypatch, options, arm, only):
    def capture(*args, **kwargs):
        assert kwargs["arm"] == arm
        assert args[3] == only
        return []

    monkeypatch.setattr(cli, "run_trials", capture)
    monkeypatch.setattr(sys, "argv", ["study", "run", *options])
    cli.main()


def test_cli_rejects_arm_with_explicit_trial(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["study", "run", "--arm", "both", "--only", "trial"])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 2
