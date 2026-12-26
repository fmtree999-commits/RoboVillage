import os, sys, random, json, hashlib, tempfile
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import blueprints as BP, world as W, lab, persistence
from config import *

DT = 1 / 30
results = []
def ok(name, cond, extra=""):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
def run(sim, secs):
    for _ in range(int(secs / DT)): sim.update(DT)

# ---- maps
for name, m in BP.MAPS.items():
    bad = BP.validate_map(m); ok(f"map '{name}' validates", not bad, "; ".join(bad[:2]))
random.seed(1); arena = W.Simulation(scenario="arena_mirror")
mirror_ok = all(arena.grid[x][y].kind == arena.grid[GRID_SIZE - 1 - x][y].kind for x in range(GRID_SIZE) for y in range(GRID_SIZE))
ok("arena is geometrically mirror-symmetric (every tile kind)", mirror_ok)
ok("arena terminals belong to opposite colonies",
   {(t.x, t.faction) for t in arena.tiles_of("TERMINAL")} == {(4, "DIR"), (25, "COM")})
bad = BP.validate_map({**BP.MAP_ALPHA, "cables": BP.MAP_ALPHA["cables"][:-1] + [(0, 0)]})
ok("validator catches a cable placed in a wall", any("not on floor" in b for b in bad))
broken = dict(BP.MAP_ARENA, zones={**BP.MAP_ARENA["zones"], "HALL_A": {**BP.MAP_ARENA["zones"]["HALL_A"], "feed": [(99, 99)]}})
ok("validator catches a zone feeding from a missing cable", any("not a cable" in b for b in BP.validate_map(broken)))

# ---- classic scenario == the v0.5 roster
random.seed(1); s = W.Simulation(scenario="classic")
expect = [("GOV-PRIME", "DIR", 15, 12), ("HAMMER-1", "DIR", 6, 23), ("DREDD-X", "DIR", 17, 15), ("PIPE-01", "DIR", 22, 5),
          ("ELEC-01", "DIR", 6, 4), ("ELEC-03", "DIR", 9, 5), ("SPY-01", "DIR", 14, 15), ("SPEAKER", "COM", 26, 14),
          ("WARDEN-1", "COM", 26, 12), ("WARDEN-2", "COM", 27, 16), ("PIPE-02", "COM", 22, 23), ("PIPE-03", "COM", 24, 6),
          ("ELEC-02", "COM", 12, 15), ("SPY-02", "COM", 16, 14), ("BLD-01", "NEU", 4, 23)]
ok("classic spawns the v0.5 roster in order, place and allegiance", [(r.name, r.faction, r.x, r.y) for r in s.robots] == expect)

# ---- golden fingerprints from the frozen v0.5 engine (fairness switch OFF must reproduce it exactly)
def digest(seed, diff, secs=240):
    random.seed(seed); sim = W.Simulation(difficulty=diff, fair_order=False)
    run(sim, secs)
    st = {"robots": [(r.name, r.x, r.y, r.state, round(r.battery, 4), round(r.hp, 4), round(r.cortisol, 4), r.faction, r.trauma) for r in sim.robots],
          "tiles": [round(t.health, 4) for t in sim.grid_tiles() if t.kind in ("PIPE", "WATER", "CABLE", "RELAY")],
          "stats": sim.stats, "tension": round(sim.pol.tension, 4), "stage": sim.pol.stage, "story": len(sim.story_feed),
          "kinds": "".join(t.kind[0] for t in sim.grid_tiles()), "term": [(t.x, t.y, t.faction) for t in sim.grid_tiles() if t.kind == "TERMINAL"]}
    return hashlib.sha1(json.dumps(st, sort_keys=True).encode()).hexdigest()[:16]
GOLDEN = {(1, "NORMAL"): "dee3fe867f3aa959", (1, "HARD"): "fea6b3e446fcfbce", (3, "NORMAL"): "e26a851142852004", (3, "HARD"): "e16d67da22ecca7f"}
for (seed, diff), want in GOLDEN.items():
    got = digest(seed, diff); ok(f"golden: seed {seed} {diff} reproduces v0.5 exactly (fair_order off)", got == want, got)

# ---- fairness
unfair = [lab.race_trial(s, False) for s in range(120)]; fair = [lab.race_trial(s, True) for s in range(120)]
pu, lo_u, hi_u = lab.wilson(unfair.count("FIRST"), len(unfair)); pf, lo_f, hi_f = lab.wilson(fair.count("FIRST"), len(fair))
ok("old update order: first-listed robot loses ties (bias detected)", hi_u < 0.5, f"first-listed won {pu:.0%}")
ok("shuffled update order: a fair coin", lo_f <= 0.5 <= hi_f, f"first-listed won {pf:.0%} (CI {lo_f:.0%}-{hi_f:.0%})")

# ---- colony blueprints
c = BP.make_colony("militarist", "DIR")
ok("composition presets build the right head-count", sum(r["class"] == "WAR" for r in c["robots"]) == 3 and len(c["robots"]) == 8)
random.seed(2); n = W.Simulation(scenario="arena_mirror")
a = [r for r in n.robots if r.faction == "DIR"]; b = [r for r in n.robots if r.faction == "COM"]
ok("normalised colonies have identical bodies", [(r.rclass, r.wisdom, r.volatility, r.battery) for r in a] == [(r.rclass, r.wisdom, r.volatility, r.battery) for r in b])
ok("mirrored colonies spawn at mirrored positions", all(ra.x == GRID_SIZE - 1 - rb.x and ra.y == rb.y for ra, rb in zip(a, b)))
tiny = {**BP.COLONIES["balanced_dir"], "robots": BP.COLONIES["balanced_dir"]["robots"] * 3}
try: W.Simulation(scenario={**BP.SCENARIOS["arena_mirror"], "colonies": [{"territory": "A", "colony": tiny}, {"territory": "B", "colony": "balanced_com"}]}); ok("too many robots for a territory is rejected", False)
except ValueError: ok("too many robots for a territory is rejected", True)
sw = BP.swap_territories(BP.SCENARIOS["classic"]); random.seed(1); sws = W.Simulation(scenario=sw)
dir_robots = [r for r in sws.robots if r.faction == "DIR"]
ok("swap_territories moves the Directorate to the east hall", all(r.x >= 6 for r in dir_robots) and any(r.x >= 24 for r in dir_robots))
ok("...and the terminals follow their owners", {(t.x, t.faction) for t in sws.tiles_of("TERMINAL")} == {(14, "COM"), (15, "COM"), (27, "DIR")} )

# ---- JSON round trip
tmp = tempfile.mkdtemp(); p = BP.save_blueprint(BP.SCENARIOS["arena_mirror"], "scenario", os.path.join(tmp, "x.json"))
random.seed(3); a1 = W.Simulation(scenario="arena_mirror"); random.seed(3); a2 = W.Simulation(scenario=p)
ok("a scenario saved as JSON loads to an identical world", [(r.name, r.x, r.y) for r in a1.robots] == [(r.name, r.x, r.y) for r in a2.robots])

# ---- doctrine
def arrests(doc):
    random.seed(5); sim = W.Simulation(difficulty="HARD", fair_order=False)
    if doc: sim.doctrines["DIR"] = doc
    run(sim, 360); return sim.stats["arrests"]
base, tough = arrests(None), arrests({"arrest_adrenaline": 30, "arrest_cortisol": 30})
ok("an empty doctrine changes nothing, a harsh one means more arrests", tough > base, f"{base} -> {tough}")
random.seed(4); d = W.Simulation(scenario="arena_mirror"); d.doctrines["DIR"] = {"arrest_adrenaline": 50}; run(d, 5)
back = W.Simulation.from_dict(json.loads(json.dumps(d.to_dict())))
ok("doctrine and scenario survive save/load", back.doctrines == {"DIR": {"arrest_adrenaline": 50}} and back.scenario["name"] == "arena_mirror" and back.fair_order)
ok("doctrine lookup falls back to the default", d.doctrine("COM", "arrest_adrenaline", 85) == 85 and d.doctrine("DIR", "arrest_adrenaline", 85) == 50)

# ---- statistics helpers
p, lo, hi = lab.wilson(50, 100); ok("wilson interval is centred and sensible", abs(p - 0.5) < 1e-9 and 0.40 < lo < 0.41 and 0.59 < hi < 0.60, f"{lo:.3f}-{hi:.3f}")
m, ci = lab.mean_ci([1.0, 2.0, 3.0, 4.0, 5.0]); ok("mean_ci", abs(m - 3) < 1e-9 and 1.3 < ci < 1.5, f"{m} +/- {ci:.2f}")
ok("more runs -> smaller detectable effect", lab.detectable_effect(10, 100) < lab.detectable_effect(10, 25) < lab.detectable_effect(10, 10))
ok("runs_needed falls as the effect grows", lab.runs_needed(10, 5) > lab.runs_needed(10, 10) and abs(lab.runs_needed(10, 5) - 4 * lab.runs_needed(10, 10)) <= 4)
row = lab.run_scenario(("arena_mirror", 7, 2, None, True)); row2 = lab.run_scenario(("arena_mirror", 7, 2, None, True))
ok("a lab run is reproducible from its seed", row == row2)
ok("lab rows carry per-colony metrics", all(k in row for k in ("repairs_DIR", "repairs_COM", "work_DIR", "uptime_COM", "stress_DIR")))

# the same seed must give the same game in a new process, whatever Python's hash seed is
import os, subprocess, sys
code = ("import sys, json; sys.path.insert(0, '.'); from world import Simulation\n"
        "s = Simulation(seed=42, scenario='arena_militarist_vs_cooperative', difficulty='HARD')\n"
        "for _ in range(18000): s.update(0.05)\n"
        "print(json.dumps(s.to_dict(), sort_keys=True))")
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
runs = [subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True,
                       env={**os.environ, "PYTHONHASHSEED": h}).stdout.splitlines()[-1:] for h in ("0", "1")]
ok("same seed, same game in separate processes", bool(runs[0]) and runs[0] == runs[1])

print(f"\n{sum(results)}/{len(results)} passed"); sys.exit(0 if all(results) else 1)
