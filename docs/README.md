# Metallic Village

An autonomous robot-colony simulation: a "digital terrarium" in pixel-art. Robots with emotions
(a three-chemical CCC), rule DNA, a decaying spaceship to keep alive, and two competing governments.
Watch whether the colony finds an equilibrium - or fails. There is no safety net.

```
pip install -r requirements.txt
python main.py                                   # the classic world
python main.py --scenario arena_mirror --difficulty HARD --seed 7
python lab.py list                               # maps, colonies, scenarios
python lab.py mirror --seeds 100                 # experiments (use a multi-core machine)
python tests/test_engine.py && python tests/test_ui.py && python tests/test_lab.py
```
Press `H` in the game for controls.  **Read `HANDOVER.md` first**, then `design_doc.md`.
