# RoboVillage

**Metallic Village** - an autonomous robot-colony simulation: a "digital terrarium" in pixel-art.
Robots with emotions (a three-chemical CCC), rule DNA, a decaying spaceship to keep alive, and two
competing governments. Watch whether the colony finds an equilibrium - or fails. There is no safety net.

## Layout
| folder | contents |
|---|---|
| `metallic_village/` | the game, the lab (experiment runner) and the tests |
| `docs/` | `HANDOVER_0002.md` (**start here**), `design_doc.md` (design bible + roadmap with decision gates) |
| `archive/` | a zip snapshot of v0.6 |

## Run it
```
cd metallic_village
pip install -r requirements.txt
python main.py                                   # the classic world
python main.py --scenario arena_mirror --difficulty HARD --seed 7
python main.py --scenario classic_mobile          # robots can change jobs
python lab.py list                               # maps, colonies, scenarios
python lab.py mirror --seeds 100                 # experiments (use a multi-core machine)
python tests/test_engine.py && python tests/test_ui.py && python tests/test_lab.py && python tests/test_roles.py
```
Press `H` in the game for controls.

## Status
v0.6 plus step 2 (robot bodies and changeable jobs), tested. See `docs/HANDOVER_0002.md` for results and open items.
