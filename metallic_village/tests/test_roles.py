import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import blueprints as BP
from world import Simulation

results = []
def check(name, ok):
    results.append(ok); print("PASS" if ok else "FAIL", name)

def fresh():
    s = Simulation(seed=3, scenario={**BP.get_scenario("classic"), "mobility": True})
    r = next(o for o in s.robots if o.rclass == "SPY")
    s.roles.begin_training(r, "GOVERNOR", "promoted")
    return s, r

def run(s, r, secs):
    for _ in range(int(secs * 10)):
        r.battery, r.hp = 100.0, r.hp_max
        s.update_robot(r, 0.1)

s, r = fresh(); run(s, r, 20)
check("still training halfway", r.state == "TRAINING" and r.rclass == "SPY")
r.state, r.state_timer = "STUNNED", 5.0; left = r.train_timer; run(s, r, 4)
check("a stun pauses the course", r.train_timer == left)
run(s, r, 25)
check("course completes", r.rclass == "GOVERNOR" and r.pending_role is None)
cd = r.role_cd; run(s, r, 10)
check("cooldown counts down", r.role_cd < cd - 9)

s, r = fresh(); run(s, r, 20); r.hp = 0.0; s.update_robot(r, 0.1)
check("offline is timestamped", r.offline_since == s.time)
s.revive_robot(r)
check("revival mid-course resets to a novice fixer",
      r.rclass in ("PIPE", "ELECTRIC") and r.pending_role is None and r.skill == {r.rclass: 15.0} and r.role_cd == 0)
run(s, r, 45)
check("revived robot does not resume the course", r.rclass != "GOVERNOR" and r.pending_role is None)

s, r = fresh(); run(s, r, 45); r.hp = 0.0; s.update_robot(r, 0.1); s.revive_robot(r)
check("a trained elite is reset too", r.rclass in ("PIPE", "ELECTRIC") and r.skill == {r.rclass: 15.0})

s = Simulation(seed=3, scenario={**BP.get_scenario("classic"), "bodies": True})
r = next(o for o in s.robots if o.rclass == "SPY"); r.skill = {"SPY": 80.0}
s.revive_robot(r)
check("without mobility the job is kept, only skill is lost", r.rclass == "SPY" and r.skill == {"SPY": 15.0})

s, r = fresh()
for o, top in ((r, 124.0), (s.robots[0], 88.0)):
    o.hp_max, o.hp = top, 0.0
    s.revive_robot(o)
    check(f"revive restores 60% of {top:.0f} max HP", abs(o.hp - 0.6 * top) < 1e-9)

def travel(speed):
    s = Simulation(seed=3, scenario={**BP.get_scenario("classic"), "bodies": True})
    r = s.robots[0]
    r.speed, steps, battery = float(speed), [0], r.battery
    s.step_toward = lambda *a: steps.__setitem__(0, steps[0] + 1)
    for _ in range(600):
        s.move_robot(r, 0, 0, 1 / 30)
    return steps[0]

slow, mid, fast = travel(4), travel(6), travel(7)
check(f"each point of speed counts ({slow} < {mid} < {fast} steps)", slow < mid < fast)
s = Simulation(seed=3, scenario="classic")
check("no body effects without bodies", all(s.pace(o) == 1.0 and s.roles.efficiency(o) == 1.0 for o in s.robots))

s, r = fresh(); run(s, r, 10)
saved = json.dumps(s.to_dict())
def later(sim):
    for _ in range(1200):
        sim.update(0.05)
    return json.dumps(sim.to_dict(), sort_keys=True)
first = later(s)
t = Simulation.from_dict(json.loads(saved))
check("seats, role log and training survive a save",
      t.roles.seats and t.role_log and next(o for o in t.robots if o.id == r.id).pending_role == "GOVERNOR")
check("a loaded mobile game plays out identically", later(t) == first)

for style in ("CAREFUL", "RUSHED"):
    s = Simulation(seed=3, scenario={**BP.get_scenario("classic"), "bodies": True})
    victim, maker = s.robots[0], s.robots[1]
    victim.skill = {victim.rclass: 70.0}
    s.scrap_robot(victim)
    maker.carrying, maker.cls_rules = s.scrap.pop(), {"method": "FAITHFUL", "style": style}
    s.finish_build(maker, s.tiles_of("BENCH")[0])
    new = s.robots[-1]
    check(f"{style} rebuild stays on budget and comes back a novice",
          abs(new.power + new.wisdom + new.speed - 18) < 1e-9 and new.skill == {new.rclass: 15.0})

s = Simulation(seed=3, scenario={**BP.get_scenario("classic"), "mobility": True})
peer = next(o for o in s.robots if o.rclass == "SPY")
medic = next(o for o in s.robots if o.rclass == "ELECTRIC" and o.faction == peer.faction)
medic.cls_rules["method"] = "MEDIC_FIRST"
peer.state, peer.battery, peer.skill = "OFFLINE", 0.0, {"SPY": 80.0}
medic.x, medic.y = peer.x, peer.y
s.behave_repairer(medic, 0.1)
check("a rescue also resets", peer.state == "IDLE" and peer.rclass in ("PIPE", "ELECTRIC") and peer.skill == {peer.rclass: 15.0})

def bodies_of(sim, faction):
    return [(o.power, o.wisdom, o.speed) for o in sim.robots if o.faction == faction]

for name in ("classic_mobile", "arena_bodies", "arena_mobile"):
    s = Simulation(seed=3, scenario=name)
    for _ in range(600):
        s.update(0.05)
    check(f"{name} runs, bodies vary and stay on budget",
          len({o.power for o in s.robots}) > 2 and all(abs(o.power + o.wisdom + o.speed - 18) < 1e-6 for o in s.robots))
    check(f"{name} mobility flag", s.mobility == name.endswith("mobile") and s.bodies)
    if name.startswith("arena"):
        s = Simulation(seed=3, scenario=name)
        check(f"{name} gives both colonies the same bodies", bodies_of(s, "DIR") == bodies_of(s, "COM"))
check("classic has every switch off", not (Simulation(seed=3).bodies or Simulation(seed=3).mobility))

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
