import os, sys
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
check("offline mid-course resets to a novice fixer",
      r.rclass in ("PIPE", "ELECTRIC") and r.pending_role is None and r.skill == {r.rclass: 15.0} and r.role_cd == 0)
s.revive_robot(r); run(s, r, 45)
check("revived robot does not resume the course", r.rclass != "GOVERNOR" and r.pending_role is None)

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

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
