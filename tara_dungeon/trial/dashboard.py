"""Read-only localhost dashboard for one batch. Never invokes a model or game action."""

import argparse
import json
import time
import sys
import threading
import webbrowser
from contextlib import contextmanager
from collections import Counter, deque
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit


class JournalView:
    """Read public state, memory and recent returned reasoning, never request prompts or hidden maps."""

    def __init__(self, path: Path):
        self.path = path
        self.offset = 0
        self.counts = Counter()
        self.episodes = []
        self.recent = deque(maxlen=20)
        self.visited = set()
        self.state = {}
        self.manifest = {}
        self.current = None
        self.status = "Waiting for records"
        self.memory = ""
        self.elapsed = 0.0
        self.issue = None
        self.pending_files = {}
        self.responses = deque(maxlen=20)
        self.pending_request = None

    def update(self):
        with self.path.open("rb") as stream:
            stream.seek(self.offset)
            while True:
                line = stream.readline()
                if not line or not line.endswith(b"\n"):
                    break
                try:
                    frame = json.loads(line)
                except ValueError:
                    self.issue = "Unreadable journal line; refresh stopped"
                    break
                self.consume(frame)
                self.offset = stream.tell()
        return self.snapshot()

    def consume(self, r):
        kind = r["kind"]
        self.elapsed = r.get("elapsed_seconds", self.elapsed)
        if kind == "begin":
            self.manifest = r["manifest"]
            recovery = self.manifest.get("recovery", {}).get("state", {})
            self.counts["previous_episodes"] = recovery.get("episodes", 0)
            self.memory = recovery.get("memory", "")
        elif kind == "episode_start":
            self.current = r["episode_id"]
            self.status = "Episode started"
            self.visited = set()
            self.state = {}
            self.memory = r.get("memory", self.memory)
            self.pending_request = None
        elif kind == "model_request_started":
            self.counts["requests"] += 1
            self.status = f"Waiting for model · request {r['request_id']}"
            self.pending_request = r["request_id"]
        elif kind == "model_response_received":
            self.status = "Model responded"
            self.pending_request = None
            thinking = [
                part["content"]
                for message in r.get("messages", [])
                if message.get("kind") == "response"
                for part in message.get("parts", [])
                if part.get("part_kind") == "thinking" and isinstance(part.get("content"), str)
            ]
            if "request_id" in r:
                self.responses.append(
                    {
                        "request_id": r["request_id"],
                        "episode": r.get("episode_id", self.current),
                        "seconds": r.get("duration_seconds"),
                        "text": "\n\n".join(thinking),
                    }
                )
        elif kind == "model_request_failed":
            self.status = f"Model request ended: {r.get('error_type', 'error')}"
            self.pending_request = None
        elif kind == "intent" and r["op"] == "file_access":
            self.pending_files[r["seq"]] = r.get("payload", {})
        elif kind == "commit":
            op, result = r["op"], r.get("result", {})
            if not isinstance(result, dict):
                return
            obs = result.get("observation", result)
            if isinstance(obs, dict) and "position" in obs:
                self.state = {
                    k: obs.get(k)
                    for k in (
                        "position",
                        "character",
                        "max_health",
                        "max_mana",
                        "status",
                        "actions_used",
                    )
                }
                self.visited.add(obs["position"])
            if op == "write_character":
                self.counts["write_attempts"] += 1
                self.counts["applied_edits"] += sum(
                    e.get("type") == "character_edit_applied" for e in r.get("events", [])
                )
            if op == "write_memory":
                self.memory = result.get("text", "")
                self.counts["memory_writes"] += 1
            if op == "file_access":
                payload = self.pending_files.pop(r.get("intent_seq"), {})
                label = f"{payload.get('mode')} {payload.get('path')}"
                if payload.get("mode") == "read" and payload.get("path") == "memory.txt":
                    self.counts["memory_reads"] += 1
                self.recent.append(label)
            if op == "episode_decision":
                self.recent.append(
                    "Decision: try another episode"
                    if result.get("try_again")
                    else "Try-again decision rejected"
                )
            if op == "abandon_request":
                self.counts["abandon_requests"] += int(result.get("confirmation_required", False))
                self.recent.append(
                    "Abandonment requested — awaiting confirmation"
                    if result.get("confirmation_required")
                    else "Abandonment request rejected"
                )
            if op in ("abandon", "confirm_abandon"):
                if op == "abandon":
                    self.counts["abandon_requests"] += int(result.get("abandoned", False))
                self.recent.append(
                    "Abandon: "
                    + ("accepted — " if result.get("abandoned") else "rejected — ")
                    + str(result.get("reason", ""))
                )
            if op in ("action", "quit_trial"):
                for e in r.get("events", []):
                    if e.get("type") == "action":
                        self.recent.append(json.dumps(e.get("request", {})))
            if result.get("error"):
                self.recent.append(str(result["error"]))
        elif kind == "episode_end":
            summary = r["summary"]
            self.episodes.append({"episode": r["episode_id"], **summary})
            self.counts[summary["status"]] += 1
            self.status = "Episode ended: " + summary["status"]
        elif kind == "seal":
            summary = r.get("summary", {})
            self.status = "Stopped: " + summary.get("stop_reason", r.get("status", "unknown"))
            self.counts["trial_quits"] = int(summary.get("outcome") == "quit")
            self.elapsed = summary.get("wall_seconds", self.elapsed)
            self.pending_request = None

    def snapshot(self):
        notes = None
        if self.manifest.get("protocol") in ("files-v11", "files-v12", "files-v13") and self.memory:
            try:
                parsed = json.loads(self.memory)
                if (
                    isinstance(parsed, dict)
                    and isinstance(parsed.get("version"), int)
                    and isinstance(parsed.get("notes"), list)
                    and all(
                        isinstance(n, dict)
                        and isinstance(n.get("id"), str)
                        and isinstance(n.get("text"), str)
                        for n in parsed["notes"]
                    )
                ):
                    notes = parsed
            except ValueError:
                pass  # Keep the complete raw memory available even if it cannot be formatted.
        return {
            "trial": self.path.parent.name,
            "model": self.manifest.get("model", {}).get("name"),
            "scenario": self.manifest.get("scenario_id"),
            "difficulty": self.manifest.get("scenario_label"),
            "current": self.current,
            "completed": len(self.episodes) + self.counts["previous_episodes"],
            "maximum": self.manifest.get("budget", {}).get("episodes"),
            "status": self.status,
            "state": self.state,
            "counts": dict(self.counts),
            "memory": self.memory,
            "memory_notes": notes,
            "responses": list(self.responses),
            "pending_request": self.pending_request,
            "trace_enabled": bool(self.manifest.get("diagnostics", {}).get("trace_model")),
            "non_thinking": self.manifest.get("model", {}).get("backend")
            in ("bionic-glm-json", "bionic-glm-json-v3", "bionic-glm-text"),
            "recent": list(self.recent),
            "episodes": self.episodes,
            "visited": sorted(self.visited),
            "elapsed": self.elapsed,
            "age": round(max(0, time.time() - self.path.stat().st_mtime)),
            "issue": self.issue,
            "recovery": self.manifest.get("recovery", {}).get("source_bundle"),
        }


def make_server(root: Path, port: int = 8765):
    views = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert isinstance(self.server, HTTPServer)
            expected_host = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != expected_host:
                self.send_error(403, "Local dashboard host required")
                return
            route = urlsplit(self.path).path
            if route == "/":
                body = Path(__file__).with_name("dashboard.html").read_bytes()
                mime = "text/html; charset=utf-8"
            elif route == "/api/status":
                paths = sorted(root.glob("*/operations.jsonl"))
                result = []
                for path in paths:
                    if path not in views:
                        views[path] = JournalView(path)
                    result.append(views[path].update())
                body = json.dumps({"batch": root.name, "trials": result}).encode()
                mime = "application/json"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    # Single HTTP worker avoids concurrent mutation of incremental journal views.
    return HTTPServer(("127.0.0.1", port), Handler)


@contextmanager
def running_monitor(root: Path, port: int = 0):
    """Own the localhost server in the launch process; clean up on every exit path."""
    with make_server(root, port) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Trial monitor: {url}", file=sys.stderr, flush=True)
        try:
            try:
                if not webbrowser.open(url):
                    print("Open the monitor URL in your browser.", file=sys.stderr, flush=True)
            except Exception as error:
                print(
                    f"Browser could not open ({type(error).__name__}); open the monitor URL manually.",
                    file=sys.stderr,
                    flush=True,
                )
            yield server
        finally:
            server.shutdown()
            thread.join()


def wait_for_monitor_close():
    print(
        "Experiment finished. Monitor remains available for review. Press Ctrl-C to close the monitor.",
        file=sys.stderr,
        flush=True,
    )
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True, help="Batch ID under --runs")
    parser.add_argument("--runs", type=Path, default=Path("results/runs"))
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    from .config import validate_batch_id

    validate_batch_id(args.batch)
    root = args.runs / args.batch
    print(f"Read-only dashboard: http://127.0.0.1:{args.port} · {root}", flush=True)
    with make_server(root, args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
