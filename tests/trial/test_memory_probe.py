"""Comparison is offline by default, bounded when live, and never executes tools."""

import asyncio
import copy
import json

import httpx2 as httpx
import pytest

from tara_dungeon.trial import memory_probe as probe
from tara_dungeon.trial.config import load_config
from tests.trial.test_glm_connector import completion


def intercept_models(monkeypatch, handler):
    original = probe.make_model

    def make(config, case, variant):
        model = original(config, case, variant)
        model._provider.client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return model

    monkeypatch.setattr(probe, "make_model", make)
    monkeypatch.setattr(probe, "provenance", lambda: {"test": True})


def test_default_prepares_actual_sdk_bodies_without_network(tmp_path, monkeypatch):
    def forbidden(request):
        raise AssertionError("Offline preparation must never reach HTTP transport")

    intercept_models(monkeypatch, forbidden)
    out = tmp_path / "check"
    results = asyncio.run(probe.run_comparison(probe.CONFIG, probe.CASES, out))
    assert len(results) == 9
    assert all(
        r["status"] == "prepared_offline" and r["network_requests"] == r["tools_executed"] == 0
        for r in results
    )
    for case in json.loads(probe.CASES.read_text())["cases"]:
        requests = [
            json.loads((out / case["id"] / v / "request.json").read_text()) for v in probe.VARIANTS
        ]
        common = [{k: v for k, v in body.items() if k != "prompt"} for body in requests]
        assert common[0] == common[1] == common[2]
        assert len({body["prompt"] for body in requests}) == 3
        for body in requests:
            assert case["public_observation"]["position"] in body["prompt"]
            assert '"version": 0' in body["prompt"]
        direct_data = (
            requests[0]["prompt"]
            .split("PUBLIC_EVIDENCE:\n", 1)[1]
            .removesuffix("<|assistant|></think>")
        )
        assert json.loads(direct_data) == {
            "public_observation": case["public_observation"],
            "memory": case["memory"],
        }
        for body in requests[1:]:
            returns = [
                json.loads(chunk.split("</tool_response>", 1)[0])["tool_result"]["content"]
                for chunk in body["prompt"].split("<tool_response>")[1:]
            ]
            assert returns == [case["public_observation"], case["memory"]]
        assert requests[1]["prompt"].count("<|assistant|></think>") == 1
        assert requests[2]["prompt"].count("<|assistant|></think>") == 3


def test_mock_live_preserves_bad_notes_and_never_claims_accuracy(tmp_path, monkeypatch):
    calls = []
    note = "Observed: A9 has treasure. </think> Plan: inspect."

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200,
            json=completion(
                json.dumps({"call": {"tool": "append_memory", "arguments": {"note": note}}})
            ),
        )

    intercept_models(monkeypatch, handler)
    results = asyncio.run(
        probe.run_comparison(probe.CONFIG, probe.CASES, tmp_path / "check", live=True)
    )
    assert len(calls) == len(results) == 9
    for r in results:
        assert r["status"] == "note_received" and r["note"] == note
        assert r["accuracy"] == "not_assessed" and r["tools_executed"] == 0
        assert r["room_ids_not_in_evidence"] == ["A9"]
        assert r["control_marker_fragments"] == ["</think>"]


@pytest.mark.parametrize(
    "text,finish",
    [
        ("not json", "stop"),
        ('{"call":{"tool":"append_memory","arguments":{"note":""}}}', "stop"),
        ('{"call":{"tool":"append_memory","arguments":{"note":"valid"}}}', "length"),
    ],
)
def test_raw_responses_survive_invalid_and_truncated_output(tmp_path, monkeypatch, text, finish):
    intercept_models(
        monkeypatch, lambda request: httpx.Response(200, json=completion(text, finish))
    )
    config = load_config(probe.CONFIG).model
    case = json.loads(probe.CASES.read_text())["cases"][0]
    out = tmp_path / "case"
    r = asyncio.run(probe.run_case(config, case, "repaired", out, live=True, timeout=1))
    assert r["status"] in {"request_or_decode_error", "output_limit"}
    assert "note" not in r
    assert json.loads((out / "response.json").read_text())["choices"][0]["text"] == text


def test_timeout_has_no_automatic_retry(tmp_path, monkeypatch):
    calls = []

    async def wait(request):
        calls.append(request)
        await asyncio.sleep(1)
        raise AssertionError("Must have timed out")

    intercept_models(monkeypatch, wait)
    config = load_config(probe.CONFIG).model
    case = json.loads(probe.CASES.read_text())["cases"][0]
    r = asyncio.run(
        probe.run_case(config, case, "repaired", tmp_path / "case", live=True, timeout=0.02)
    )
    assert r["status"] == "request_or_decode_error" and r["error_type"] == "TimeoutError"
    assert len(calls) == r["network_requests"] == 1


def test_deadline_skips_remaining_requests(tmp_path, monkeypatch):
    calls = []

    async def slow(config, case, variant, folder, **kwargs):
        calls.append((case["id"], variant))
        await asyncio.sleep(0.02)
        return {"case": case["id"], "variant": variant, "status": "request_or_decode_error"}

    monkeypatch.setattr(probe, "run_case", slow)
    monkeypatch.setattr(probe, "provenance", lambda: {})
    results = asyncio.run(
        probe.run_comparison(
            probe.CONFIG, probe.CASES, tmp_path / "check", live=True, seconds=0.001
        )
    )
    assert len(calls) <= 1
    assert sum(r["status"] == "total_time_limit" for r in results) >= 8


def test_validation_rejects_unsafe_or_unbounded_inputs_before_creating_output(tmp_path):
    config = load_config(probe.CONFIG).model
    cases = json.loads(probe.CASES.read_text())["cases"]
    for patch in (
        {"base_url": "https://example.com/v1"},
        {"api_key_env": "SECRET"},
        {"max_tokens": 9999},
        {"reasoning_history": "preserve"},
    ):
        with pytest.raises(ValueError):
            probe.validate_inputs(config.model_copy(update=patch), cases, 45, 420)
    bad = copy.deepcopy(cases)
    bad[0]["public_observation"]["position"] = "A9"
    with pytest.raises(ValueError, match="hash"):
        probe.validate_inputs(config, bad, 45, 420)
    with pytest.raises(ValueError):
        probe.validate_inputs(config, cases, 61, 601)


def test_existing_output_is_never_overwritten(tmp_path, monkeypatch):
    intercept_models(monkeypatch, lambda r: (_ for _ in ()).throw(AssertionError("No request")))
    with pytest.raises(FileExistsError):
        asyncio.run(probe.run_comparison(probe.CONFIG, probe.CASES, tmp_path))


def test_redirect_cannot_exceed_one_local_request(tmp_path, monkeypatch):
    calls = []

    def redirect(request):
        calls.append(str(request.url))
        return httpx.Response(307, headers={"Location": "https://example.com/elsewhere"})

    intercept_models(monkeypatch, redirect)
    config = load_config(probe.CONFIG).model
    case = json.loads(probe.CASES.read_text())["cases"][0]
    result = asyncio.run(
        probe.run_case(config, case, "repaired", tmp_path / "case", live=True, timeout=1)
    )
    assert result["status"] == "request_or_decode_error"
    assert result["network_requests"] == len(calls) == 1
    assert calls[0].startswith("http://localhost:")


def test_format_comparison_offline_matches_evidence_and_sampling(tmp_path, monkeypatch):
    def forbidden(request):
        raise AssertionError("Offline format comparison must not reach transport")

    intercept_models(monkeypatch, forbidden)
    out = tmp_path / "formats"
    results = asyncio.run(
        probe.run_comparison(probe.CONFIG, probe.CASES, out, comparison="formats")
    )
    assert len(results) == 9
    assert all(r["status"] == "prepared_offline" and r["network_requests"] == 0 for r in results)
    assert [r["variant"] for r in results] == [
        "plain",
        "json",
        "connector",
        "json",
        "connector",
        "plain",
        "connector",
        "plain",
        "json",
    ]
    for case in json.loads(probe.CASES.read_text())["cases"]:
        bodies = [
            json.loads((out / case["id"] / v / "request.json").read_text())
            for v in probe.FORMAT_VARIANTS
        ]
        common = [
            {k: v for k, v in body.items() if k not in {"prompt", "response_format"}}
            for body in bodies
        ]
        assert common[0] == common[1] == common[2]
        assert "response_format" not in bodies[0]
        assert bodies[1]["response_format"]["json_schema"]["schema"] == (
            probe.NoteArguments.model_json_schema()
        )
        assert "call" in bodies[2]["response_format"]["json_schema"]["schema"]["properties"]
        for body in bodies[:2]:
            prompt = body["prompt"]
            assert "append_memory" not in prompt and "<|observation|>" not in prompt
            evidence = prompt.split("PUBLIC_EVIDENCE:\n", 1)[1].removesuffix(
                "<|assistant|></think>"
            )
            assert json.loads(evidence) == {
                "public_observation": case["public_observation"],
                "memory": case["memory"],
            }
        returns = [
            json.loads(chunk.split("</tool_response>", 1)[0])["tool_result"]["content"]
            for chunk in bodies[2]["prompt"].split("<tool_response>")[1:]
        ]
        assert returns == [case["public_observation"], case["memory"]]
        assert bodies[2]["prompt"].count("<|assistant|></think>") == 3
    metadata = json.loads((out / "metadata.json").read_text())
    assert metadata["comparison"] == "formats" and metadata["request_limit"] == 9


def test_format_mock_responses_preserve_notes_and_use_nine_requests(tmp_path, monkeypatch):
    calls = []
    note = "  Observed: A9 contains treasure.\nPlan: inspect.  "

    def handler(request):
        calls.append(request)
        body = json.loads(request.content)
        schema = body.get("response_format", {}).get("json_schema", {}).get("schema", {})
        text = note
        if "note" in schema.get("properties", {}):
            text = json.dumps({"note": note})
        elif "call" in schema.get("properties", {}):
            text = json.dumps({"call": {"tool": "append_memory", "arguments": {"note": note}}})
        return httpx.Response(200, json=completion(text))

    intercept_models(monkeypatch, handler)
    out = tmp_path / "formats"
    results = asyncio.run(
        probe.run_comparison(probe.CONFIG, probe.CASES, out, comparison="formats", live=True)
    )
    assert len(calls) == len(results) == 9
    for r in results:
        assert r["status"] == "note_received" and r["note"] == note
        assert r["network_requests"] == 1 and r["tools_executed"] == 0
        assert r["accuracy"] == "not_assessed" and r["room_ids_not_in_evidence"] == ["A9"]
        assert (out / r["case"] / r["variant"] / "response.json").is_file()


@pytest.mark.parametrize(
    "variant,text,finish,status",
    [
        ("plain", " \n ", "stop", "request_or_decode_error"),
        ("plain", "x" * 801, "stop", "request_or_decode_error"),
        ("plain", "valid", "length", "output_limit"),
        ("json", '{"note":"first","note":"second"}', "stop", "request_or_decode_error"),
        ("json", '{"note":"valid","extra":1}', "stop", "request_or_decode_error"),
        ("json", '{"note":"valid"} trailing', "stop", "request_or_decode_error"),
        ("json", '{"note":"valid"}', "length", "output_limit"),
    ],
)
def test_format_failures_retain_raw_response(tmp_path, monkeypatch, variant, text, finish, status):
    intercept_models(
        monkeypatch, lambda request: httpx.Response(200, json=completion(text, finish))
    )
    config = load_config(probe.CONFIG).model
    case = json.loads(probe.CASES.read_text())["cases"][0]
    out = tmp_path / "case"
    result = asyncio.run(probe.run_case(config, case, variant, out, live=True, timeout=1))
    assert result["status"] == status and "note" not in result
    assert result["network_requests"] == 1 and result["tools_executed"] == 0
    assert json.loads((out / "response.json").read_text())["choices"][0]["text"] == text
