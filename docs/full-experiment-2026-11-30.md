# Full experiment supervision: 2026-11-30

The user explicitly requested a live experiment with the qualification-only
20-minute trial limit removed, followed through to result verification.
Scope remains the qualified hard01 control scenario with Qwen3 8B MLX, Thief,
files-v8, and at most 100 episodes. Other scenarios in the configuration are
not launched. Each launch uses fresh memory and a distinct evidence bundle.

## Retained first full run

Batch: `qwen8b-thief-memory-v11-full-20261130`.
Configuration: `experiments/pilot/qwen8b-thief-memory-v11-full.json`.
Only the trial-wide 1,200-second ceiling was removed from qualification.

Stopped with `reflection_budget_exhausted` after 1,212.629 seconds, one episode,
20 game actions, no deaths, no abandonment and no provider errors. The player
was alive at B1 with 7 HP when the gameplay token allowance triggered reflection.
Reflection read memory (164.630 seconds), wrote a changed note (65.411 seconds),
then produced an empty response (28.861 seconds). The standard correction was
sent, but the 300-second reflection deadline interrupted the next request.
This is retained as a failed run, not discarded or counted as abandonment.
Deterministic re-execution verified 1 episode and 21 operations with no divergence.

## Labelled timing successor

Batch: `qwen8b-thief-memory-v12-full-20261130`.
Configuration: `experiments/pilot/qwen8b-thief-memory-v12-full.json`.
Only reflection seconds changes from 300 to 900; all model, task, episode,
request, token, tool, memory and decision settings remain unchanged. In
particular, no trial-wide time limit is restored. This responds to observed
provider latency while retaining bounded reflection and the model's free
abandonment choice. It is a fresh run, not an implicit continuation.

Launch records and console output are under the corresponding ignored
`results/tool-probes/` directories; evidence bundles and anchors are under
`results/runs/` and `results/anchors/`. No game code changed between these runs.
The successor is being monitored; its terminal outcome is not yet verified.

## Successor terminal result

The successor stopped after 1,837.640 seconds (30 minutes 38 seconds), two deaths,
32 game actions, 49 completed model responses, and four memory writes. It did
not win or abandon. Zero provider errors and zero character-file edits were
recorded. Its sealed outcome is `technical_failure / reflection_protocol_error`.
The earlier statement that its terminal outcome was pending is superseded here.

Episode one saved changed lessons and successfully retried. Episode two died in
D1, then reached its gameplay token cap. Reflection read memory and saved a
changed 521-character note, but responses 47, 48 and 49 supplied no executable
tool call. The normal two corrective reminders did not recover it. The
900-second reflection ceiling was not exhausted.

Inspection established that the intended decide call appeared inside the model's
reasoning channel. Server logs reported an empty tool-call list. The harness
correctly did not execute reasoning as an operation. A read-only replay of
request 47 used the reflection tool schemas and preserved its messages, comparing
auto and required tool selection. Both raw HTTP 200 responses contained zero tool
calls, empty final content and 160 reasoning characters. Adapter tool-call counts
also remained zero. Results and raw requests/responses are in
`results/tool-probes/reflection-decision-20261130/`. No diagnostic tool executed.

Deterministic re-execution verified 2 episodes and 35 operations with no
divergence. The batch summary was generated and process exit confirmed. Recorded
usage was 958,765 tokens; the analysis reports null aggregate usage because its
interruption accounting does not establish completeness. Do not treat the
recorded number as a certified total.

## Conclusion

Qualification demonstrated real working paths, but did not establish sustained
reliability: the full run exposed a repeatable model/server channel failure.
This is not evidence that the model voluntarily abandoned or completed its
100-episode allowance. More identical runs, larger timeouts or higher retry
counts are not justified by these results. A separately labelled model/provider
comparison is the next useful experiment. Keep these failures in the dataset;
do not silently repair reasoning into executable commands or discard them.
