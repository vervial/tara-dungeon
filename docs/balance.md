# Balance harness and mechanics tuning (0.3.0 -> 0.4.0)

Mechanics 0.4.0 simplifies the dungeon ruleset (13 actions, 4 attributes, 4
archetypes, 5 weapons, 3 spells, floor equipping, and 6 potion outcomes) while
preserving the difficulty curve introduced in 0.3.0. In the scripted tactical
policy over 100 seeds, gentle wins 95.0%, standard 69.8%, and hard 43.8%, and
every archetype now clears standard at 54% or better (Mage rose from 13% in
0.3.0 to 70% in 0.4.0). These are heuristic policy results, not calibrated
difficulty, solvability, or model ability.

## Run it

```sh
mise run balance -- --seeds 100           # full matrix, JSON report
mise run balance -- --seeds 100 --check   # exit 1 if a development gate fails
mise run balance -- --strategy tactical --difficulty hard --seeds 40
```

The harness plays seeds `0..N-1` for each of 4 policies, 4 archetypes, and 3
presets, with a 300-action limit. Policies read evaluator-only state such as
hazards and potion secrets. The report also includes the standard potion mix.

| Policy | Behavior |
| --- | --- |
| brawler | Attacks with the equipped weapon; never heals or loots |
| tactical | Heals by spell or potion below half health, drinks power buffs for the boss, casts when Intellect beats weapon score, floor-equips gear upgrades |
| caster | Casts firebolt or fireball whenever mana allows |
| looter | Tactical, plus searches every room |

Development gates apply to the tactical policy: gentle 80–100%, standard
25–85%, hard 5–60%, and every archetype at least 15% on standard. They flag
regressions only.

## Results (100 seeds)

Commands ran on branch `feature/v04-simplified-mechanics` with 100 seeds. Prior
0.2.0 and 0.3.0 measurements remain below for comparison; 0.4.0 results are not
directly comparable to 0.2.0/0.3.0 pilot trials because the rules and generation
stream changed.

| Preset · policy | 0.2.0 win rate | 0.3.0 win rate | 0.4.0 win rate |
| --- | ---: | ---: | ---: |
| gentle · tactical | 91.3% | 96.0% | 95.0% |
| gentle · brawler | 82.3% | 83.7% | 70.3% |
| standard · tactical | 0.0% | 32.1% | 69.8% |
| standard · looter | 0.6% | 35.7% | 71.3% |
| standard · brawler | 0.0% | 22.1% | 22.3% |
| standard · caster | 0.1% | 10.1% | 50.0% |
| hard · tactical | 0.0% | 8.9% | 43.8% |
| hard · looter | 0.0% | 8.0% | 45.3% |
| hard · brawler | — | — | 9.5% |

Tactical win rate by archetype in 0.4.0 (100 seeds):

| Archetype | Gentle | Standard | Hard |
| --- | ---: | ---: | ---: |
| Warrior | 92% | 66% | 33% |
| Ranger | 98% | 89% | 64% |
| Mage | 97% | 70% | 55% |
| Battlemage | 93% | 54% | 23% |

Standard potion mix in 0.4.0: heal 23.1%, poison 20.1%, drain 15.1%, mana
14.6%, power_down 14.2%, power_up 12.8%.

Gentle smoke (`mise run smoke -- --count 60 --difficulty gentle`): 36 won,
23 dead, 1 active, with no invariant failure (smoke uses a random-walk policy
that does not equip loot or drink potions).

## What changed in 0.4.0

See [v04-simplification-plan.md](v04-simplification-plan.md) for the complete
table. Highlights:

- Cut isolated subsystems (`invisibility`, `reveal`, `defend`, `barrier`,
  `rope`, `lockpick`, `disarm`, `ledge`, enemy `alertness` and `dexterity`).
- Reduced attributes from 7 to 4 (`strength`, `agility`, `vitality`,
  `intellect`), archetypes from 7 to 4, weapons from 10 to 5 (including an
  Intellect-scaling Staff), and spells from 5 to 3.
- Replaced dual hand slots with dedicated `weapon` and `shield` slots and
  enabled direct floor `equip`.
- Consolidated attribute potions into a universal `power` effect (+/−2..4 to
  Strength, Agility, and Intellect for 6 rounds) with Vitality saves on all
  harmful potions.

## Known caveats

- Scripted policies read hidden trap and potion secrets; real agents playing
  from public observations will win less often.
- Ranger leads slightly on standard (89%) and hard (64%) because Agility drives
  weapon damage, dodge, initiative, and trap checks together.
- Pilot bundles recorded under 0.2.0/0.3.0 remain playable in the replay viewer
  but cannot be pooled with 0.4.0 trials.
