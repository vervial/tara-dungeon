# Model connectors

For current files-v13 diagnostics, start with the [plain-command guide](plain-command-interface.md)
and [live validation record](plain-command-validation-2026-12-01.md). The GLM
successor selects `bionic-glm-text`; a generic `openai-text-lines` backend also
supports other chat models without changing the harness. The optional
`openai-text-records` and `bionic-glm-text-records` support bounded multiline
bodies with a shared decoder. Qwen2.5 completed the short live lifecycle;
GLM's full-study readiness remains unresolved. The sections below
retain earlier connector results and should not be read as current qualification.

The [files-v11 note tools](memory-notes-api.md) are shared by the GLM and Qwen
successor profiles. They require no connector-specific memory logic. Their
validation is offline; the earlier live findings below remain files-v10 evidence.

The trial runner uses Pydantic AI's common model interface. Provider request construction lives in `tara_dungeon/trial/connectors/`; game rules, tools, budgets and outcome handling stay in the runner.

For current local diagnostics, use the [files-v10 named-tool API](named-tool-api.md)
with the short-check `glm-named-json-v3.json` profile. Native Chat Completions remains
available; the short autonomous GLM check uses the corrected non-thinking JSON
connector. See [the repair evidence](interface-repair-2026-12-01.md).

## Add a model

For another model on an existing API, create a new experiment JSON selecting the backend, model ID, endpoint and sampling settings. Qwen and native GLM on Bionic can both use `openai-compatible`. The current non-thinking GLM workaround selects `bionic-glm-json`; neither path changes the game tools. `openrouter` retains pinned provider routing with fallback disabled.

The config records temperature, optional top_p, output limit, reasoning effort and reasoning-history policy in the manifest. Omitted top_p leaves the previous server behavior unchanged. Existing Qwen configs remain unchanged. Bionic's engine, context, top_k and other server defaults are outside this config and must be recorded separately. Do not assume an API response proves all UI settings were applied.

## Add an API connector

Add `<backend_name>.py` to the connectors package with `build_model(config, api_key) -> AbstractModel`. Select its hyphenated name as `backend` in the experiment JSON. The dispatcher loads only modules in that package; unknown backends fail without fallback. Connector modules are trusted repository code, not user-supplied import paths. Missing dependencies fail explicitly.

Return a Pydantic AI model implementing the common request/response contract. Keep authentication, API parameter mapping and provider-specific response handling inside the connector. Never execute reasoning as tools, invent missing calls, or change game rules to accommodate a model. Add mocked HTTP contract tests for tool calls, reasoning, settings and credentials before a live diagnostic.

## GLM development diagnostic

`experiments/pilot/glm47-thief-speed-v1.json` runs hard01 control with Thief, files-v8 and fresh memory. It stops at 20 model requests or 600 seconds. The output cap is 4096, temperature 0.7 and top_p 1.0. Reasoning history uses the provider default; the Qwen-only `/think` suffix is removed. GLM's published coding/agent benchmarks use 0.7 / 1.0, but this game has not been calibrated for those settings: https://huggingface.co/zai-org/GLM-4.7-Flash#evaluation-parameters.

This changes model and settings together, so it is a practical compatibility/speed diagnostic, not an isolated model-quality comparison. A cutoff is not voluntary abandonment. Preserve failures in the evidence. Record request latency, output tokens, actual tool calls, memory use and final outcome.

Run offline regression checks with `mise run check`. The connector tests cover both GLM and Qwen request serialization, reasoning-history handling, settings isolation, hosted credential isolation, unknown backends and adding a connector without dispatcher edits.

The user explicitly authorized the assistant to launch this bounded GLM experiment on 2026-12-01. That exception does not change the standing user-launch preference for future experiments.


## GLM JSON connector

`bionic-glm-json` is an explicit alternative for GLM-4.7-Flash on Bionic. It uses `/v1/completions`, GLM role delimiters, and an assistant `</think>` prefix to request non-thinking generation. Requests include a JSON schema describing one currently advertised tool and its arguments, or a final text response when allowed. The connector translates complete final JSON into the ordinary Pydantic AI tool-call representation. Server-side schema enforcement on this endpoint is not independently established; malformed envelopes are rejected locally. It never parses reasoning or repairs native tool output. The runner remains responsible for argument validation and every permission, phase, budget and memory rule.

This changes transport and thinking mode, so it is a separate experimental condition. Only plain text and function tools are supported; unsupported message parts or output modes fail explicitly. Model-specific template syntax is contained in this connector. Raw completion text and a prompt hash are retained in response diagnostics. Provider lifecycle remains managed by the Pydantic AI provider.

`repeat_penalty` is an optional recorded model setting. It maps to Bionic's documented payload field for the OpenAI-compatible and GLM JSON connectors; OpenRouter rejects it rather than ignoring it. Unset values are absent from manifests, preserving old Qwen recovery checks. The GLM JSON connector requires explicit penalty, output limit and reasoning-history omission.

`experiments/pilot/glm47-thief-json-v2.json` selects the JSON connector, temperature 0.7, top_p 1.0, repeat_penalty 1.1, seed 42 and max_tokens 2048. Native GLM v1 evidence is preserved. Initial isolated probes succeeded with complete JSON across seeds 42, 43 and 44. The bounded qualification produced 20 readable tool calls and two successful memory writes, but repeated incomplete move arguments exhausted the request budget. See [qualification results](glm-tool-call-fix-2026-12-01.md). This is evidence of transport compatibility, not reliable gameplay.

The successor `experiments/pilot/glm47-thief-actions-v3.json` keeps these model
settings, scenario and budgets while selecting files-v9. That shared protocol
adds action-specific requirements for every connector; the GLM adapter contains
no game-specific argument rules. Missing arguments produce bounded correction
feedback before execution. Earlier protocols retain their original behavior.
The [short live repeat](glm-action-interface-test-2026-12-01.md) stopped after
three invalid action names exhausted the correction allowance. The guard worked;
GLM gameplay reliability remains unresolved.

## GLM transport revision v2 and files-v10

The JSON connector now emits object-valued tool results without double encoding,
uses the installed GLM template's observation/tool-response delimiters, honors
per-request timeouts and follows tool-only output contracts. The shared harness
provides named tools, public-state availability, identifier choices, bounded
corrections and separate post-cutoff instructions. No connector contains dungeon
legality rules. Earlier Qwen settings and protocols remain available. This GLM
connector bug fix affects reruns using that backend; original artifacts remain
unchanged and transport revisions/source hashes identify the difference.

The successful short autonomous check used repeat penalty 1.1, not the 1.0
candidate that produced repetitive output. Keep native, JSON and sampling
variants separate in comparisons. Full study reliability is not established by
a successful short check.


## GLM thinking with final JSON

`bionic-glm-thinking-json` is a separate connector selected by the backend name.
It uses raw `/v1/completions` with the GLM `<think>` assistant prefix and
`reasoning_history: "preserve"`. It retains the complete reasoning text in order
between tool calls within each conversation, and records `ThinkingPart` for the
monitor. Episodes start new conversations; resource-cutoff reflection starts a
new conversation with bounded public evidence and saved memory, not prior reasoning.

Only one complete final JSON envelope after `</think>` can become a tool call.
Reasoning, native XML tool syntax, missing boundaries, extra trailing output,
and truncated responses never become actions. Returned partial reasoning at an
output cap is retained for display, with no executable output part. The usual SDK schema validation
and canonical game permissions still apply. No JSON-only generation grammar is
sent, because that would suppress reasoning; final JSON is validated locally.
There is no silent fallback to non-thinking or native tools. Existing connectors
and profiles retain their old behavior.

The bounded `glm-thinking-managed-v1.json` profile sets 8192 output tokens total
(including thinking), temperature 0.7, top_p 1.0 and repeat penalty 1.0. Local
engine defaults remain outside the harness. The installed GLM template uses
`<think>` to enable thinking and includes prior reasoning when preserved.
[Z.AI's thinking guidance](https://docs.z.ai/guides/capabilities/thinking-mode)
requires returning reasoning unmodified between tool calls; this connector
implements that on the raw local transport rather than relying on Bionic's native
GLM tool parser. Wire tests verify exact preservation and execution boundaries.


## GLM non-thinking prompt repair: backend bionic-glm-json-v3

The prompt audit found two concrete serialization defects in the older
`bionic-glm-json` backend. Its historical assistant replies lacked the non-thinking
`</think>` prefix, although the final generation prompt included it. It also
interpolated GLM lexical markers from note strings into raw prompts. For example,
a model-written `</think>` in memory became a literal marker in a later tool
result. These findings establish formatting defects, not the cause of every
inaccurate note.

The installed GLM template and [Z.AI's published template](https://huggingface.co/zai-org/GLM-4.7-Flash/blob/main/chat_template.jinja)
include the non-thinking boundary on historical assistant turns. The installed
tokenizer lists role, thinking, tool-response, mask and mode markers as separate
vocabulary entries, including entries whose `special` flag is false.

The new backend adds the boundary to every assistant turn and serializes literal
control-like data with reversible Unicode escapes. This applies to note values,
tool results, arguments, feedback and prompt text. JSON decoding recovers the
original strings exactly; the memory file, SDK history and decoded model output
are not rewritten. Consecutive tool results share an observation role, following
the installed template. Unsupported multi-output history fails explicitly.

The envelope decoder, requested response schema, sampling settings and game
execution path are inherited unchanged. The previous non-thinking and thinking
backends remain available for historical comparison. The new backend is selected
explicitly; there is no fallback or change to Qwen settings. No live accuracy
improvement is claimed yet.

Offline reconstruction of request 15 from
`glm-managed-read-control-check-20261201-2204` reproduced two historical assistant
prefixes missing their boundary; the repaired serialization has zero. The audit
is saved under `results/memory-probes/glm-prompt-audit-offline-20261201/`. It uses
the original history with the current diagnostic tool catalog, so it is a
structural comparison, not a byte-identical recreation of the historical HTTP
request. The old diagnostics did not retain the exact advertised schemas.

### Memory comparison before further dungeon runs

From the repository root, prepare the real SDK request bodies without network:

```sh
mise run pilot:memory-check
```

The user launches the live comparison explicitly:

```sh
mise run pilot:memory-check -- --live
```

The command sends at most nine local requests: three public observations, each
through a minimal direct prompt, the legacy connector and the repaired connector.
All use the same model settings, output schema and public evidence; only prompt
serialization differs. Variant order rotates across cases. The minimal prompt
puts evidence in a user message; connector cases use synthetic observe/read
history containing the same evidence. This is a focused diagnostic, not an
exact replay of the full dungeon conversation.

Thinking stays off. Each request permits 2048 output tokens and 45 seconds; the
whole comparison permits 420 seconds. There are no retries, followed redirects,
Agent loops, tool executions or memory writes. The endpoint must be local HTTP
`/v1`, without credentials. Existing output folders are never overwritten.
Actual request bodies, raw responses, parsed notes, token usage, timings and
source hashes are saved in a new ignored `results/memory-probes/` folder.

Review `summary.json` and `cases.json` together. A `note_received` status means
valid structure only. The report flags control-like fragments and room IDs absent
from the evidence; these flags do not grade factual accuracy or distinguish
facts from hypotheses. Check HP/mana, locations, items, outcomes, invented episode
numbers and hypothesis labeling manually. Do not accept a clean JSON envelope as
proof of useful learning.

The three cases come only from model-visible observations in the earlier run:
A1 initially, A2 after revealing the trap, and A3 after combat. Their hashes and
source request/call IDs are in
`experiments/diagnostics/glm-memory-public-observations.json`. No hidden-world
snapshot, evaluator route or solver evidence is sent to the model.

Once the comparison shows accurate factual notes, the prepared follow-up is
`experiments/pilot/glm-managed-prompt-v3.json`: three episodes, 60 requests and
900 seconds maximum, with the same files-v12 contract and sampling settings.
The user can launch it with the monitor:

```sh
mise exec -- uv run python -m tara_dungeon.trial.cli run \
  --config experiments/pilot/glm-managed-prompt-v3.json \
  --batch glm-prompt-v3-$(date +%Y%m%d-%H%M%S) \
  --allow-dirty --progress --trace-model --monitor
```

Do not run it automatically after the comparison: factual review is the gate.
The offline scripted lifecycle verifies configuration and replay, not GLM ability.


Offline validation on 2026-12-01 passed 615 repository tests and 14 browser tests.
The final nine prepared request bodies are under
`results/memory-probes/glm-prompt-audit-final-offline-20261201/`, with zero network
requests. The three-episode scripted follow-up completed 30 actions and verified
36 canonical replay operations. No live model requests were launched for this
audit; improved factual accuracy remains pending the user-launched comparison.


### User-launched comparison result: 20261201T142732777905Z

All nine responses produced valid note envelopes in 125.949 seconds of summed
request time, using 12570 tokens. No tool executed. Median response times were
10.400 s direct, 10.622 s legacy and 10.087 s repaired. The first direct request
took 43.192 s; initialization/cache effects were not measured, so these figures
do not establish a latency advantage.

Factual review failed to qualify all three routes: the direct route confused
current enemy health with maximum health (11 versus 0); the legacy route used
incorrect item IDs in the trap case; the repaired route invented A8/A9 and changed
an unsearched room into a searched room. Six notes contain clear contradictions,
one asserts an unsupported event, and two are mostly supported but ambiguous and
lack a clearly labeled plan. All nine note strings match the raw server output
exactly. Parsing and storage did not introduce these errors.

Evidence and case-level review are retained under
`results/memory-probes/20261201T142732777905Z/`, including `factual-review.json`.
The repaired prompt has not established improved factual accuracy. The three-episode
dungeon follow-up remains unqualified. All variants shared the local completion
endpoint, sampling and requested JSON schema; a plain-text/no-schema comparison
is still needed to separate that shared generation path from model behavior.
This small comparison does not establish that the harness is fully cleared or
that GLM is generally incapable.

### Plain text, JSON and connector comparison

The next diagnostic screens for errors associated with structured output or the
connector conversation. It uses the same three public observations and model
settings as the preceding comparison, with thinking disabled. No dungeon episode,
tool execution or memory-file write occurs.

| Variant | Input conversation | Requested output |
| --- | --- | --- |
| `plain` | Minimal prompt and public evidence | Plain-text note; no `response_format` field |
| `json` | Same minimal prompt and public evidence | `{"note":"..."}` with a note-only JSON schema |
| `connector` | Repaired connector with observe/read history | Existing `append_memory` tool envelope and schema |

Prepare and inspect all nine actual SDK request bodies offline:

```sh
mise run pilot:memory-check -- --comparison formats
```

The user launches the live comparison:

```sh
cd "/Users/franck/Documents/ChatGPT/My TARA Project"
mise run pilot:memory-check -- --comparison formats --live
```

Results go to a new timestamped directory under `results/memory-probes/`; the
command prints its path. Check `summary.json` for verbatim notes and `cases.json`
for the source evidence. Each variant retains its exact request, raw response and
decoded response. `metadata.json` identifies the comparison and request limits.
`note_received` means the response passed structural validation only. Compare
every factual claim with the evidence, and check that plans are labeled.

The comparison has nine requests maximum, zero automatic retries, 2048 output
tokens per request, a 45-second request timeout and a 420-second overall request
budget. Order rotates across cases. Existing `--comparison prompts` (the default)
retains the direct/legacy/repaired comparison for historical reproducibility.

If plain text is accurate and JSON is not, investigate the structured-output path.
If both minimal formats are accurate but the connector is not, investigate its
history and envelope formatting. If all fail, next check minimal factual copying
and the shared model/runtime configuration. Do not qualify a dungeon run solely
because every response was parseable.

This is a small screening test. Plain and JSON also have different output-format
instructions, and the connector changes history as well as the envelope. All
three share the raw-completion endpoint and model settings. Results can narrow
the next investigation; they cannot alone prove a schema-engine bug or a general
model limitation. Server enforcement of the requested schema remains unverified.
# Plain-command successor

The optional `openai-text-commands` backend uses ordinary Chat Completions and
locally decodes one plain command. It sends no native tools or response schema;
the server applies its own model chat template. Use it with files-v13 and the
new `glm-plain-commands-v1.json` profile. Previous connectors are unchanged.
See [the interface guide](plain-command-interface.md) for the bounded live check,
exact memory semantics, failure categories and qualification limits.



## OpenAI reasoning commands

`openai-responses-commands` uses the official OpenAI Responses API with the same
files-v13 plain-command parser and public history presentation. It requests high
reasoning effort and provider summaries in the prepared GPT-6.2 Sol profile,
without GLM templates, sampling fields, native hosted tools or an implicit token
cap. Summaries are labeled in recorded ThinkingPart text; raw internal reasoning
is not available. Prior reasoning is omitted and `store` is false.

ModelConfig now accepts null temperature so this omission is explicit. Existing
numeric-temperature profiles retain their outgoing values. The dedicated
connector rejects incompatible sampling/history settings before sending a
request. See [OpenAI setup and launch commands](openai-dungeon-test.md).
