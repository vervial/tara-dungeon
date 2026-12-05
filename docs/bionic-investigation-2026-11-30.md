# Bionic missing-call investigation, 2026-11-30

The original requests 75–77 attempted game actions. Bionic rejected malformed
tool-call arguments and omitted those calls from its HTTP responses. This was
neither voluntary abandonment nor a tool call lost by the Python adapter.

## Failure evidence

Bionic's local server log at
`~/.lmstudio/apps/bionic/server-logs/2026-11/2026-11-30.1.log` records parsing
failures at 16:13:14, 16:14:21, and 16:14:52 Singapore time (lines 221197,
221623, and 222052). The request-76 diagnostic reproduces it at 17:29:30
(line 223174). The error says it expected an object opening brace but found a
quote, and explicitly says the tool call will be omitted from the response.

The model generated this native tool-call payload (east for requests 75–76,
south for request 77):

```json
{"name":"action","arguments":"{\"action\":\"move\",\"direction\":\"east\"}"}
```

The advertised schema instead requires an object with a `command` string:

```json
{"name":"action","arguments":{"command":"{\"action\":\"move\",\"direction\":\"east\"}"}}
```

These examples describe the native generated payload before OpenAI-compatible
HTTP serialization. The latter normally serializes the arguments object into a
string; the fault here happened earlier, inside Bionic's native tool parser.
The model attempted a call with the wrong structure. The server's omission made
that look like a reasoning-only normal stop to the harness. The saved raw HTTP
response is downstream of this parser, not raw model-generated token text.

## Two distinct token-count changes

The installed Qwen3-8B tokenizer chat template finds the last user query and
retains assistant reasoning only after that query. The original retry feedback
is rendered as a new user message, so earlier reasoning disappears from the
rendered input even though the JSON conversation grows.

Offline rendering of the captured requests with the installed template/tokenizer
retained 13 reasoning blocks for request 75 and zero for request 76. It counted
19,975 and 16,617 tokens, respectively, versus Bionic's reported 19,948 and
16,601. The small differences mean this is not an exact reproduction of Bionic's
rendering/token accounting, but it directly demonstrates the history-stripping
mechanism. It does not require context truncation to explain the drop.

The later 16,601-to-12,047 drop had a different cause: a bug in our diagnostic.
Appending a fresh `ModelRequest` without its instructions caused Pydantic AI's
direct-request adapter to omit the initial 21,572-character system prompt.
The captured JSON comparison proves that removing that first system message and
appending `/think` are the only message differences. The comparison between
`auto` and `required` still used matching inputs, but those inputs lacked the
dungeon task. Those successes cannot establish a fix for the intact trial.

The diagnostic now carries instructions onto the appended request. A regression
test checks the outgoing HTTP messages, not just the internal message objects.
`--preserve-messages` also works with `think-required`, enabling a tool-choice-only
comparison without appending a marker. No trial adapter or experimental protocol
was changed.

## Context and validation

A read-only query to Bionic's `/api/v1/models` reported the loaded `qwen3-8b-mlx`
instance using the MLX engine with a 40,960-token context and parallel=4. This is
current state, not independent proof of the historical load settings. No new
model generation was needed for this investigation.

Evidence excerpts, the exact wire comparison, and the offline token audit script
are saved under ignored `results/tool-probes/investigation-20261130/`.
Historical captures and trial bundles were not modified.

## Next implementation choice

The immediate issue is the fragile nested JSON action interface. A new versioned
protocol could expose structured action fields instead of a JSON string inside
`command`, reducing the opportunity for this particular mistake. That remains a
proposal, not a verified fix. Preserve the old protocol for comparison.

Alternatively, a targeted retry could explicitly explain the required wrapper,
but the ordinary HTTP response alone does not expose Bionic's parser error.
Increasing generic retry counts or forcing `required` is not established as a
solution by these results. Do not silently repair malformed calls in the
research harness, since that changes what model behavior is being evaluated.
