# Handover 0002 - 26 December 2026 (read this first; 0001 is history)

## Where we are
Step 2 (bodies and changeable jobs) is built and merged into `main`. We work on `main` only.
Tests: `test_engine`, `test_ui`, `test_lab`, `test_roles` in `metallic_village/tests`.

## Step 2 in brief
- Scenarios: `classic_mobile`, `arena_bodies`, `arena_mobile`. `classic` is unaffected.
- Body budget: POWER + MIND + SPEED = 18. Fit and skill change work rate; speed also costs battery.
- **Peril rule (owner's decision):** anything re-activated (rescued, revived, rebuilt) is reset to a novice.
  With mobility, an elite also drops to PIPE/ELECTRIC. The retraining cooldown is NOT cleared by a reset.
- Robot list: click the robot's name at the top of the side panel.

## Gate result (`python lab.py roles classic --minutes 45 --seeds 20`, HARD)
| | classic fixed / mobile | arena_mirror fixed / mobile |
|---|---|---|
| minutes survived | 30.7 / 31.3 | 23.7 / 24.7 |
| empty jobs | 2.07 / 2.15 | 2.75 / 2.93 |

Survival benefit **not shown** (differences within noise). Job mix did not collapse.
Flapping appeared until the cooldown was kept through resets; then no robot changed 3 times in 10 minutes
(mobile survival 31.2 and 24.2). These runs predate the repeatability fix.

## Fixed
Same seed now gives the same game across processes (`sound_alarm` iterated a set).

## Open
- Why do jobs stay empty? (rescue speed, cooldown, too few suitable candidates - untested)
- Watch: owner once saw up to 4 robots listed as IND; code review found no way for that. Save (`S`) if seen.
- Design talk first: what should a robot want? (incentives; success can currently leave robots CONFUSED)
- Parked ideas: governor personality from history (treaty odds are mostly 80-90% because both are MENTORs);
  a "shelter the frail" policy.
- Roadmap step 3: one scarce shared tool.

## Way of working
Discuss design before big builds. Small steps, tested. Keep `classic` behaviour unchanged unless agreed.
