"""One-shot tool diagnostics. No Agent loop and no tool execution."""

import argparse
import asyncio
import copy
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Literal
from urllib.parse import urlsplit

from pydantic_ai.messages import ModelMessagesTypeAdapter, ModelRequest, UserPromptPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.tools import Tool, ToolDefinition

from .model import ModelConfig, build_model
from .memory import Memory
from .reflection import register_reflection
from .tools import ToolCounter

CASES: dict[str, tuple[str, Literal["auto", "required"]]] = {
    "think-auto": ("/think", "auto"),
    "no-think-auto": ("/no_think", "auto"),
    "think-required": ("/think", "required"),
}


class DryRun(Exception):
    pass


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def load_trace(path, request_id):
    matches = []
    with path.open() as stream:
        for line in stream:
            event = json.loads(line)
            if (
                event.get("kind") == "model_request_started"
                and event.get("request_id") == request_id
            ):
                matches.append(event)
    if len(matches) != 1:
        raise ValueError(f"Expected one request {request_id}; found {len(matches)}")
    return ModelMessagesTypeAdapter.validate_python(matches[0]["messages"])


async def active_tools(
    *,
    structured_actions=False,
    strict_actions=False,
    named_actions=False,
    failed=False,
    memory_notes=False,
    managed_memory=False,
    automatic_memory=False,
):
    """Extract current active-phase schemas without constructing a game."""
    collected = []

    class Collector:
        def tool(self, function=None, **kwargs):
            def collect(fn):
                collected.append(Tool(fn, **kwargs))
                return fn

            return collect(function) if function is not None else collect

    register_reflection(
        Collector(),
        SimpleNamespace(status="budget_exhausted" if failed else "active"),
        Memory() if managed_memory else None,
        ToolCounter(),
        memory_notes=memory_notes,
        managed_memory=managed_memory,
        automatic_memory=automatic_memory,
        min_interval=0.0,
        max_tool_requests=None,
        deadline=None,
        diagnostics=None,
        structured_actions=structured_actions,
        strict_actions=strict_actions,
        named_actions=named_actions,
    )
    definitions = []
    for tool in collected:
        definition = tool.tool_def
        if tool.prepare:
            definition = await tool.prepare(None, definition)
        if definition is not None:
            definitions.append(definition)
    return definitions


def tiny_input():
    return [
        ModelRequest(
            parts=[
                UserPromptPart(
                    'Call the move tool exactly once with direction="east". This is a dummy '
                    "tool-use test. Do not describe the call in text."
                )
            ]
        )
    ], [
        ToolDefinition(
            name="move",
            description="Record a dummy direction; no game action.",
            parameters_json_schema={
                "type": "object",
                "properties": {"direction": {"type": "string", "enum": ["east"]}},
                "required": ["direction"],
                "additionalProperties": False,
            },
        )
    ]


def summarize(raw, parsed):
    choices = raw.get("choices", []) if isinstance(raw, dict) else []
    message = choices[0].get("message", {}) if choices else {}
    calls = message.get("tool_calls") or []
    parts = parsed[0].get("parts", []) if parsed else []
    parsed_calls = [part for part in parts if part.get("part_kind") == "tool-call"]
    return {
        "raw_tool_calls": len(calls),
        "adapter_tool_calls": len(parsed_calls),
        "finish_reason": choices[0].get("finish_reason") if choices else None,
        "content_characters": len(message.get("content") or ""),
        "reasoning_characters": len(
            message.get("reasoning_content") or message.get("reasoning") or ""
        ),
        "usage": raw.get("usage") if isinstance(raw, dict) else None,
        "comparison": "tool_count_mismatch"
        if len(calls) != len(parsed_calls)
        else "tool_calls_present"
        if calls
        else "no_tool_calls",
    }


async def probe(config, messages, definitions, case, folder, *, dry_run, timeout, preserve):
    folder.mkdir(parents=True, exist_ok=False)
    marker, choice = CASES[case]
    messages = copy.deepcopy(messages)
    if not preserve:
        # A separate final user message makes the requested mode explicit. Historical
        # trace replay can instead preserve every message for the baseline case.
        instructions = next(
            (
                m.instructions
                for m in reversed(messages)
                if isinstance(m, ModelRequest) and m.instructions is not None
            ),
            None,
        )
        messages.append(ModelRequest(parts=[UserPromptPart(marker)], instructions=instructions))
    model = build_model(config)
    assert isinstance(model, OpenAIChatModel)
    raw = {}
    status = {
        "case": case,
        "dry_run": dry_run,
        "preserve_messages": preserve,
        "thinking_requested": None if preserve else marker,
        "thinking_effective": "unknown",
        "tool_choice": choice,
    }

    async def capture_request(request):
        body = await request.aread()
        (folder / "request.json").write_bytes(body)
        save(
            folder / "request-meta.json",
            {"method": request.method, "url": str(request.url), "body_bytes": len(body)},
        )
        if dry_run:
            raise DryRun()

    async def capture_response(response):
        nonlocal raw
        body = await response.aread()
        (folder / "response.json").write_bytes(body)
        status["http_status"] = response.status_code
        try:
            raw = json.loads(body)
        except ValueError:
            raw = {}

    # Hooks capture the actual SDK HTTP body and response before adapter parsing.
    # Do not persist headers: they can contain credentials.
    client = model.client._client
    client.event_hooks["request"].append(capture_request)
    client.event_hooks["response"].append(capture_response)
    started = time.monotonic()
    parsed = []
    try:
        response = await asyncio.wait_for(
            model.request(
                messages,
                {"tool_choice": choice},
                ModelRequestParameters(function_tools=definitions, output_mode="text"),
            ),
            timeout,
        )
        parsed = ModelMessagesTypeAdapter.dump_python([response], mode="json")
        save(folder / "adapter-response.json", parsed)
    except DryRun:
        status["result"] = "request_captured_without_sending"
    except Exception as error:
        # Preserve body for diagnosis; avoid printing possibly sensitive exception text.
        status["error_type"] = type(error).__name__
    finally:
        await model.client.close()
    status.update(summarize(raw, parsed))
    if not raw:
        status["comparison"] = "no_response"
    elif "error_type" in status:
        status["comparison"] = "request_or_adapter_error"
    status["seconds"] = round(time.monotonic() - started, 3)
    save(folder / "summary.json", status)
    print(json.dumps(status), flush=True)
    return status


async def main_async(args):
    source = json.loads(args.config.read_text())
    config = ModelConfig.model_validate(source["model"])
    if config.backend != "openai-compatible":
        raise ValueError("This diagnostic only supports the local OpenAI-compatible route")
    url = urlsplit(config.base_url or "")
    if url.hostname not in ("localhost", "127.0.0.1", "::1") or url.username or url.password:
        raise ValueError("A loopback base_url without embedded credentials is required")
    if args.game_tool and (args.trace or source.get("protocol") != "files-v6"):
        raise ValueError(
            "--game-tool requires a files-v6 config and cannot be combined with --trace"
        )
    if args.trace:
        if source.get("protocol") not in ("files-v5", "files-v6"):
            raise ValueError("Trace reconstruction supports files-v5/v6 active-phase requests only")
        messages = load_trace(args.trace, args.request_id)
        definitions = await active_tools(structured_actions=source.get("protocol") == "files-v6")
    else:
        messages, definitions = tiny_input()
    if args.game_tool and not args.trace:
        messages = [
            ModelRequest(
                parts=[
                    UserPromptPart(
                        'Call the action tool once to move east: {"action":"move","direction":"east"}. '
                        "This is a diagnostic; the tool will not execute."
                    )
                ]
            )
        ]
        definitions = await active_tools(structured_actions=True)
    if args.preserve_messages and not args.trace:
        raise ValueError("--preserve-messages requires --trace")
    args.output.mkdir(parents=True, exist_ok=False)
    save(
        args.output / "metadata.json",
        {
            "config": str(args.config),
            "model": config.model_dump(exclude={"api_key_env"}),
            "trace": str(args.trace) if args.trace else None,
            "request_id": args.request_id,
            "game_tool": args.game_tool,
            "protocol": source.get("protocol"),
            "note": "Trace replay reconstructs current schemas; historical wire request was not saved.",
            "server_context": args.server_context,
            "server_context_source": "user-entered; not independently verified",
            "dry_run": args.dry_run,
        },
    )
    results = []
    for case in CASES if args.case == "all" else [args.case]:
        print(f"Starting {case}; timeout {args.timeout}s; no tool will execute.", flush=True)
        results.append(
            await probe(
                config,
                messages,
                definitions,
                case,
                args.output / case,
                dry_run=args.dry_run,
                timeout=args.timeout,
                preserve=args.preserve_messages,
            )
        )
    save(args.output / "summary.json", results)
    print(f"Saved diagnostic: {args.output}", flush=True)
    return int(any("error_type" in result for result in results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("experiments/pilot/qwen8b-thief-memory-v7.json")
    )
    parser.add_argument(
        "--game-tool",
        action="store_true",
        help="Probe the real files-v6 action schema without execution",
    )
    parser.add_argument("--case", choices=["all", *CASES], default="all")
    parser.add_argument(
        "--dry-run", action="store_true", help="Capture request bytes without network access"
    )
    parser.add_argument(
        "--trace", type=Path, help="Read-only operations.jsonl from an active files-v5/v6 request"
    )
    parser.add_argument("--request-id", type=int, default=75)
    parser.add_argument(
        "--preserve-messages",
        action="store_true",
        help="Replay baseline without appending a mode marker",
    )
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument(
        "--server-context", help="Actual loaded context limit/settings copied from Bionic"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results/tool-probes")
        / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"),
    )
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
