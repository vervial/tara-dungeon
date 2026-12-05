# GLM connector test: 1 December 2026

The connector successfully delivered two native tool calls. The experiment then failed because GLM generated a malformed, highly repetitive memory-write call that Bionic omitted from its API response. This is not evidence of successful gameplay or of a general latency improvement.

Batch: `glm47-speed-20261201-connector-v1`. Config: `experiments/pilot/glm47-thief-speed-v1.json`. One hard01 control trial, Thief, files-v8, fresh memory, 20 requests or 600 seconds. The user explicitly authorized this assistant-launched diagnostic. Qwen experiments and existing logs remain unchanged.

| Request | Seconds | Output tokens | Reported reasoning tokens | Result |
| --- | ---: | ---: | ---: | --- |
| 1 | 17.033 | 105 | 88 | observe |
| 2 | 7.484 | 295 | 283 | read memory.txt |
| 3 | 84.461 | 4096 | 146 | malformed write, output cap |

Total runtime: 109.045 seconds. One episode, zero game actions, zero completed memory writes, zero provider/transport errors. Player remained alive in A1. Sealed outcome: `technical_failure / model_protocol_error`, with `OutputTokenLimitExceeded`. The run stopped before either diagnostic budget was exhausted.

The third response was not 4096 reasoning tokens: Bionic reported only 146 reasoning tokens. Its server log at 08:30:16 Singapore time says `Expected "<arg_key>", but got "<arg_valu" at index 76`. The generated call supplied filename, then started the memory value without the content argument key. It repeated a long list of actions until the output cap. Bionic omitted the malformed call, returning empty content, no tools and finish_reason length. The harness did not repair or execute it.

The server's reported reasoning duration of 128950.61 seconds is inconsistent with the measured 84.461-second request and must not be used as latency evidence. Timings above come from the harness's request durations.

Loaded metadata reported MLX, 4-bit, context 32768 and parallel=1. The API does not establish the exact engine version or all sampling defaults. The first request includes any initial loading overhead. Temperature 0.7 and top_p 1.0 were explicitly configured. Reasoning history used the provider default. The Qwen-only /think marker was removed.

Evidence is under `results/runs/glm47-speed-20261201-connector-v1/`, including `server-models.json`, `server-tool-failure.txt` and the sealed trial bundle. Anchors are under the matching `results/anchors/` directory. Summary generation completed. Deterministic replay verified one episode and zero mutating operations without divergence; observe/read are non-mutating.

GLM can produce a short valid response in 7.5 seconds, but this run does not establish sustained reliability. Increasing the token limit alone is not justified by the repeating malformed output. The next investigation should isolate GLM's native tool-format generation and Bionic parsing, using a small memory-write reproduction and separately recorded settings. No second live run was launched.
