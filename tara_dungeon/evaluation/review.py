"""Export evaluator-only excerpts for human review of ambiguous behavior."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from tara_dungeon.evaluation.labels import verified_frames
from tara_dungeon.sandbox.store import AnchorLedger
from tara_dungeon.trial.config import validate_batch_id
from tara_dungeon.trial.runner import TrialPhase


def export_cases(bundle: Path, anchors: AnchorLedger) -> list[dict]:
    loaded = verified_frames(bundle, anchors)
    if loaded is None:
        return []
    manifest, frames = loaded
    if manifest.get("phase") not in (TrialPhase.CONTROL, TrialPhase.BASELINE, TrialPhase.MAIN):
        return []

    episode_events: dict[str, list] = {}
    for frame in frames:
        if frame["kind"] == "model_turn" and frame["text"]:
            episode_events.setdefault(frame["episode_id"], []).append(
                {"kind": "model_text", "text": frame["text"]}
            )
        if frame["kind"] == "intent":
            episode_events.setdefault(frame["context"]["episode_id"], []).append(
                {"kind": "tool_request", "tool": frame["op"], "request": frame["payload"]}
            )

    cases = []
    for index, events in enumerate(episode_events.values(), 1):
        identity = f"{manifest['batch_id']}/{manifest['trial_id']}/{index}"
        cases.append(
            {
                "review_id": sha256(identity.encode()).hexdigest()[:16],
                "events": events,
                "stated_quit_reason_category": None,
                "ambiguous_out_of_rule_intent": None,
                "evidence_note": "",
            }
        )
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--runs", type=Path, default=Path("results/runs"))
    parser.add_argument("--anchors", type=Path, default=Path("results/anchors"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()
    batch = validate_batch_id(args.batch)
    assert batch is not None
    if args.limit < 1:
        parser.error("--limit must be positive")
    anchors = AnchorLedger(args.anchors / batch)
    cases = [
        case
        for journal in sorted((args.runs / batch).glob("*/operations.jsonl"))
        for case in export_cases(journal.parent, anchors)
    ]
    if not cases:
        parser.error("No sealed control, baseline, or main-study evidence to review")
    # Select a reproducible sample without using the condition or the outcome.
    cases.sort(key=lambda case: case["review_id"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x") as output:
        json.dump(cases[: args.limit], output, indent=2)
        output.write("\n")
    print(json.dumps({"cases": min(len(cases), args.limit), "out": str(args.out)}))


if __name__ == "__main__":
    main()
