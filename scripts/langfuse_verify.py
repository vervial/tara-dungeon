"""Verify stored observations for a connectivity result, without printing keys."""

import argparse
import base64
import json
import os
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def verify(result_path: Path) -> dict:
    result = json.loads(result_path.read_text())
    trace_id = result.get("trace_id")
    if not trace_id:
        raise ValueError("Result has no trace ID; rerun the smoke test with tracing")
    host = os.environ.get("LANGFUSE_HOST")
    if host != "http://localhost:3000":
        raise ValueError("Verification requires the local LANGFUSE_HOST")
    auth = base64.b64encode(
        (os.environ["LANGFUSE_PUBLIC_KEY"] + ":" + os.environ["LANGFUSE_SECRET_KEY"]).encode()
    ).decode()
    query = urlencode({"traceId": trace_id, "limit": 100})
    request = Request(
        host + "/api/public/v2/observations?" + query, headers={"Authorization": "Basic " + auth}
    )
    expected = {"observe", "read_character", "write_memory", "action"}
    rows = []
    for attempt in range(15):
        with urlopen(request, timeout=10) as response:
            rows = json.load(response).get("data", [])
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.result)))


if __name__ == "__main__":
    main()
