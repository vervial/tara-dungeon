# GLM tool-call fix: 1 December 2026

The new opt-in GLM connector avoided the malformed native tool-call failure in a 20-request qualification. It produced two successful memory writes. GLM still failed to make sustained game progress and exhausted the request budget; this is a transport improvement, not a successful gameplay experiment.

## Change

`tara_dungeon/trial/connectors/bionic_glm_json.py` requests non-thinking JSON through Bionic's `/v1/completions` endpoint and translates complete responses into the harness's existing tool interface. GLM's template syntax stays inside this connector. Qwen configuration and the existing native OpenAI-compatible connector remain available.

The connector rejects malformed envelopes, duplicate keys, unknown tools and trailing text. Output stopped by the token limit never becomes an executable call. Argument validation, permissions, memory rules, game decisions and budgets remain with the existing harness. The connector neither guesses omitted arguments nor repairs native XML. Requests carry a response schema, but server-side enforcement on this endpoint was not independently established.

`repeat_penalty` is now an optional recorded setting. The new config uses temperature 0.7, top_p 1.0, repeat_penalty 1.1, seed 42, a 2048-token response limit and omitted reasoning history. The explicit non-thinking prefix and transport change make this a separate experimental condition from native GLM v1 and Qwen.

## Evidence

Isolated native-format probes remained unreliable: temperature zero and format hints did not resolve the broken write, and native generation with penalty 1.1 succeeded for only two of three sampled seeds. Three isolated JSON-completion probes at seeds 42, 43 and 44 produced readable write calls. These probes did not execute game tools. Artifacts are retained under `results/tool-probes/glm-fix-20261201/`; reconstructed prompts were not byte-identical to the original failed request.

The user-authorized bounded qualification used `experiments/pilot/glm47-thief-json-v2.json`, Thief, hard01 control and files-v8. The batch is `glm47-json-fix-20261201-v2`, trial `glm47-thief-hard01-control`.

| Measure | Observed result |
| --- | --- |
| Model responses / readable tool calls | 20 / 20 |
| Malformed transport responses / provider errors | 0 / 0 |
| Successful memory writes | 2 |
| Writes correctly rejected for missing fresh read | 2 |
| Game action requests | 13 |
| Move requests missing direction | 8 |
| Mean / median request latency | 8.425 / 7.037 seconds |
| Minimum / maximum request latency | 1.279 / 17.287 seconds |
| Total wall time | 168.805 seconds |
| Input / output tokens | 240,343 / 1,060 |
| Outcome | Technical failure: `reflection_trial_budget_exhausted` |

GLM moved once, searched and crossed a trap, then repeatedly requested `move` without a direction. The existing action schema makes direction optional because different actions need different fields; the connector preserved that schema. Game validation rejected incomplete moves. This is a remaining model/interface problem, not evidence that JSON parsing failed. No win, death or voluntary abandonment occurred.

The trial-wide 20-request cap prevented the cutoff reflection reserve from starting. Increasing that cap would not fix the repeated missing arguments. Late requests took roughly 12–17 seconds despite short output, so speed is also not fully resolved. Timing cannot be attributed solely to the connector because thinking and sampling settings changed together.

## Validation

`mise run check` passed: 467 tests passed, 13 deselected. Contract tests exercise HTTP payloads, exact tool schemas, history and instruction handling, malformed/truncated output, phase restrictions and real Pydantic AI argument validation. Existing Qwen and native GLM serialization tests passed.

The sealed bundle was summarized successfully. Deterministic replay verified one episode and 13 game operations with no divergence:

```sh
mise run replay -- reexecute results/runs/glm47-json-fix-20261201-v2/glm47-thief-hard01-control --anchors results/anchors/glm47-json-fix-20261201-v2
mise run pilot:summarize -- --batch glm47-json-fix-20261201-v2
```

Evidence is retained in the ignored run, anchor and summary directories. Native GLM v1 results remain unchanged. This small qualification does not establish general reliability or justify a full experiment yet.
