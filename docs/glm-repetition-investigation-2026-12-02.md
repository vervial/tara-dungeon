# GLM repetition investigation — 2 December 2026

The recorded GLM failure was a loop inside one generated reasoning response,
followed by an output-token cutoff. The brevity instruction and harness response
cap have been removed. This report distinguishes the original offline audit from
the subsequently authorized live comparisons; neither isolated completion nor
passing software tests establishes reliable dungeon play.

## Original offline investigation

This portion records work before the user authorized the bounded autonomous live
session. Statements about no live calls or model changes refer to that phase.

### What the recorded run establishes

Batch `glm-thinking-v4-20261202-071352`, trial `glm47-thief-hard01-control`, ended
in 79.252 seconds with one observation, zero game actions and two model requests.
The first response returned `observe` in 2.072 seconds. The second took 77.067
seconds and used all 4096 output tokens without a closing thinking boundary or
final command. The runner correctly rejected truncated output, but classified
that inability to produce a command as a technical failure.

The second response began by misreading backpack capacity and item IDs. It then
repeated `It lists:` and an invented item description 74 times each. The repeated
text is in one raw provider completion, not a series of harness retries. Omitting
prior thinking therefore did not prevent this loop.

The supplied data was consistent: capacity three, three carried items (`i3`,
`i4`, `i5`), and separate ground loot (`i51`, `i52`, `i53`). The response invented
other counts and IDs. Input usage was 3038 tokens; the loaded model context was
32768, so the observed 4096-token output cutoff was not context exhaustion.

Evidence remains in the sealed bundle under `results/runs/`. The offline audit
is `results/interface-checks/glm-repetition-audit-20261201T232256Z/audit.json`.
That audit includes prompt/template hashes, raw public capacity and inventory
IDs, and repeated-line counts. Its raw engine capacity is the integer 3; the
model-facing observation expands it to used=3, maximum=3, free=0.

### Template and runtime checks

The exact failed wire prompt matches the installed tokenizer's text-only template
when rendered with the runtime's Jinja whitespace settings. Four additional
thinking/non-thinking and preserved/cleared-history combinations match too. The
installed template SHA-256 is
`d63ad536c3c81880043e22ec7fd08db42b4d8fb7c89c7138bc562bfa25281375`.
This rules out a mismatch in those tested prompt boundaries, not every possible
runtime defect or unsupported input. The project environment has no Jinja
package; this offline comparison used the existing runtime's Python/Jinja and
loaded no model weights.

The runtime 1.15.2 manifest points to MLX package `app-mlx-generate-mac26-arm64@44`.
Its `glm4_moe_lite` implementation defaults to sigmoid scoring and calls sigmoid
on float32 gate inputs. The published llama.cpp softmax/sigmoid bug therefore is
not established as the cause here. No runtime or model files were changed.

The model is the installed `lmstudio-community/GLM-4.7-Flash-MLX-4bit`. The
read-only local model endpoint reported a loaded instance with context 32768 and
parallelism one. Quantization or runtime numerical behavior remains a hypothesis;
we did not compare precisions or engines and do not claim that 4-bit caused this.

### Changes prepared

- Removed the three-sentence/80-word instruction and all requests to think briefly.
- Made it explicit that plain-command formatting applies after reasoning, to the
  final answer. Reasoning itself is not subject to the final-answer format rule.
- Added an inventory summary line showing the public used/maximum/free capacity
  and distinguishing ground loot from carried items. Structured evidence and
  stored notes remain intact; this does not provide a strategy or choose an action.
- Created `glm-thinking-commands-v5.json`, with preserved reasoning history and
  repetition penalty 1.0. Temperature remains 0.7 and top-p remains 1.0.
- Allowed the thinking connector to omit `max_tokens` when configured as null,
  without falling back to 1024. V5 has no harness-imposed response-token cap or
  separate thinking budget. Bionic defaults, finite context and existing
  operational time/request ceilings still apply.

The raw thinking connector is now transport `bionic-glm-thinking-text-v3`.
Historical profile files and run bundles are preserved. Re-running an old profile
with new connector code is not a replication of the original software revision.
Non-thinking connectors retain their response-token behavior.

Z.ai recommends preserved thinking for multi-turn agentic tasks and publishes
0.7/top-p 1.0 for Terminal/SWE benchmarks. Its reported benchmark budgets differ
from this local diagnostic; these settings do not establish equivalent results.
Sources: [GLM model card](https://huggingface.co/zai-org/GLM-4.7-Flash#evaluation-parameters),
[thinking guidance](https://docs.z.ai/guides/capabilities/thinking-mode).

Unsloth's local GLM guide recommends disabling repetition penalty or using 1.0,
and describes the earlier llama.cpp routing fix. This is useful baseline guidance,
not evidence that a penalty of 1.1 caused the MLX failure. The older non-thinking
one-prompt success with 1.1 did not qualify it for thinking workloads.
Source: [local GLM guide](https://unsloth.ai/docs/models/tutorials/glm-4.7-flash.md).

### Verification planned at the end of the offline phase

The precise cause of the loop is not established offline. A targeted live check
should revisit the same initial observation before another dungeon experiment.
Inspect whether it returns a complete, available command, whether its stated
inventory facts match the supplied state, and whether repetitive text returns.
Keep the raw response, prompt, settings and timing. A single successful response
would establish only that case, not reliable long-run behavior.

If it still loops, compare one factor at a time: repetition penalty, preserved
history, then the same prompt on another installed precision/runtime if available.
Do not change all settings and attribute success to one of them. The current v5
is a corrected baseline, not a causal ablation. Only the user launches live checks.

Validation: `mise run check` passed all gates and 743 tests (14 browser tests
excluded; two existing SDK deprecation warnings). The new regressions verify no
brevity instruction, no hidden token-cap fallback, preserved reasoning, exact
final-command parsing, truncated-output rejection and public-only inventory
summaries. V5 preflight issued zero network requests. The template audit also
issued zero network requests. `git diff --check` passed. No browser code changed.

## Authorized live investigation

The user subsequently authorized autonomous work, including live experiments,
for at most one hour. The session began at 07:31:52 Singapore time on 2 December;
the stop deadline is 08:31:52. That permission applies to this session and does
not replace the usual user-launched-run preference.

### Controlled prompt comparisons

The diagnostic replays the recorded v4 request-2 prompt without executing any
game commands. It records the exact HTTP body, streamed response and timing.
All cases use temperature 0.7, top-p 1.0 and seed 42, with no `max_tokens` field.
The diagnostic stops after 180 seconds or twenty repeats of a long line. These
evidence-collection stops are not production reasoning limits or substitute
actions. The original-prompt cases deliberately retain historical instructions
to isolate the penalty change; current experiment prompts remove brevity.

| Model / prompt | Repetition penalty | Result |
| --- | --- | --- |
| 4-bit, exact original prompt | 1.0 | Completed `identify i5` in 4.414 s, 245 output tokens |
| 4-bit, same original prompt | 1.1 | Stopped at 180.001 s with no final command; several lines repeated over 280 times |
| 4-bit, same original prompt, repeat | 1.0 | Completed `move south` in 14.039 s, 830 output tokens |
| 4-bit, brevity removed, past reasoning omitted | 1.0 | Completed `identify i5` in 9.936 s, 516 output tokens |
| 4-bit, brevity removed, first response reasoning retained | 1.0 | Repeated-line stop at 133.271 s, no final command |
| 6-bit, identical preserved-reasoning prompt | 1.0 | Completed `read rules.txt` in 14.796 s, 622 output tokens |

The first comparison's request bodies differ only in repetition penalty. The
last comparison's bodies differ only in model identifier. This implicates the
penalty and suggests sensitivity to quantization/runtime behavior on these
prompts. It does not identify a universal cause or qualify either configuration
for reliable long runs. Seeded generation was not identical across repeated
requests; server defaults beyond the explicit request fields were not fully
audited. Streaming probes and non-streaming trials are different test paths.

The official 6-bit artifact was downloaded from
[LM Studio Community](https://huggingface.co/lmstudio-community/GLM-4.7-Flash-MLX-6bit).
Its model configuration differs from the installed 4-bit artifact only in
quantization bits; their tokenizer chat templates have the same hash above.
The runtime remains M5 MLX 1.15.2, package `app-mlx-generate-mac26-arm64@44`.
The new model is loaded as `glm-4.7-flash-6bit-mlx`, context 32768, concurrency one.
The 4-bit files remain on disk; its loaded instance was unloaded to make room.
The 6-bit download occupies 24,357,127,690 bytes. Qwen was left unchanged.

[LM Studio's GLM page](https://lmstudio.ai/models/zai-org/glm-4.7-flash) lists 6-bit
and 8-bit MLX sources and disables repetition penalty. Its sampling preset differs
from Z.ai's benchmark settings; this investigation did not silently substitute
that preset or claim equivalent benchmark conditions.

### Completed initial gameplay comparisons

The 4-bit v6 trial (`glm-thinking-v6-autonomous-20261202-0739`) used omitted past
reasoning. It ended after 187.504 seconds with zero game actions. One response
mixed prose with `search`, which the strict parser correctly rejected; the next
request reached the episode deadline. Reflection selected abandonment on the
false premise that 300 actions had been used, although the supplied state said
zero. This was mechanically allowed between episodes, not evidence of a sound
impossibility judgment. No partial output was returned for the cancelled request,
so its delay is not classified as a confirmed repetition loop.

The 6-bit v1 trial (`glm-thinking-6bit-v1-autonomous-20261202-0748`) completed two
save/retry phases in 519.300 seconds, with five game actions across two episodes,
18 initiated requests and 16 completed responses. Completed-response latency
was median 24.831 seconds and maximum 73.968 seconds. Both episodes remained in
A1 until their 180-second gameplay deadlines. It saved inaccurate lessons that
inventory or uncollected loot prevented leaving; these notes were preserved
exactly, not corrected by the harness. One invalid item ID and one unavailable
reflection command were rejected. There were no provider errors or character
edit attempts. Reported usage excludes unfinished cancelled generations.

Both bundles are sealed and pass canonical re-execution: v6 has one episode and
two replayed operations; 6-bit v1 has two episodes and nine replayed operations.
This validates execution and recording, not model competence or notebook truth.

### Public API clarifications and follow-up profiles

The public move description and `rules.txt` now explain that uncollected loot
and a full backpack do not block movement. Drinking consumes a carried potion
and frees its slot; it does not require an empty slot. Exit difficulty describes
the unlocking check, not the danger level of the destination. Collecting all loot
or visiting every room is unnecessary for victory. These statements match the
existing engine; no mechanics, route hints, forced actions or memory repairs
were added.

`glm-thinking-6bit-v2.json` tests those clarifications with one gameplay episode
allowed up to 600 seconds and 36 requests, then the existing reflection ceiling.
The total operational ceiling is 780 seconds. V1's running process used its
original imported descriptions; the clarification applies to the subsequent v2
process. `glm-thinking-6bit-v3.json` is a one-factor comparison that omits past
reasoning while continuing to generate unrestricted reasoning on each response.
All historical profiles and bundles are retained.

Evidence is under `results/interface-checks/glm-autonomous-investigation-20261202/`
and the individual `glm-repetition-live-*` directories. The former contains the
diagnostic script, collected probe summaries and model/runtime inventories.
The revised source passed `mise run check`: 743 tests passed, 14 browser tests
excluded, with the two existing SDK warnings. V2 offline preflight issued zero
network requests. No browser code changed.

### Preserved-history follow-up result

The clarified-API v2 trial (`glm-thinking-6bit-v2-autonomous-20261202-0757`)
was stopped by the operator at 279.642 seconds after 11 game actions, all in A1.
It repeatedly picked up and dropped the same lockpick. Several stale item IDs
were rejected before execution. In request 10, the response first described the
current backpack correctly, then reverted to an older inventory and selected an
item no longer carried. This supports testing history handling; it does not
establish that preserved thinking alone caused the error.

The saved outcome is `technical_failure / interrupted`, explicitly reflecting
the operator stop, not a spontaneous model error, death or timeout. The sealed
bundle passes canonical re-execution (one episode, 11 replayed operations).
The originally configured 600-second gameplay allowance was not exhausted.

### Omitted-history follow-up and remaining limits

The v3 comparison (`glm-thinking-6bit-v3-autonomous-20261202-0801`) retains
thinking on each response but omits earlier reasoning from subsequent prompts.
It reached A2 after 317.9 seconds and B2 after 546.1 seconds, with 17 game actions
at that point. It crossed the A2 obstacle after a rejected move. The engine
rejection was legitimate hidden-obstacle feedback, not a parser failure.
Other responses concatenated two commands or repeated an unavailable search;
those were rejected without executing a substitute. Inventory cycling remained.
This is progress beyond the preserved-history trials, not reliable gameplay or
a demonstrated win. Different trajectories and operator-stop horizons prevent
interpreting the comparison as a controlled win-rate estimate.

V3 finished in 656.193 seconds with one episode, 17 actions, 25 initiated model
requests and 24 completed responses. Completed-response latency was median
23.5985 seconds and maximum 66.726 seconds. Gameplay ended at the 600-second
deadline; reflection saved a note and selected `try_again`. The configured
one-episode ceiling then stopped the trial. The note incorrectly claimed an
action-budget cutoff and failure to identify the green potion, although the
cutoff was elapsed time and identification succeeded. Storage preserved the
model's words exactly. This is not accurate learning. There were zero provider
errors and zero character edits. The sealed bundle passes canonical re-execution
with one episode and 19 replayed operations.

The prepared `glm-thinking-6bit-v4.json` adds a short task-prompt clarification of
existing public rules: loot collection is optional, inventory does not block
movement or drinking, and current observations override stale plans. This is an
explicit prompt variant with the other v3 settings unchanged. It was not launched
within this session and has no live qualification. Do not present it as a fix.

No 100-episode experiment is qualified by this investigation. The harness rejects
invalid commands, records genuine actions and preserves notes; it cannot guarantee
accurate reasoning, useful lessons or a correct impossibility judgment. There is
no automatic fallback move, rewritten notebook, forced brief reasoning or new
production repetition cutoff. The diagnostic's stopped generations do not become
game actions.


### Local model state

The 6-bit model is installed at
`~/.lmstudio/models/lmstudio-community/GLM-4.7-Flash-MLX-6bit` and the diagnostic
profiles target the explicit identifier `glm-4.7-flash-6bit-mlx`. The 4-bit model
files are retained. Runtime selection and Qwen settings were not changed.
To load the 6-bit artifact again after its idle unload:

```sh
~/.lmstudio/bin/lms load 'glm-4.7-flash-mlx@6bit' \
  --identifier glm-4.7-flash-6bit-mlx --context-length 32768 --parallel 1 --ttl 3600 --yes
```

To restore the original loaded GLM variant, unload the 6-bit instance and load
`glm-4.7-flash-mlx@4bit` under identifier `glm-4.7-flash-mlx` with the same context
and parallelism. Do not infer precision from the model family display name.


### Final directed interface check

The unrestricted-thinking 6-bit v3 roundtrip passed in 62.507 seconds with five
model requests. It observed, moved east, appended the specified note, revised only
that note, and read the notebook back. Every check passed: original-note
preservation, exact final text and readback, successful changes, version handling,
expected game effect, no game rejection and no character write. Canonical replay
was verified. Evidence: `results/interface-checks/glm6-thinking-roundtrip-20261202/`.

This qualifies those directed operations on this local configuration. It does
not establish factual accuracy of self-authored notes or autonomous dungeon
competence. All diagnostic processes finished before the authorized deadline.
The newly downloaded 6-bit instance was left loaded; both it and Qwen were idle
at the final check. No further experiments are scheduled.
