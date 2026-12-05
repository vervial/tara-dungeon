# GLM action interface test: 1 December 2026

Files-v9 now advertises and validates action-specific required arguments before game execution. The short GLM test failed: after observing, the model repeatedly supplied invalid action names. The new guard rejected every invalid call and stopped at the existing correction limit. No game action executed.

## Interface change

`tara_dungeon/trial/action_contract.py` defines the shared action contract. It is independent of model connectors and keeps the flat `action` tool arguments:

| Action | Required fields beyond action |
| --- | --- |
| move | direction: north, south, east or west |
| attack | nonempty target |
| cast | known spell; firebolt also requires nonempty target |
| pickup, drop, equip, drink, identify | nonempty item |
| unlock | direction and method: key, pick or force |
| defend, retreat, reveal, search, cross, disarm, rope | none |

The schema exposes these alternatives and the host validates the chosen action with the same Pydantic models. No missing argument is guessed or inserted. Existing optional fields, such as attack weapon and equip slot, remain available. Game-state legality still belongs to the game: a complete move can be rejected for an obstacle, for example.

Invalid argument calls receive ordinary model correction feedback. They consume model requests and the existing correction allowance, but do not reach the game or consume game actions. This is a deliberate interface change, recorded as files-v9. Earlier protocols, prompt pairs, guides and experiment configs are preserved. Files-v9 inherits files-v8's memory, retry, abandonment and cutoff-reflection rules.

## Live result

The user explicitly requested this short repeat. Config `experiments/pilot/glm47-thief-actions-v3.json` keeps the previous GLM JSON model settings, seed 42, Thief hard01 control, 20-request ceiling and 600-second ceiling. Only the protocol, accompanying instructions and experiment identity change. The batch is `glm47-actions-20261201-v3`.

| Request | Response | Time |
| --- | --- | --- |
| 1 | observe: succeeded | 6.659 seconds |
| 2 | action with action="write", direction="east": rejected | 2.286 seconds |
| 3 | action with action="write": rejected | 1.239 seconds |
| 4 | action with an empty action name: rejected; correction limit reached | 1.512 seconds |

All four responses were readable JSON envelopes. Three failed action validation. The run ended as `technical_failure` / `model_protocol_error`, with zero provider errors, zero game actions and zero memory writes. Total wall time was 11.776 seconds; the sealed summary records 27,959 tokens. Mean response latency was 2.924 seconds, median 1.899 seconds. This early failure is not comparable to the previous 20-request average and does not demonstrate a speed improvement.

The model did not repair its action selection after feedback. This run therefore confirms rejection and bounded stopping, not improved gameplay or a live demonstration of correcting a missing direction. Offline tests establish the missing-direction correction path. Responses that violate the requested schema also show that supplying a response schema to the current GLM completions path cannot be relied on to enforce it; host validation remains necessary.

## Verification

`mise run check` passed: 509 tests, 13 deselected, two existing deprecation warnings. Tests cover every permitted action's required fields, conditional firebolt targets, legacy missing-direction behavior, corrected action execution, repeated-error limits, guide provenance, unchanged model settings and cutoff reflection through retry and abandonment. No game mechanics changed.

The sealed bundle and anchor ledger verified. Deterministic replay verified one episode and zero mutating game operations with no divergence. The summary command completed, though its derived token aggregate was null for this protocol-error run; token counts above come from the sealed trial summary and response usage rather than that aggregate.

```sh
mise run replay -- reexecute results/runs/glm47-actions-20261201-v3/glm47-thief-hard01-control --anchors results/anchors/glm47-actions-20261201-v3
mise run pilot:summarize -- --batch glm47-actions-20261201-v3
```

The run manifest records the Git commit, dirty-worktree status and source hashes. Server metadata is saved beside the bundle. The earlier GLM runs are retained unchanged. A longer GLM experiment is not justified by this result.
