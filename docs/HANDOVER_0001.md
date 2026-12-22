# Metallic Village - Handover

State: **v0.6 complete and tested** (`main`, tag `v0.6.0`).  **Step 2 (roles) is partly built** (branch `step2-roles`).
Written so a fresh session (human or AI) can continue without the original conversation.

## 1. What it is
A 2D top-down colony simulation (Python + pygame-ce). ~15 robots in six classes keep a 30x30 spaceship deck
alive while two governments compete. The question we are studying: *does the colony reach balance, or fail?*
The ultimate goal for the robots is **survival**; prosperity, legacy and evolution are meant to be by-products.

## 2. Run it
    pip install pygame-ce
    python main.py [--scenario classic|arena_mirror|arena_militarist_vs_cooperative|<path.json>] \
                   [--difficulty EASY|NORMAL|HARD] [--seed N] [--load [file]] [--no-sound]
    python lab.py list | race | mirror | swap | power | run        (experiments, with confidence intervals)
    python tests/test_engine.py ; python tests/test_ui.py ; python tests/test_lab.py     (49 + 36 + 29 = 114 tests)
Controls: `design_doc.md` section 7 (or press H in game).

## 3. File map
| file | role |
|---|---|
| `main.py` | game loop, CLI, save/load/new/chronicle actions |
| `world.py` | tiles, the Simulation engine, all robot AI (`behave_*`), god actions, serialisation |
| `environment.py` | power-zone tree, generator, WiFi, line of sight, water, gas, explosions, disasters, ageing |
| `politics.py` | two governments: tension, grievance, strikes, defection, summits, treaties, civil war |
| `robot.py` | Robot, the CCC chemistry, rule DNA, mutation |
| `blueprints.py` | maps, colonies, scenarios as JSON-able data; validator; `swap_territories`; doctrine slot |
| `lab.py` | experiment runner and statistics (race, mirror, swap, power) |
| `config.py` | constants, palette, rule tables, difficulty table |
| `ui.py`, `fx.py`, `audio.py`, `sprites.py` | rendering/input, particles, procedural 8-bit sound, pixel art |
| `persistence.py` | JSON saves (format v6; other versions are rejected cleanly) |
| `headless_check.py` | older survival harness (minutes x seeds x difficulty) |
| `roles.py` | **WIP (step 2)** - body stats, fit, seats, promotion/conscription, training |

The simulation never draws: it emits dict events (`sim.events`) that `fx.py`/`audio.py` consume, so everything is headless-testable.

## 4. Decisions made (and why)
- **No safety net.** The colony can really die (no functioning robot for 5 s). Difficulty = ship ageing + disaster rate (EASY has no ageing and can run forever).
- **Pipes and cables run the ship.** Gas + coolant -> generator -> power-zone tree -> light, chargers, terminals, benches, WiFi. Floods short cables, gas explodes on sparks.
- **Perception is local.** Line of sight (half range in the dark); no WiFi = no ticket board.
- **Two governments** (Directorate gold, Commons green) conflict through incidents/grievance and settle through contact, shared disasters and governor summits.
- **Small steps with gates.** Each roadmap step ends with "what would change our direction?". Do not build the whole vision at once - almost every layer so far overturned an assumption.
- **`classic` is regression-locked to v0.5.** `fair_order=False` must reproduce the v0.5 engine bit-for-bit (golden fingerprints in `tests/test_lab.py`). New mechanics are OPT-IN per scenario so they can be switched on/off as experiments.
- **Doctrine pattern.** Colonies carry a `doctrine` dict; policies read `sim.doctrine(faction, key, default)` with the old value as default. Wired so far: `arrest_adrenaline`, `arrest_cortisol`, `strike_grievance`. Intended next: role policy, tool allocation.
- **Roles (agreed design).** Classes stay, but become interchangeable *jobs* on a *body* (POWER + MIND + SPEED = 18). Strong -> War, clever -> Governor, fast -> Spy, the rest -> fixers (PIPE/ELECTRIC). BUILDER is not role-mobile (yet).
- **Later (agreed in discussion):** one scarce universal tool (a capability vector with a fixed budget; competition for it; evolution of tools vs escalating problems); competing colonies on a bigger map; the world ends only when NO colony has a robot able to reboot one (a lone survivor may re-role itself at a penalty if charge/power/bench exist); breakaway factions can recolonise ruins; blueprints (map + colonies + doctrine) test whether terrain or composition decides outcomes.

## 5. Roadmap and gates (status)
1. Lab bench - **DONE.**  2. Bodies + interchangeable roles - **IN PROGRESS.**  3. One scarce tool.  4. Tool evolution + escalating problems.  5. Second colony, trade/conflict, ruins, secession.
Gate for step 2: do roles flap constantly, or collapse into one role? (Measure role changes per robot-hour, max changes per robot per 10 min, role mix over time, vacancy-seconds, and mobility-on vs mobility-off survival under HARD.)

## 6. Step 2: exactly where it stands
Done on branch `step2-roles` (tests still pass; the code is dormant):
- `robot.py`: new fields (power, speed, hp_max, skill, rule_memory, pending_role, train_timer, role_cd, offline_since), `mind` alias, serialisation.
- `roles.py`: `RoleMarket` (fit weights, efficiency, practice/skill growth, optional stat development, seat balancing with surplus -> promotion -> conscription, policies `assign`/`free`/`fixed`, training, apply_role), body helpers. Untested.
**Not yet done (do in this order, running the golden tests after each step):**
1. `world.py`: read scenario flags `bodies`, `mobility`, `development`, `match_roles` (mobility implies bodies); create `self.roles = RoleMarket(self)` and `self.role_log = []`; add stats keys `role_changes`, `conscripts`, `vacancy_secs`; `add_robot` -> `roles.random_body(r)` when bodies on; in `spawn_colonies`: normalize sets power=speed=6/hp_max=100, `match_roles` applies `roles.MATCH` to elite roles, then `roles.setup()`; call `roles.update(dt)` in `update`.
2. `update_robot`: set `offline_since` on going offline; handle state `TRAINING` (tick `train_timer`, then `roles.apply_role`); call `roles.practice`.
3. Replace hard-coded HP numbers with fractions of `hp_max` (heal triggers 60/95, heal cap, revive 60, rescue 50). At hp_max=100 results must be identical.
4. Body effects (only when `sim.bodies`): movement delay x 6/speed; battery cost per step x speed/6; efficiency multipliers on repair rate, War stun duration and dismantle damage, governor effect strength, spy `scan_cd`.
5. `finish_build`/scrap records carry power, speed, skill; `to_dict`/`from_dict` carry flags, roles state, `role_log`; bump `SAVE_VERSION` to 7.
6. `blueprints.py`: scenario flags + new scenarios (`classic_mobile`, `arena_bodies` [bodies only], `arena_mobile`) via a `with_flags` helper. Keep `classic` flags OFF.
7. UI/fx/audio: inspector line (P/M/S, fit, skill), `TRAINING` emote, role census per faction, `promote` event (ring + sound).
8. `lab.py`: `roles` experiment (flapping rate, role mix, vacancy-seconds, mobility on/off); `tests/test_roles.py` (budget conserved, fit/eff, vacancy filled, cooldown prevents flapping, conscription, training, save/load, golden fingerprints unchanged).
9. Evaluate the gate with a pilot, then decide: keep the rule, change it, or keep fixed classes. Tuning knobs: `FIT_MIN`, `TRAIN_TIME`, `RETRAIN_COOLDOWN`, `CONSCRIPT_AFTER`, `GRACE` in `roles.py`.

## 7. Findings so far (all single-core pilots; small samples - treat as leads)
- **Order bias (fixed).** In a race between two identical robots, the first-listed won 1/300 under the v0.5 order; 54% (CI 49-60%) after shuffling. `Simulation(fair_order=True)` is the default; `False` reproduces v0.5.
- **Equivalence check caught a real bug:** extracting the deck sorted the zone dict alphabetically and changed which zone a random disaster hit. Now fixed and locked by golden fingerprints.
- **First mirror metric was useless:** "robots online at the end" was exactly 0 in 16/16 runs. Use continuous metrics (repairs, work time, uptime, stress). The lab does.
- **Mirror (16 runs x 12 min):** the old engine flagged a stress asymmetry (-1.42 +/- 1.31); the fair engine did not (-0.19 +/- 1.73). A faint repairs trend remains (DIR makes ~8% fewer, -3.8 +/- 4.7, not significant) - **open question**; settle with 100+ runs on a multi-core machine.
- **Noise map (classic, 12 runs x 12 min):** runs per arm to detect a 10% effect: repairs ~52, stress ~9, political tension ~375 (very noisy).
- **Swap pilot (8 runs each way):** composition +10.0 +/- 6.1 repairs (+17%, Directorate colony ahead anywhere); terrain -6.5 +/- 6.1 (-11%, Hub worse than Assembly Hall). Barely above noise - a lead only.
- **Survival (v0.5/v0.6 engine, one-to-three seeds each):** EASY survives 2 h with nobody dying; NORMAL 2/3 survive 50 min, the third falls at 45 (a seed-1 run fell at 51.6 min: wear x2.5 -> faults 11 -> 49 -> 84 -> cliff); HARD all fell by ~31-39 min. With ageing > 0 and fixed capacity, collapse is inevitable - only the date varies.
- **Calibration lessons (bugs found by running, not reading):** lockstep pipe wear; DREDD-X dismantling his own repair crew through repeat arrests (fixed: 45 s arrest immunity, dismantling only for rogues/foes); burnout spiral from per-tile scan fear (now capped) and dopamine that never settled; electricians shocked repeatedly because stun trapped them in floods (shock no longer stuns; they flee to dry ground).

## 8. Known issues and open questions
- **Rewards problem:** dopamine is read only by the confusion check (it *punishes* success) - robots have no incentives; nothing is scarce, nothing grows, rebuilds are merit-blind. Steps 3-4 plus drives/merit/selection are meant to fix this.
- Never played in a real window or heard through speakers (screens checked by screenshot only; sound untested by ear). Panel layout was designed against a wider fallback font than Consolas.
- `lab.py power` prints degenerate rows for zero-variance metrics (e.g. uptime). `war_min` is highly skewed.
- Saves are version-locked (v6); older saves are rejected with a clear message.
- Sandbox is single-core: ~8-10 s per 12 simulated minutes per run. Run big experiments elsewhere (`lab.py` parallelises).
- `MAX_ROBOTS = 20`; names of robots do not change with role (the sprite and `[CLASS]` do).

## 9. Working agreements with the user
- Discuss design before big builds; they enjoy the "what would a robot want?" questions. Build in small steps with gates.
- Report honestly: say what was and wasn't verified; don't oversell pilots. Prefer one question at a time.
- They value emergent stories and observability (story feed, graphs) over polish.

## 10. Idea backlog
Resource economy and government budgets; per-robot drives with dopamine as real utility; merit and DNA selection by performance; culture/ideas spreading by contact; espionage between governments; fire and hull breaches; shift cycles; lineages; expansion to new decks; `free` role policy with morale effects; blueprints for evolved "champion" colonies.
