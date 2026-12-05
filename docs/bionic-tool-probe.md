# Bionic tool-use diagnostic

This diagnostic captures the HTTP request and raw response, then compares the
response with the same model adapter used by the trial. It never executes a tool
or starts a game. Only the user launches live model calls.

## Start with three small calls

Keep the same model loaded in Bionic as for memory-v7, then run from the repository root:

```sh
mise run pilot:tool-probe
```

The default config is `experiments/pilot/qwen8b-thief-memory-v7.json`. The three
independent calls request `/think` with `auto`, `/no_think` with `auto`, and
`/think` with `required`. Each asks for a dummy `move(direction="east")` call.
The output cap remains 2048 tokens; each call has a 180-second client deadline
and no retries. A client timeout does not prove server generation has stopped.

The prompt markers request thinking modes; they do not prove the server honors
them. Record Bionic's loaded model, runtime version, thinking configuration,
and **actual loaded context limit** from its UI/logs. Pass that information with
`--server-context 'your observed settings'` to include it in the report. The
script does not infer a loaded context limit from a model's advertised maximum.

`--dry-run` captures request bytes but raises before HTTP sending. Use `--case
think-auto`, `--case no-think-auto`, or `--case think-required` for one call.
`--timeout 300` changes the client deadline. Output folders must be new.

## Replay the failing conversation separately

If the small tests work, replay request 75 without appending a mode marker:

```sh
mise run pilot:tool-probe -- --trace results/runs/qwen8b-thief-memory-v7-20261130-145414/qwen8b-thief-hard01-control/operations.jsonl --request-id 75 --case think-auto --preserve-messages --timeout 300
```

This reads only the saved model-facing messages. It does not resume the trial,
read the hidden world, or execute returned calls. Requests 76 and 77 can be
selected with `--request-id`. Add `--dry-run` for offline reconstruction.
Remove `--preserve-messages` and select `--case all` to repeat all three mode
requests against the long conversation; each then appends its mode marker.

Historical raw requests and tool definitions were not saved. The replay uses
the current files-v5 active-phase schemas and the selected config, so it is a
reconstruction, not a byte-identical historical replay. Use it only for requests
from an active episode; post-death tool availability differs. A short/long
difference suggests context or formatting issues but does not establish which.

## Read the output

Each run prints its directory under ignored `results/tool-probes/`. Each case has:

- `request.json`: exact outgoing HTTP body, including tools and generation settings.
- `request-meta.json`: URL, method, and body byte count; no authorization headers.
- `response.json`: raw response body before SDK/adapter parsing, including HTTP errors.
- `adapter-response.json`: parsed adapter response, if parsing succeeds.
- `summary.json`: raw/parsed call counts, finish reason, usage, duration, and errors.

The top-level summary compares all selected cases. Captures contain full prompt
and response text and belong with evaluator-only local evidence. Existing trial
bundles are never modified. No response file is expected for dry runs or failures
before the server responds.

Raw calls missing from the adapter indicate a parsing/interface problem. No raw
call puts the failure upstream of that adapter. Only `required` succeeding makes
automatic selection a suspect, not a proven general defect. Inspect call names
and arguments too: the summary compares counts, not executable validity.
A `length` finish indicates an output cap; `stop` with empty content and no calls
records the failure pattern. Do not treat prompt-marker acceptance as verified
thinking control, or one successful call as evidence of sustained reliability.

Offline regression checks use mocked HTTP responses, including a reasoning-only
blank response. No tests contact Bionic:

```sh
mise run test -- tests/trial/test_tool_probe.py -q
```

## Correction after investigating saved captures

The initial implementation omitted the dungeon system instructions when appending
a thinking marker to a trace. This affected the 2026-11-30 17:31 and 17:34 live
comparisons. It is fixed; new regression coverage checks HTTP message preservation.
`--preserve-messages` now also supports `--case think-required` for a comparison
that changes only tool choice. See [the investigation](bionic-investigation-2026-11-30.md)
for the confirmed server-side parser failure and separate token-count explanations.

For the new structured action interface, use `--game-tool --config
experiments/pilot/qwen8b-thief-memory-v8.json`. This selects the actual files-v6
active tool schemas and asks for one direct move call, still without executing
anything. It cannot be combined with trace replay. Trace replay supports files-v5
and files-v6 with their corresponding configs; do not mix historical protocols.
