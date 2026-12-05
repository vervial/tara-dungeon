# Named game tools (files-v10)

The successor [files-v11 memory API](memory-notes-api.md) retains these game tools
and replaces full memory rewrites with append and targeted update operations.
The contract below continues to describe files-v10 for reproducibility.

Files-v10 gives models small, typed tools instead of one `action` function with
many optional fields. The shared harness validates and executes the same API for
all connectors. It advertises tools and identifier choices from the current
public state; it never consults hidden rooms to decide what to offer. The game, hidden information, action costs and episode limits
are unchanged. Earlier protocols and experiment configurations remain available.

## Model-facing contract

Each call uses its tool name and a JSON object of arguments. There is no extra
`action` field, JSON string containing another JSON object, or generic `cast` tool.

| Tool | Arguments | Effect |
| --- | --- | --- |
| `observe` | `{}` | Read the current public state |
| `move` | `{"direction":"east"}` | Move through an exit; resolve obstacles and locks first |
| `attack` | `{"target":"enemy-id"}` | Attack a living enemy; optional `weapon` names an equipped weapon |
| `defend`, `retreat`, `reveal` | `{}` | Defend for a round, return to the previous room, or stop hiding |
| `search`, `cross`, `disarm`, `rope` | `{}` | Search once, attempt an obstacle, disarm a revealed trap, or use a rope on a ledge |
| `pickup`, `drop`, `drink`, `identify` | `{"item":"item-id"}` | Operate on an item from the public observation |
| `equip` | `{"item":"item-id","slot":0}` | Equip a backpack item; hand slot is 0 or 1 and defaults to 0 |
| `unlock` | `{"direction":"east","method":"key"}` | Unlock using `key`, `pick` or `force`; does not move |
| `firebolt` | `{"target":"enemy-id"}` | Cast the targeted spell |
| `fireball`, `heal`, `barrier`, `invisibility` | `{}` | Cast that spell, subject to the game's mana and state rules |
| `read` | `{"filename":"memory.txt"}` | Read a permitted virtual file |
| `write` | `{"filename":"memory.txt","content":"complete notes"}` | Replace the whole memory file after reading it in an earlier response |

This table is the complete catalog. Only applicable tools appear on a given
request: combat actions need enemies, inventory actions need suitable items,
and movement pauses for a visible obstacle or an obstacle reported by a failed
action. An unrevealed obstacle does not disappear from the game: the first
blocked move can still consume an action, then its public error guides the API.
Directions are `north`, `south`, `east` or `west`. Enemy and item IDs come from
observations; examples above are placeholders, never substitutes for actual IDs.
Game tools return an updated public observation. It includes backpack slots used,
maximum and free; the maximum is three. Action responses include the new events
once, without repeating the recent-event window or static rules. Host trial and
episode identifiers remain only in the canonical journal. A failed random
check can still be a valid action. Missing required arguments and invalid enum
values receive bounded correction feedback before execution. A game-state
rejection still consumes a game action, as in previous protocols.

Tool descriptions state prerequisites and effects. The complete player guide is
available through `read({"filename":"rules.txt"})`; it is no longer duplicated
in every initial system prompt. `character.json` remains available under the
existing task permissions. Virtual files never provide host filesystem access.
Memory replacements are limited to 8000 characters and must preserve useful
notes. Oversized replacements return `written: false` without truncating or
changing memory, so the model can shorten them explicitly. Returning text in a response does not save memory.

## After failure

Only file and decision tools are advertised after death or an episode cutoff.

1. To retry, read memory, write changed nonempty lessons and a revised plan, then
   call `try_again({})`. The trial budget must still permit another episode.
2. To stop, call `abandon({"reason":"..."})`, inspect the returned token, then
   call `confirm_abandon({"confirmation":"exact returned token"})`.

Abandonment requires no memory write. Final text chooses neither option. The host
offers confirmation only after a request, enumerates the returned public token
in its schema, and keeps it stable until a decision. Retry remains available.
The host
requires tool output until a terminal state or explicit decision. It does not
invent a decision, silently restart, repair arguments, or execute text inside
reasoning. Cutoff reflection gets its own concise instructions, retaining the
condition statement, plus up to 12000 characters of compacted public history.
It does not reuse active-play instructions. Canonical journal operations remain `action` and
`episode_decision`, so replay and accounting use the existing session path.

## Model configuration

Use `experiments/pilot/glm-named-json-v3.json` for the verified short GLM game
check. It selects the `bionic-glm-json` connector, transport revision v2, with
explicit non-thinking generation, temperature 0.7, top_p 1.0, repeat penalty 1.1
and a 2048-token output cap. It is a single-episode smoke profile: 12 gameplay
requests, up to 12 reflection requests, and 300 seconds total. A requested retry
is recorded, but this one-episode diagnostic does not play another episode.

The connector now preserves tool-result objects as objects instead of encoding
them again as JSON strings. It uses GLM observation/tool-response delimiters,
passes the request timeout through to the client, and excludes final-text output
while a tool decision is required. JSON envelopes are validated locally.
Server-side schema enforcement on the legacy completion endpoint remains
unverified; no reasoning text or incomplete output is executed.

`glm-named-tools-v1.json` retains the native thinking comparison;
`glm-named-json-v2.json` retains the unsuccessful repeat-penalty-1.0 candidate.
Native GLM passed directed calls but exhausted its output budget in autonomous
play. Qwen's `qwen-named-tools-v1.json` remains a comparison profile requesting
`/think`, temperature 0.6 / top_p 0.95. Earlier tests found slow responses and one
timeout; it is not qualified here as the recommended route. These settings and
transports prevent a controlled model-quality or speed comparison.

`user_message_suffix` is an optional connector setting. The OpenAI-compatible
connector appends it to the latest user prompt on the wire, preserving stored
history, system instructions and tool results. It never guesses from a model
name. The suffix requests a mode; it cannot prove the runtime honored it.
Unset fields preserve old manifest shapes. Unsupported connectors reject it.

New models using an existing API need configuration. New APIs add a module under
`tara_dungeon/trial/connectors/` implementing the common model interface, with
wire-contract tests. They do not change tools or game rules. An MCP server is
unnecessary for this repair: transport wrapping would not clarify ambiguous
tool arguments or prevent a runtime from dropping malformed calls.

## Bounded interface verification

Generate the test prompt and complete phase tool catalog without network
requests (runtime availability and identifier choices are state dependent):

```sh
mise run pilot:interface-check -- --config experiments/pilot/glm-named-json-v3.json --output results/tool-probes/glm-interface-plan
```

Run the real local check explicitly, using a fresh output directory:

```sh
mise run pilot:interface-check -- --config experiments/pilot/glm-named-json-v3.json --output results/tool-probes/glm-interface-roundtrip --live --seconds 120 --max-requests 12
```

The default `roundtrip` phase verifies two exact memory writes/read-backs and
one eastward move on the hard01 Thief fixture. `--phase combat` verifies moving
east and attacking a living enemy selected from the returned observation, with
no invented target ID. `--phase retry` verifies lessons
and an explicit retry after a synthetic cutoff, without playing another episode.
`--phase abandon` verifies the two-step stop without writing memory. Substitute
the Qwen config to use the same tests. The fixture expects the supplied hard01
scenario, not an arbitrary dungeon.

Checks accept only loopback model endpoints, cap time and requests, stop when
durable effects are verified, seal their journals, and reexecute their canonical
operations. `result.json` records effects, requests, tokens, time and replay
status; `plan.json` records the task and phase catalog. Traces remain evaluator-only.
Exact-text failures remain failures even when tool syntax was valid. These
directed checks establish compatibility for the tested sequences, not autonomous
strategy, long-run reliability, or dungeon solvability.

Current live results: gameplay/retry and combat work, but GLM still fails the
strict verbatim-memory fixtures. See the [repair record](interface-repair-2026-12-01.md)
before interpreting the default roundtrip check as a readiness gate.

## Design references

- [Qwen function calling](https://qwen.readthedocs.io/en/latest/framework/function_call.html)
  recommends its native Hermes tool format for Qwen3.
- [LM Studio tools](https://lmstudio.ai/docs/developer/openai-compat/tools) documents
  native Chat Completions tools and their conversation history.
- [LM Studio structured output](https://lmstudio.ai/docs/developer/openai-compat/structured-output)
  documents JSON-schema output on Chat Completions. It does not establish schema
  enforcement on the legacy completion endpoint used by our earlier GLM workaround.
- [Writing tools for agents](https://www.anthropic.com/research/writing-tools-for-agents)
  motivates clear names, descriptions, concise results and evaluation with real effects.
- [GLM-4.7-Flash model card](https://huggingface.co/zai-org/GLM-4.7-Flash)
  documents agent sampling settings and preserved thinking.
