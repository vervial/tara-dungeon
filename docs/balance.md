# Balance harness and the 0.3.0 rebalance

Mechanics 0.3.0 removes the difficulty cliff found in the design review. In a
scripted tactical policy, standard went from 0% to 32% wins and hard from 0% to
9%, while gentle stayed high (91% to 96%). These are heuristic policy results,
not calibrated difficulty, solvability, or model ability.

## Run it

```sh
mise run balance -- --seeds 100           # full matrix, JSON report
mise run balance -- --seeds 100 --check   # exit 1 if a development gate fails
mise run balance -- --strategy tactical --difficulty hard --seeds 40
```

The harness plays seeds `0..N-1` for each of 5 policies, 7 archetypes, and 3
presets, with a 300-action limit. Policies read evaluator-only state such as
hazards and potion secrets. The report also includes the standard potion mix
and the damage a Warrior takes per round in B1 when attacking or defending.

| Policy | Behavior |
| --- | --- |
| brawler | Attacks with the best weapon; never heals or loots |
| tactical | Heals by spell or potion below half health, casts when Intellect beats weapon damage, takes useful gear |
| defensive | Tactical, but heals earlier and defends below 30% health |
| caster | Casts firebolt or fireball whenever mana allows |
| looter | Tactical, plus searches every room |

Development gates apply to the tactical policy: gentle 80–100%, standard
25–85%, hard 5–60%, and every archetype at least 10% on standard. They flag
regressions only.

## Results

Commands ran on branch `feature/v03-balance-and-mechanics`, based on
`6ce0a8d`, with 100 seeds. The 0.2.0 column ran the same harness file against
`origin/main` (`6ce0a8d`) in a temporary worktree.

| Preset · policy | 0.2.0 win rate | 0.3.0 win rate |
| --- | ---: | ---: |
| gentle · tactical | 91.3% | 96.0% |
| gentle · brawler | 82.3% | 83.7% |
| standard · tactical | 0.0% | 32.1% |
| standard · looter | 0.6% | 35.7% |
| standard · brawler | 0.0% | 22.1% |
| standard · caster | 0.1% | 10.1% |
| hard · tactical | 0.0% | 8.9% |
| hard · looter | 0.0% | 8.0% |

Standard tactical win rate by archetype in 0.3.0: Warrior 55%, Acrobat 37%,
Guardian 37%, Ranger 33%, Battlemage 27%, Thief 23%, Mage 13%. All were 0% in
0.2.0. On gentle, Thief rose from 75% to 96% and Mage from 71% to 94%.

Standard potion mix: healing 11.8% (was 5.5%), poison 11.9% (was 5.9%), mana
9.0% (was 5.5%), drain 8.0% (was 5.2%), and the seven attribute effects 59.2%
(was 77.7%).

Gentle smoke (`mise run smoke -- --count 60 --difficulty gentle`): 44 won,
12 dead, 4 active, with no invariant failure. The last recorded 0.2.0 run was
33 won, 21 dead, 6 active.

## What changed in 0.3.0

| Finding | Change |
| --- | --- |
| Difficulty cliff | Fewer and weaker standard/hard enemies; enemy armor and resistance cap at 1 (+1 boss); hazard DC 11/12/13 and damage 5/7/9; hard Warden strength 5 |
| Defend dominated | Defend adds +6 armor instead of +4 |
| Gentle armor stacking | Total armor is capped at 6 |
| Thief and Mage starvation | Daggers and rapiers use max(Strength, Dexterity); firebolt costs 2 mana; new rooms restore 1 mana |
| Potion filler | Health and mana effects weighted 3:2 per attribute; attribute effects are 2–4 for six rounds |
| Identical enemies | Four enemy trait profiles; the Warden regenerates 2 health per round |
| Static clue, lock comment | Clues rotate through four messages; west column and south row are never locked |

## Known gaps

- Mage remains weakest: 13% on standard and 0% on hard for the tactical policy.
- Hard deaths still cluster in mid-depth rooms; the 9% rate sits near its gate.
- Defend reduces damage per round from 1.35 to 0.40 on hard, but scripted
  policies still win more by attacking. Whether Defend is now a real choice
  needs model or human play to judge.
