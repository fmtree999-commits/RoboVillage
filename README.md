# RoboVillage

**Metallic Village** - an autonomous robot-colony simulation: a "digital terrarium" in pixel-art.
Robots with emotions (a three-chemical CCC), rule DNA, a decaying spaceship to keep alive, and two
competing governments. Watch whether the colony finds an equilibrium - or fails. There is no safety net.

## Layout
| folder | contents |
|---|---|
| `metallic_village/` | the game, the lab (experiment runner) and the tests |
| `docs/` | `HANDOVER_0001.md` (**start here**), `design_doc.md` (design bible + roadmap with decision gates) |
| `archive/` | a zip snapshot of v0.6 |

## Run it
```
pip install -r requirements.txt
cd metallic_village
python main.py                                   # the classic world
python main.py --scenario arena_mirror --difficulty HARD --seed 7
python lab.py list                               # maps, colonies, scenarios
python lab.py mirror --seeds 100                 # experiments (use a multi-core machine)
python tests/test_engine.py && python tests/test_ui.py && python tests/test_lab.py
```
Press `H` in the game for controls.

## Status
v0.6 (the lab bench) is complete and tested (114 tests). Step 2 (bodies and interchangeable roles) is in
progress on the `step2-roles` branch - see section 6 of `docs/HANDOVER_0001.md` for the exact task list.
