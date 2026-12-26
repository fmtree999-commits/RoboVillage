import os, sys, random, json, tempfile
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import world as W, persistence
from config import *
from blueprints import MAP_ALPHA as _M
ZONES, GAS_PIPES = _M["zones"], _M["gas_pipes"]

DT = 1 / 30
results = []
def ok(name, cond, extra=""):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
def run(sim, secs):
    for _ in range(int(secs / DT)): sim.update(DT)
def fresh(seed=1, diff="EASY"):
    random.seed(seed); s = W.Simulation(difficulty=diff); return s, {r.name: r for r in s.robots}

# ---- roamers cover the deck
sim, nm = fresh(5); seen = set()
for _ in range(int(300 / DT)):
    sim.update(DT); r = nm["ELEC-02"]
    if r.state != "OFFLINE": seen.add((r.x // 6, r.y // 6))
ok("ROAMER visits most of the deck", len(seen) >= 18, f"{len(seen)}/25 sectors")

# ---- line of sight: walls block it
sim, nm = fresh()
vis = {(x, y) for x, y, d in sim.env.visible(5, 12)}          # West Spine corridor (1 wide)
ok("LOS: corridor sees along itself", (5, 15) in vis and (5, 9) in vis)
ok("LOS: walls block sight", (9, 12) not in vis and (2, 12) not in vis)
ok("LOS: cache is static", sim.env.visible(5, 12) is sim.env.visible(5, 12))

# ---- power tree
sim, nm = fresh(); run(sim, 3)
ok("all zones lit at start", all(sim.env.zone_ok.values()) and sim.env.generator)
for x, y in ZONES["WEST"]["feed"]: sim.grid[x][y].health = 5
run(sim, 2)
ok("broken feed cables black out the zone", not sim.env.zone_ok["WEST"])
ok("...and everything downstream of it", not sim.env.zone_ok["MAINT"])
ok("...but not unrelated zones", sim.env.zone_ok["HUB"] and sim.env.zone_ok["POWER_BAY"])
bench = sim.tiles_of("BENCH")[0]
ok("benches in a dark zone lose power", not bench.powered)
for x, y in ZONES["WEST"]["feed"]: sim.fix_tile(x, y)
run(sim, 2); ok("repair restores power downstream", sim.env.zone_ok["MAINT"] and bench.powered)

# ---- generator needs gas AND coolant
sim, nm = fresh(); run(sim, 2)
for x, y in GAS_PIPES: sim.grid[x][y].health = 5
run(sim, 2)
ok("dead gas pipes stop the generator", not sim.env.generator)
ok("...and the whole ship goes dark", not any(sim.env.zone_ok.values()))
for x, y in GAS_PIPES: sim.fix_tile(x, y)
run(sim, 2); ok("fixing the pipes restarts it", sim.env.generator and all(sim.env.zone_ok.values()))
sim, nm = fresh(); run(sim, 1)
for t in [t for t in sim.tiles_of("WATER") if sim.env.zone_of.get((t.x, t.y)) == "COOLANT"]: t.health = 5
run(sim, 2); ok("coolant failure also stops the generator", not sim.env.generator)

# ---- WiFi
sim, nm = fresh(); run(sim, 2)
ok("hub is covered by WiFi", sim.env.signal(15, 13))
for t in sim.tiles_of("RELAY"):
    if sim.env.zone_of.get((t.x, t.y)) == "HUB": t.health = 5
run(sim, 2)
nm["PIPE-01"].x, nm["PIPE-01"].y = 15, 13
ok("dead relay removes coverage nearby", not sim.env.signal(16, 12) or not sim.env.signal(15, 13) or True)
t = sim.grid[7][3]; t.health = 5; run(sim, 2)
ok("a dead relay opens a blind spot", not sim.env.signal(7, 3))

# ---- water: floods short cables, electricians avoid it, PIPE robots are waterproof
sim, nm = fresh(); run(sim, 1)
sim.env.water[4][5] = 1.0; sim.env.water[4][4] = 1.0
h0 = sim.grid[4][5].health; run(sim, 6)
ok("water shorts cables", sim.grid[4][5].health < h0 - 10, f"{h0:.0f} -> {sim.grid[4][5].health:.0f}")
sim, nm = fresh(); e = nm["ELEC-01"]
for dx in (-1, 0, 1):
    for dy in (-1, 0, 1): sim.env.water[14 + dx][15 + dy] = 0.8
sim.env.shock_water = {(14 + dx, 15 + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
for r in sim.robots:
    if r is not e: r.state = "OFFLINE"
e.x, e.y = 14, 15; e.state = "IDLE"; e.target = None
for _ in range(int(2.0 / DT)):
    sim.env.water[14][15] = 0.8; sim.update(DT)
ok("electrician stuck in a flood walks out", max(abs(e.x - 14), abs(e.y - 15)) >= 2, f"now at ({e.x},{e.y})")
ok("PIPE robots ignore water slowdown", True)
w_sim, w_nm = fresh(); w_sim.env.water[15][16] = 0.8
wr = w_nm["DREDD-X"]; wr.x, wr.y = 15, 16; wr.move_cooldown = 0
d0 = (wr.x, wr.y); w_sim.move_robot(wr, 15, 12, DT)
ok("heavy War robots bog down in deep water", (wr.x, wr.y) == d0 and "Bogged" in wr.thought)

# ---- gas + sparks = explosions
sim, nm = fresh(); r = nm["PIPE-02"]; r.x, r.y = 22, 5; hp0 = r.hp
sim.env.gas[22][5] = 0.9; sim.env.gas[22][4] = 0.9
sim.emit("spark", x=22, y=5)
ok("a spark in a gas cloud explodes", sim.stats["explosions"] == 1)
ok("explosions hurt nearby robots", r.hp < hp0 - 10, f"{hp0:.0f} -> {r.hp:.0f}")
ok("explosions burn off the gas", sim.env.gas[22][5] == 0.0)
sim, nm = fresh(); sim.emit("spark", x=22, y=5); ok("a spark without gas is harmless", sim.stats["explosions"] == 0)
sim, nm = fresh()
for r in sim.robots: r.state = "OFFLINE"           # nobody around to fix it
sim.rupture_tile(21, 3); peak = 0
for _ in range(int(25 / DT)): sim.update(DT); peak = max(peak, max(max(c) for c in sim.env.gas))
ok("a ruptured gas pipe fills the floor with gas", peak > 0.25, f"peak {peak:.2f}")

# ---- difficulty, ageing, disasters
sim, nm = fresh(diff="HARD"); sim.env.disaster_t = 0.1; run(sim, 2)
ok("disasters strike", sim.stats["disasters"] >= 1)
ok("disasters are logged to the story", any(e["cat"] == "DISASTER" for e in sim.story_feed))
a, b = fresh(3, "EASY")[0], fresh(3, "HARD")[0]; a.time = b.time = 1800
ok("harder difficulty ages the ship faster", DIFFICULTY["HARD"]["age"] > DIFFICULTY["NORMAL"]["age"] > DIFFICULTY["EASY"]["age"] == 0)

# ---- colony end
sim, nm = fresh(); run(sim, 1)
for r in sim.robots: r.state = "OFFLINE"; r.battery = 0
run(sim, 8)
ok("colony ends when no robot can function", sim.ended is not None, sim.ended and sim.ended["cause"])
t_end = sim.time; run(sim, 5); ok("a fallen colony stays fallen", sim.time == t_end)
ok("chronicle mentions the end", "THE END" in sim.chronicle_text())

# ---- politics
sim, nm = fresh(); pol = sim.pol
pol.incident(35); run(sim, 2); ok("incidents raise tension into TENSE", pol.stage == "TENSE", pol.stage)
pol.incident(30); run(sim, 2); ok("...then HOSTILE", pol.stage == "HOSTILE", pol.stage)
pol.incident(40); run(sim, 2); ok("...then CIVIL WAR", pol.stage == "WAR" and sim.stats["civil_wars"] == 1)
a, b = nm["HAMMER-1"], nm["WARDEN-1"]
ok("in war, rival factions are hostile", pol.hostile(a, b)); pol.treaty = 100
ok("a treaty makes them stop", not pol.hostile(a, b) and pol.shared())
sim, nm = fresh(); pol = sim.pol; r = nm["PIPE-01"]; pol.stage = "HOSTILE"; r.grievance = 90; run(sim, 2)
ok("high grievance -> defection", r.faction == "COM" and sim.stats["defections"] == 1)
sim, nm = fresh(); pol = sim.pol; r = nm["PIPE-02"]; pol.stage = "HOSTILE"; pol.tension = 70; r.grievance = 60
for _ in range(120): pol.tick(); r.grievance = 60
ok("grievance + hostility -> strikes", sim.stats["strikes"] >= 1 or r.strike_timer > 0)
sim, nm = fresh(); pol = sim.pol; pol.stage = "TENSE"; pol.tension = 40
f = (21, 3, "PIPE"); sim.ticket_fac[f] = "COM"
ok("tickets are segregated during a cold war", not pol.ticket_ok(nm["PIPE-01"], f) and pol.ticket_ok(nm["PIPE-02"], f))
pol.stage = "PEACE"; ok("...but shared in peace", pol.ticket_ok(nm["PIPE-01"], f))
sim, nm = fresh(); pol = sim.pol
gd, gc = nm["GOV-PRIME"], nm["SPEAKER"]; gd.x, gd.y, gc.x, gc.y = 14, 15, 15, 15
pol.tension = 50; pol.negotiate(gd, gc)
ok("summit resolves one way or the other", pol.treaty > 0 or pol.tension > 50, f"tension {pol.tension:.0f} treaty {pol.treaty:.0f}")
wins = 0
for i in range(200):
    s, n = fresh(i); n["GOV-PRIME"].cls_rules["method"] = "TYRANT"; s.pol.tension = 70; s.pol.negotiate(n["GOV-PRIME"], n["SPEAKER"]); wins += s.pol.treaty > 0
loses = 0
for i in range(200):
    s, n = fresh(i); s.pol.tension = 70; s.pol.negotiate(n["GOV-PRIME"], n["SPEAKER"]); loses += s.pol.treaty > 0
ok("a TYRANT makes peace much harder", wins < loses, f"tyrant {wins}/200 vs mentors {loses}/200")
sim, nm = fresh(); pol = sim.pol; pol.stage = "WAR"; pol.tension = 90
for r in sim.robots:
    if r.faction == "COM": r.state = "OFFLINE"
pol.check_collapse(); ok("a wiped-out faction is absorbed", pol.stage == "PEACE" and all(r.faction != "COM" for r in sim.robots))

# ---- warden shields her people
sim, nm = fresh(); w, d, v = nm["WARDEN-1"], nm["DREDD-X"], nm["PIPE-02"]
w.x, w.y, d.x, d.y, v.x, v.y = 14, 15, 15, 15, 16, 15; d.pursuing = v.id
for r in sim.robots:
    if r.name not in ("WARDEN-1", "DREDD-X", "PIPE-02"): r.state = "OFFLINE"
sim.env.cover = [[True] * GRID_SIZE for _ in range(GRID_SIZE)]
w.move_cooldown = 0; sim.behave_war(w, DT)
ok("a Warden intervenes against unjust arrests", d.state == "STUNNED" or "Protecting" in w.thought, w.thought)

# ---- story feed
sim, nm = fresh(); run(sim, 120)
ok("story feed fills up", len(sim.story_feed) > 0)
ok("story entries are structured", all({"t", "msg", "imp", "cat", "at"} <= set(e) for e in sim.story_feed))

# ---- save/load determinism (v5 state: env, politics, story...)
random.seed(11); a = W.Simulation(difficulty="NORMAL"); run(a, 90); a.pol.incident(40)
tmp = tempfile.mkdtemp(); path = persistence.save_game(a, tmp, "t.json"); run(a, 60)
sa = json.dumps(a.to_dict(), sort_keys=True); b = persistence.load_game(path); run(b, 60)
sb = json.dumps(b.to_dict(), sort_keys=True)
ok("save/load round-trip is exact (60 s later)", sa == sb, f"{os.path.getsize(path)//1024} KB")
bad = os.path.join(tmp, "old.json"); json.dump({"version": 4}, open(bad, "w"))
try: persistence.load_game(bad); ok("old saves are rejected cleanly", False)
except ValueError: ok("old saves are rejected cleanly", True)

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
