# Interface repair: 1 December 2026

The short GLM gameplay-and-retry check now works through the shared named-tool
API. This establishes a working bounded environment, not reliable completion of
the dungeon or qualification for a full study. Strict verbatim-memory checks
still fail with the current GLM JSON profile; those failures are retained.

## Repairs

- Files-v10 replaces the broad action dispatcher with named, typed tools. Tools
  and identifier choices follow public state, including previously returned
  obstacle errors. Hidden traps are not disclosed by the tool catalog.
- Descriptions explain prerequisites and effects. Observations show backpack
  used/maximum/free counts; the three-slot capacity already existed in the game.
  Action results avoid repeating static rules and recent events.
- Reflection has its own concise instructions and explicit retry/stop tools.
  The model must call tools until an actual decision or terminal state. Retry
  still requires changed, nonempty saved lessons; abandonment does not.
- Confirmation is offered only after an abandonment request, with the returned
  public token enumerated in its schema. A pending request keeps its token
  stable. Retry remains available, so confirmation is never automatic.
- The GLM connector no longer double-encodes object-valued tool results. It uses
  the installed GLM template's observation/tool-response framing, honors client
  timeouts, and omits the final-text schema branch when tools are required.
- Oversized memory writes are rejected without silently truncating the file.
  The read-before-write and whole-file replacement rules remain enforced.
- A bounded interface-check CLI verifies actual durable effects and canonical
  replay. It does not execute partial output or tool-looking text in reasoning.

The connector revision is `bionic-glm-json-v2`. New tools are selected with
`files-v10`; older protocols and configurations remain available. The GLM
transport bug fixes affect reruns on that backend. No dungeon mechanics,
generation, adversaries, hidden-information boundary or action costs changed.
An MCP server was unnecessary. See the [API and design references](named-tool-api.md)
and [connector documentation](model-connectors.md).

## Verified short autonomous check

Profile: [glm-named-json-v3.json](../experiments/pilot/glm-named-json-v3.json),
non-thinking GLM, temperature 0.7, top_p 1.0, repeat penalty 1.1, 2048 output
tokens. The diagnostic allowed twelve gameplay requests, separate reflection
requests and only one episode. It did not attempt a full experiment.

| Measure | Observed |
| --- | --- |
| Total elapsed | 98.496 seconds |
| Model responses | 15 |
| Median response | 7.176 seconds |
| Longest response | 14.937 seconds |
| Game actions | 8 |
| Invalid game actions | 0 |
| Successful memory writes | 2 |
| Unread memory overwrite rejected | 1, then recovered |
| Character writes | 0 |
| Input/output tokens | 75,179 / 637 |
| Canonical replay | verified |

GLM moved A1 to B1 to C1 to D1, defeated enemies in B1 and C1, then saved lessons
and explicitly requested retry after the planned cutoff. The recorded outcome
is `timeout` with `stop_reason: episodes`, because the one-episode diagnostic
does not permit the requested next episode. It is neither a win nor a technical
failure. The initial instruction to save a plan before acting was not followed
consistently; instruction adherence and note quality remain model behaviors to
measure, not facts established by successful tool execution.

Evidence under `results/tool-probes/interface-repair-20261201/`:

- `autonomous-v5-verification.json` contains derived counts and replay status.
- `autonomous-runs/glm-autonomous-json-api-check-v5/` contains the sealed run.
- `autonomous-anchors/glm-autonomous-json-api-check-v5/` contains host anchors.
- `glm-autonomous-json-v5-config.json` records the effective configuration.

The later confirmation-availability refinement does not affect this gameplay
or retry sequence; abandonment is verified separately.

## Directed checks and remaining limits

The final directed combat check passed: move east, select the observed living
enemy ID and attack, three responses in 7.314 seconds, no rejected actions and
verified replay. Evidence: `glm-final-contract-combat/result.json`.

The strict roundtrip check failed despite two successful writes and a valid
move: GLM changed escaped newlines, punctuation and content instead of copying
the requested text. The strict retry fixture accepted a retry but failed its
exact-memory requirement. These are failures, not passes inferred from valid
JSON or accepted tools. Tests of the connector independently preserve multiline
strings, quotes and backslashes; the live model generated altered argument
values. The harness does not silently substitute intended text for model output.
Evidence: `qualification-final-contract.json` and its per-phase sealed journals.

The first abandonment check repeatedly supplied an incorrect confirmation.
After adding the public token to the available schema, a bounded check passed
in three responses, 14.398 seconds, with no game actions or file operations and
verified replay (`glm-confirmation-schema-check/result.json`). The final stable
token availability refinement passed in two responses, 6.235 seconds, with
verified replay (`glm-confirmation-final-check/result.json`).

Earlier native GLM directed checks passed, but autonomous native generation hit
its output cap. Repeat penalty 1.0 produced repetitive JSON memory output. Qwen
thinking checks included slow responses and a timeout; Qwen is not qualified as
the fast route. All earlier artifacts remain under the same evidence root.
Different transports and sampling settings prevent a controlled model ranking.

Server-side JSON-schema enforcement on the legacy completion endpoint remains
unverified. Local tool validation, phase checks, budgets and canonical replay
remain the enforcement boundary. Longer games, useful learning across episodes,
reliable verbatim copying and model-quality comparisons are not established by
these bounded checks.

## Reproduction and validation

Generate a plan without contacting a model:

```sh
mise run pilot:interface-check -- --config experiments/pilot/glm-named-json-v3.json --output results/tool-probes/new-interface-plan
```

For a short live compatibility check, use a fresh output directory and add
`--live --phase combat --seconds 60 --max-requests 4`. The default `roundtrip`
phase deliberately retains strict copying assertions and currently fails for
this GLM profile; it must not be used as evidence of a passing memory contract.
Only loopback endpoints are accepted. No run is left running by this repair.

The required `mise run check` covers lint, formatting, type checks, lockfiles,
hygiene and 557 tests (13 browser tests deselected). The work is on
`feature/model-connectors-glm`, based on `b07440238c2407616d197a162cd035b2b4822c06`,
with preexisting uncommitted work preserved. Manifests record source provenance;
the commit alone does not identify the dirty working-tree implementation.
