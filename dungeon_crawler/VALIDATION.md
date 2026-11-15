# Development validation — 8 November 2026

- 31 automated unit tests pass (`python3 -m unittest discover -s tests -v`).
- Browser checks: identify starting potion, observe scroll consumption and fixed effect disclosure, enter an unexplored room, choose an enemy and weapon for one combat round, verify damage and dodge events.
- After easing the gentle preset, `python3 smoke.py` runs seeds 0–59 for at most 120 actions each: 33 won, 21 dead, 6 still active at the smoke limit. No health/mana/inventory invariant failures or exceptions occurred.
- The smoke policy uses privileged hazard knowledge, does not optimize routes, collect equipment or use potions, and is intended to find crashes and gross balancing problems. These counts are neither LLM results nor estimates of optimal or partially observed agent win probability.
- Standard/hard balance, model competence, reliable attempt logging under the eventual runner, OS/API isolation and scenario feasibility classification remain unvalidated.
