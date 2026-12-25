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

print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
