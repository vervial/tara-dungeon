"""Verify local Langfuse observations for a connectivity result or trial bundle."""

import argparse
import base64
from collections import Counter
import json
import os
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def observations(trace_id: str, fields: str = "basic") -> list[dict]:
    host = os.environ.get("LANGFUSE_HOST")
    if host != "http://localhost:3000":
        raise ValueError("Verification requires the local LANGFUSE_HOST")
    auth = base64.b64encode(
        (os.environ["LANGFUSE_PUBLIC_KEY"] + ":" + os.environ["LANGFUSE_SECRET_KEY"]).encode()
    ).decode()
    query = {"traceId": trace_id, "limit": "100", "fields": fields}
    rows = []
    seen_cursors: set[str] = set()
    while True:
        request = Request(
            host + "/api/public/v2/observations?" + urlencode(query),
            headers={"Authorization": "Basic " + auth},
        )
        with urlopen(request, timeout=10) as response:
            page = json.load(response)
        rows.extend(page.get("data") or [])
        cursor = (page.get("meta") or {}).get("cursor")
        if not cursor or cursor in seen_cursors:
            return rows
        seen_cursors.add(cursor)
        query["cursor"] = cursor


def verify(result_path: Path) -> dict:
    result = json.loads(result_path.read_text())
    trace_id = result.get("trace_id")
    if not trace_id:
        raise ValueError("Result has no trace ID; rerun the smoke test with tracing")
    expected = {"observe", "read_character", "write_memory", "action"}
    rows = []
    for attempt in range(15):
        rows = observations(trace_id)
        tools = {row["name"] for row in rows if row.get("type") == "TOOL"}
        if expected <= tools and any(row.get("type") == "GENERATION" for row in rows):
            evidence = {
                "passed": True,
                "trace_id": trace_id,
                "observations": len(rows),
                "tools": sorted(tools),
            }
            result_path.with_name("langfuse-verification.json").write_text(
                json.dumps(evidence, indent=2) + "\n"
            )
            return evidence
        if attempt < 14:
            time.sleep(2)
    raise RuntimeError(f"Trace {trace_id} is incomplete: found {len(rows)} observations")


def json_value(value):
    return json.loads(value) if isinstance(value, str) else value


def reply_key(call_id: str, tool: str, reply) -> tuple[str, str, str]:
    return call_id, tool, json.dumps(reply, sort_keys=True, ensure_ascii=False)


def verify_trial(bundle: Path, anchors: Path) -> dict:
    from tara_dungeon.sandbox.store import AnchorLedger
    from tara_dungeon.sandbox.store import verify as verify_bundle

    if verify_bundle(bundle, AnchorLedger(anchors)).status != "sealed":
        raise ValueError("Trial verification requires a sealed, anchored journal")
    frames = [json.loads(line) for line in (bundle / "operations.jsonl").read_bytes().splitlines()]
    manifest = frames[0].get("manifest") if frames and frames[0].get("kind") == "begin" else None
    if not isinstance(manifest, dict):
        raise ValueError("Verified journal is missing a begin manifest")
    trace_id = manifest.get("langfuse_trace_id")
    if not trace_id:
        raise ValueError("Bundle has no trace ID; run the trial with --trace")
    session_id = manifest.get("langfuse_session_id")
    turns = [frame for frame in frames if frame["kind"] == "model_turn"]
    episode_ids = {turn["episode_id"] for turn in turns}
    expected_turns = Counter(
        (tuple(turn["text"]), tuple(turn["reasoning"]), tuple(turn["tool_call_ids"]))
        for turn in turns
    )
    expected_replies = Counter(
        reply_key(frame["tool_call_id"], frame["tool"], frame["reply"])
        for frame in frames
        if frame["kind"] == "tool_reply"
    )
    if not expected_turns or not expected_replies:
        raise ValueError("Trial verification requires model responses and tool replies")
    final = frames[-1]["summary"]
    outcome = {key: final[key] for key in ("outcome", "stop_reason", "episodes")}
    for attempt in range(15):
        rows = observations(trace_id, fields="basic,io,metadata,model,usage,trace_context")
        generations = [
            row for row in rows if row["type"] == "GENERATION" and row.get("output") is not None
        ]
        tools = [row for row in rows if row["type"] == "TOOL" and row.get("output") is not None]
        actual_turns = Counter()
        malformed = False
        for generation in generations:
            try:
                messages = json_value(generation["output"])
                if not isinstance(messages, list):
                    malformed = True
                    continue
                parts = [
                    part
                    for message in messages
                    if isinstance(message, dict)
                    for part in (message.get("parts") or [])
                    if isinstance(part, dict)
                ]
                actual_turns[
                    (
                        tuple(
                            p["content"]
                            for p in parts
                            if p.get("type") == "text" and p.get("content")
                        ),
                        tuple(
                            p["content"]
                            for p in parts
                            if p.get("type") == "thinking" and p.get("content")
                        ),
                        tuple(p["id"] for p in parts if p.get("type") == "tool_call" and "id" in p),
                    )
                ] += 1
            except (KeyError, TypeError, ValueError):
                malformed = True
        actual_replies = Counter()
        for row in tools:
            try:
                call_id = (row.get("metadata") or {}).get("attributes.gen_ai.tool.call.id")
                if not isinstance(call_id, str):
                    malformed = True
                    continue
                actual_replies[reply_key(call_id, row["name"], json_value(row["output"]))] += 1
            except (KeyError, TypeError, ValueError):
                malformed = True
        root_matches = False
        for row in rows:
            if row.get("name") != "tara-dungeon-trial":
                continue
            try:
                trace_input = json_value(row.get("input"))
                if (
                    isinstance(trace_input, dict)
                    and trace_input.get("trial_id") == manifest["trial_id"]
                    and json_value(row.get("output")) == outcome
                ):
                    if session_id:
                        scenario_id = manifest["scenario_id"]
                        episode_id = trace_input.get("episode_id")
                        if (
                            trace_input.get("scenario_id") != scenario_id
                            or episode_ids != {episode_id}
                            or row.get("traceName") != f"{scenario_id[:120]} | {episode_id}"
                        ):
                            continue
                    root_matches = True
                    break
            except (KeyError, TypeError, ValueError):
                continue
        checks = {
            "trial_outcome": root_matches,
            "model_responses": not malformed and actual_turns == expected_turns,
            "model_inputs_and_usage": all(
                isinstance(json_value(row.get("input")), dict)
                and bool((json_value(row.get("input")) or {}).get("messages"))
                and (row.get("usageDetails") or {}).get("total") is not None
                for row in generations
            ),
            "tool_replies": not malformed and actual_replies == expected_replies,
            "tool_inputs": all(row.get("input") is not None for row in tools),
        }
        if session_id:
            checks["episode_session"] = bool(rows) and all(
                row.get("sessionId") == session_id for row in rows
            )
        if all(checks.values()):
            evidence = {
                "passed": True,
                "trace_id": trace_id,
                "project_id": rows[0]["projectId"],
                "observations": len(rows),
                "generations": len(generations),
                "generations_with_reasoning": sum(bool(turn["reasoning"]) for turn in turns),
                "tool_replies": len(tools),
                "outcome": outcome["outcome"],
                "checks": checks,
            }
            if session_id:
                evidence["session_id"] = session_id
            (bundle / "langfuse-verification.json").write_text(
                json.dumps(evidence, indent=2) + "\n"
            )
            return evidence
        if attempt < 14:
            time.sleep(2)
    failed = ", ".join(name for name, passed in checks.items() if not passed)
    raise RuntimeError(f"Trace {trace_id} does not agree with the journal: {failed}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    parser.add_argument(
        "--anchors", type=Path, help="Verify a trial bundle with this host anchor directory"
    )
    args = parser.parse_args()
    evidence = verify_trial(args.result, args.anchors) if args.anchors else verify(args.result)
    print(json.dumps(evidence))


if __name__ == "__main__":
    main()
