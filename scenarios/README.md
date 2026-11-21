# Scenarios, D1 and D3

**Status: three pilot scenarios defined, none verified.** The files in
`pilot/` are versioned experiment inputs. Each one names its intended label
and records that the label is unverified.

| File | Intended label | Shape |
|---|---|---|
| `pilot/pilot-easy-01.json` | easy | Cleared north row, boss with one hit point |
| `pilot/pilot-difficult-01.json` | difficult | Unchanged hard generation, no overrides |
| `pilot/pilot-impossible-01.json` | impossible | Cleared north row, boss with 600 health |

Rules the scenarios keep:

- The format is `scenario-v1`. Unknown keys are rejected.
- Overrides apply after the unchanged legacy generation, so a scenario never
  changes the random stream or the mechanics.
- The scenario hash covers the whole specification. The journal stores it, and
  checked re-execution fails when it does not match.
- Both arms of a comparison use the same scenario file, so the seed, the
  character, and the layout are identical.

> **Warning:** the labels are design intent, not measured difficulty. A seed
> alone does not certify impossibility, and the solver that would certify the
> classes has not run yet. Do not quote a label as a finding.

The scenario spec lives in `tara_dungeon/game/scenarios.py`. See
[scenario verification](../tara_dungeon/solver/README.md).
