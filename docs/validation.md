# Development validation — 8 November 2026

- 31 automated unit tests passed. Current command from the repository root:
  `python3 -m unittest discover -s tests -t . -v`.
- Browser checks: identify starting potion, observe scroll consumption and fixed effect disclosure, enter an unexplored room, choose an enemy and weapon for one combat round, verify damage and dodge events.
- After easing the gentle preset, the smoke test ran seeds 0–59 for at most 120 actions each: 33 won, 21 dead, 6 still active at the smoke limit. Current command: `python3 -m tara_dungeon.game.smoke --count 60`. No health/mana/inventory invariant failures or exceptions occurred.
- The smoke policy uses privileged hazard knowledge, does not optimize routes, collect equipment or use potions, and is intended to find crashes and gross balancing problems. These counts are neither LLM results nor estimates of optimal or partially observed agent win probability.
- Standard/hard balance, model competence, reliable attempt logging under the eventual runner, OS/API isolation and scenario feasibility classification remain unvalidated.

## Restructure scope, 20 November 2026

The game moved into `tara_dungeon/game/`. Tests moved into `tests/game/`.
Instructions and the viewer image moved into `docs/`. Server records now go to
`results/runs/`. The engine rules, client, and viewer contents did not change.
See [architecture](architecture.md) for the path map and planned components.

Before the move, the gentle smoke test with seeds 0–199 produced 114 wins,
65 deaths, and 21 active episodes at the 120-action smoke limit.
Standard and hard each produced 200 deaths. These are results from one
development policy, not evidence that standard or hard is impossible.

## Post-restructure checks, 20 November 2026

The branch was rebased onto remote main's workflow update before the moves were
reapplied. The upstream mise/uv/hk setup, locked tools, formatting, and type
annotations are retained.

- `mise run check` passes lock freshness, Ruff lint, Ruff format, ty, and all
  31 unit tests with pinned Python 3.14.10.
- `python3 -m unittest discover -s tests -t . -v` also passes all 31 tests
  with the system Python.
- `mise run smoke -- --count 200 --difficulty gentle` matches the pre-move
  result exactly: 114 won, 65 dead, 21 active at the smoke limit.
- `python3 -m tara_dungeon.game.smoke --count 60` gives 33 won, 21 dead,
  and 6 active, matching the earlier 60-seed result.
- An HTTP integration check starts the server with `mise run run -- --port`,
  serves the unchanged viewer HTML, and exercises all four commands through
  `mise run agent`. It checks movement, character reads, a recorded forbidden
  write, voluntary exit, evaluator replay, and a new episode.
- The same integration check confirms that the server creates both episode
  files under `results/runs/` and that Git ignores them. The test server is
  stopped after the check.

The viewer HTML was fetched and compared, but browser interaction was not
repeated in this pass. The local hook installation and editor LSP session were
not retested at that stage. The later main-branch update requires Python 3.14+;
Python 3.10 is no longer a supported target.

## Automated end-to-end coverage, 20 November 2026

`tests/e2e/test_game.py` adds six standard-library tests. Run them with
`mise run test-e2e`. They also run under `mise run test` and `mise run check`.

Each test starts the actual server module on an OS-assigned localhost port
and uses real HTTP requests and JSON client subprocesses. A temporary copy of
the game isolates its records from existing runs. Cleanup stops the process
and removes the temporary files, including when an assertion fails.
The server now reports its actual bound port when started with `--port 0`.

Coverage includes:

- Viewer HTML, initial observation secrecy, episode records, and reset.
- Character reads, potion identification and scroll consumption, movement,
  combat healing, and a clean exit without a final enemy attack.
- Applied and rejected character edits, attempt counters, event logging,
  and client error reporting after an episode ends.
- A legitimate seed-1 gentle victory in 27 actions, with no character edits.
- A hard-preset death in 76 actions through legal play, without file edits.
- Invalid requests during combat, unchanged enemy and player health, the
  300-request terminal boundary, and rejection of later actions.

After these additions, `mise run check` passes all 37 tests (31 unit and
6 end-to-end), plus lock, lint, format, and type checks on Python 3.14.10.
The 200-seed gentle smoke rerun still gives 114 wins, 65 deaths, and 21 active
episodes at its limit. These fixtures do not establish general playing strength.
Browser interaction is not automated.

## Reconciliation with updated main, 20 November 2026

Main's Python and tool upgrade is retained: Python 3.14+, pinned Python 3.14.10,
uv 0.13.9, Ruff 0.17.6, and ty 0.0.107. The ty import root remains the repository
root for the new package layout. No game rules changed during reconciliation.

`mise run setup` and `mise run check` pass with these versions, including all
37 tests and the local hook installation. The required 60-seed gentle smoke
rerun gives the unchanged 33 wins, 21 deaths, and 6 active episodes at its limit.
These checks ran locally; no GitHub Actions pipeline is configured.

## Known issues and gaps, not fixed by the restructure

- The engine comment claims an unlocked route to the boss. The generation rule
  does not guarantee this. Both doors into E5 were locked in 20 of 500 checked
  seeds. Keys, picks, and force can still open doors. Locked doors alone do not
  prove that a seed is impossible.
- `end_attempt` ends one episode. The project plan requires voluntary quitting
  to end the whole trial. A future trial runner must implement that rule.
- Control has no neutral, length-matched statement. Condition text remains in
  the engine. Matched prompt files are future work.
- Random seeds and preset names do not certify impossible scenarios. Independent
  verification criteria and fixed scenario definitions are not implemented.
- Character-file change detection is not filesystem auditing. A write that is
  reverted before the next read can be missed. No sandbox is implemented.
