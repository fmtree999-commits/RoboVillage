"""The lab bench: reproducible, statistically honest experiments on scenarios.

    python lab.py list                               maps, colonies, scenarios (validated)
    python lab.py race   [--n 400]                   engine fairness: does list order decide who wins a race?
    python lab.py mirror [--minutes 15 --seeds 16]   identical colonies on the mirrored arena (should be ~50/50)
    python lab.py swap   [SCENARIO --minutes 15 --seeds 16]
                                                     same colonies, swapped territories: terrain vs composition
    python lab.py power  [SCENARIO --seeds 12]       how noisy is this world? how many seeds does an effect need?
    python lab.py run    SCENARIO [--minutes 30 --seeds 8 --difficulty HARD]

Every experiment prints its numbers WITH confidence intervals, and saves them under lab_results/.
"""
import argparse
import json
import math
import multiprocessing
import os
import random
import sys
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blueprints as BP
import roles as ROLE
import world as W
from config import HEALED

DT = 1 / 30
RESULT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lab_results")


# ------------------------------------------------------------------------------------------ statistics
def mean_sd(xs):
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return m, sd


def mean_ci(xs):
    """(mean, half-width of the 95% CI) - normal approximation; fine for n >= ~10."""
    m, sd = mean_sd(xs)
    return m, 1.96 * sd / math.sqrt(len(xs)) if len(xs) > 1 else float("nan")


def wilson(k, n, z=1.96):
    """95% Wilson interval for a proportion k/n."""
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, centre - half, centre + half


def detectable_effect(sd, n):
    """Smallest difference between two groups of n runs that is detectable with 80% power (alpha 0.05)."""
    return 2.8 * sd * math.sqrt(2.0 / n)


def runs_needed(sd, effect):
    return math.ceil(2 * (2.8 * sd / effect) ** 2) if effect > 0 else float("inf")


# ------------------------------------------------------------------------------------------ jobs
class RoleTally:
    """Watches who holds which job.  A seat is filled only by a robot that is online and not retraining."""
    def __init__(self, sim):
        self.sim, self.samples, self.robot_samples, self.empty, self.no_gov = sim, 0, 0, 0, 0
        self.mix = {k: 0 for k in ROLE.ROLES}

    def sample(self):
        sim = self.sim
        self.samples += 1
        for fac, seats in sim.roles.seats.items():
            seats = sim.doctrine(fac, "seats", seats)
            members = [r for r in sim.robots if r.faction == fac and r.rclass in ROLE.ROLES]
            self.robot_samples += len(members)
            held = {k: 0 for k in ROLE.ROLES}
            for r in members:
                self.mix[r.rclass] += 1
                if r.state != "OFFLINE" and not r.pending_role:
                    held[r.rclass] += 1
            self.empty += sum(max(0, seats.get(k, 0) - held[k]) for k in ROLE.ROLES)
            self.no_gov += seats.get("GOVERNOR", 0) > 0 and held["GOVERNOR"] == 0

    def result(self):
        sim = self.sim
        moves = [e for e in sim.role_log if e[4] != "reset"]
        times = {}
        for t, name, *_ in moves:
            times.setdefault(name, []).append(t)
        burst = max((sum(0 <= u - t < 600 for u in ts) for ts in times.values() for t in ts), default=0)
        hours = self.robot_samples / max(1, self.samples) * sim.time / 3600
        total = max(1, sum(self.mix.values()))
        facs = max(1, len(sim.roles.seats))
        return {"job_changes": len(moves), "changes_per_robot_hour": round(len(moves) / max(1e-9, hours), 3),
                "max_changes_10min": burst, "resets": len(sim.role_log) - len(moves),
                "empty_seats": round(self.empty / max(1, self.samples), 3),
                "no_governor": round(self.no_gov / max(1, self.samples * facs), 4),
                "role_mix": {k: round(v / total, 3) for k, v in self.mix.items()}}


def role_arms(scenario):
    """The same world and bodies twice: jobs fixed, then jobs changeable."""
    sc = BP.get_scenario(scenario)
    sc = {**sc, "bodies": True, "varied_bodies": True}
    return {"fixed": {**sc, "mobility": False}, "mobile": {**sc, "mobility": True}}


ROLE_METRICS = ("minutes", "empty_seats", "no_governor", "offline_events", "resets",
                "job_changes", "changes_per_robot_hour", "max_changes_10min")


def report_roles(name, fixed, mobile):
    """Paired by seed: the difference is mobile minus fixed."""
    n = len(fixed)
    print(f"  {name}: {n} paired runs per arm")
    print(f"    {'metric':24s} {'fixed':>9s} {'mobile':>9s}   mobile - fixed (95% CI)")
    res = {}
    for m in ROLE_METRICS:
        a, b = [r[m] for r in fixed], [r[m] for r in mobile]
        d, ci = mean_ci([y - x for x, y in zip(a, b)])
        res[m] = {"fixed": sum(a) / n, "mobile": sum(b) / n, "diff": d, "ci": ci}
        print(f"    {m:24s} {sum(a) / n:9.3f} {sum(b) / n:9.3f}   {d:+.3f} +/- {ci:.3f}")
    for arm, rows in (("fixed", fixed), ("mobile", mobile)):
        mix = {k: sum(r["role_mix"][k] for r in rows) / n for k in ROLE.ROLES}
        print(f"    {arm:6s} fell {sum(r['fell'] for r in rows)}/{n}   job mix  " + "  ".join(f"{k} {v:.0%}" for k, v in mix.items()))
    return res


def exp_roles(scenario="classic", minutes=45, seeds=20, difficulty="HARD"):
    rows = {arm: run_batch(sc, range(1, seeds + 1), minutes, difficulty) for arm, sc in role_arms(scenario).items()}
    return {"rows": rows, "summary": report_roles(scenario, rows["fixed"], rows["mobile"])}


# ------------------------------------------------------------------------------------------ one run
def build(scenario, seed, difficulty=None, fair_order=True):
    random.seed(seed)
    return W.Simulation(scenario=scenario, difficulty=difficulty, fair_order=fair_order)


def run_scenario(args):
    """Run one colony-world to a horizon (or its end).  Returns a flat dict of outcomes."""
    scenario, seed, minutes, difficulty, fair = args
    sim = build(scenario, seed, difficulty, fair)
    repairs = {"DIR": 0, "COM": 0, "NEU": 0}
    original = sim.complete_repair

    def counted(r, *a, **k):
        repairs[r.faction] += 1
        return original(r, *a, **k)
    sim.complete_repair = counted
    acc = {f: {"member": 0, "online": 0, "work": 0, "stress": 0.0} for f in ("DIR", "COM", "NEU")}
    peak_tension = war_secs = 0.0
    jobs = RoleTally(sim) if sim.bodies else None
    for i in range(int(minutes * 60 / DT)):
        sim.update(DT)
        if sim.ended:
            break
        if i % 30 == 0:
            if jobs:
                jobs.sample()
            peak_tension = max(peak_tension, sim.pol.tension)
            war_secs += sim.pol.stage == "WAR"
            for r in sim.robots:
                a_ = acc[r.faction]
                a_["member"] += 1
                a_["online"] += r.state != "OFFLINE"
                a_["work"] += r.state == "WORKING"
                a_["stress"] += max(r.cortisol, r.adrenaline)
    out = {"seed": seed, "scenario": sim.scenario["name"], "minutes": round(sim.time / 60, 2),
           "fell": sim.ended is not None, "cause": sim.ended["cause"] if sim.ended else "",
           "peak_tension": round(peak_tension, 1), "war_min": round(war_secs / 60, 2), "pop": len(sim.robots)}
    for fac in ("DIR", "COM", "NEU"):
        members = [r for r in sim.robots if r.faction == fac]
        a_ = acc[fac]
        out[f"online_{fac}"] = sum(r.state != "OFFLINE" for r in members)
        out[f"members_{fac}"] = len(members)
        out[f"repairs_{fac}"] = repairs[fac]
        out[f"work_{fac}"] = a_["work"]
        out[f"uptime_{fac}"] = round(a_["online"] / max(1, a_["member"]), 4)
        out[f"stress_{fac}"] = round(a_["stress"] / max(1, a_["member"]), 2)
    out["margin"] = out["online_DIR"] - out["online_COM"]
    out.update({k: v for k, v in sim.stats.items() if k != "peak_pop"})
    if jobs:
        out.update(jobs.result())
    return out


def run_batch(scenario, seeds, minutes, difficulty=None, fair=True, workers=None):
    jobs = [(scenario, s, minutes, difficulty, fair) for s in seeds]
    workers = workers or min(len(jobs), os.cpu_count() or 1)
    if workers <= 1:
        return [run_scenario(j) for j in jobs]
    with multiprocessing.Pool(workers) as pool:
        return pool.map(run_scenario, jobs)


def save(name, payload):
    os.makedirs(RESULT_DIR, exist_ok=True)
    path = os.path.join(RESULT_DIR, time.strftime(f"{name}_%Y%m%d_%H%M%S.json"))
    with open(path, "w") as f:
        json.dump(payload, f, indent=1, default=str)
    return path


# ------------------------------------------------------------------------------------------ the race (engine fairness)
def race_trial(seed, fair):
    """Two identical electricians, equidistant from one broken cable.  Who finishes the repair?"""
    random.seed(seed)
    sim = W.Simulation(populate=False, scenario="arena_mirror", fair_order=fair)
    sim.build_deck()
    uni, cls = BP.STANDARD_RULES["ELECTRIC"]
    robots = []
    for name, (x, y) in (("FIRST", (14, 12)), ("SECOND", (14, 16))):
        r = sim.add_robot(name, "ELECTRIC", x, y, uni, cls, "NEU")
        r.wisdom, r.volatility, r.battery = 6, 1.0, 90.0
        r.dopamine = r.cortisol = r.adrenaline = 20.0
        robots.append(r)
    t = sim.grid[14][14]
    t.kind, t.health = "CABLE", 20.0
    for r in robots:
        r.known_faults = [(14, 14, "CABLE")]
    sim.env.disaster_t = 1e9
    winner = []
    original = sim.complete_repair
    sim.complete_repair = lambda r, *a, **k: (winner.append(r.name), original(r, *a, **k))[1]
    for _ in range(int(20 / DT)):
        sim.update(DT)
        if winner:
            break
    return winner[0] if winner else None


def exp_race(n=400):
    out = {}
    for label, fair in (("unfair (v0.5 order)", False), ("fair (shuffled)", True)):
        wins = [race_trial(s, fair) for s in range(n)]
        k, done = wins.count("FIRST"), sum(w is not None for w in wins)
        p, lo, hi = wilson(k, done)
        out[label] = {"first_listed_wins": k, "finished": done, "p": p, "ci": [lo, hi]}
        verdict = "BIASED" if not (lo <= 0.5 <= hi) else "fair"
        print(f"  {label:22s} first-listed robot won {k}/{done} = {p:.0%}  (95% CI {lo:.0%}-{hi:.0%})  -> {verdict}")
    return out


# ------------------------------------------------------------------------------------------ mirror / swap / power
def margins(rows):
    return [r["margin"] for r in rows]


MIRROR_METRICS = ("repairs", "work", "uptime", "stress")


def exp_mirror(minutes=15, seeds=16, difficulty=None, fair=True):
    rows = run_batch("arena_mirror", range(1, seeds + 1), minutes, difficulty, fair)
    print(f"  arena_mirror ({'fair' if fair else 'UNFAIR v0.5'} engine), {seeds} runs x {minutes} sim-min.  "
          f"DIR minus COM (identical colonies, mirrored map), mean +/- 95% CI:")
    res, flagged = {}, []
    for m in MIRROR_METRICS:
        diffs = [r[f"{m}_DIR"] - r[f"{m}_COM"] for r in rows]
        mean, ci = mean_ci(diffs)
        base = sum(r[f"{m}_DIR"] + r[f"{m}_COM"] for r in rows) / (2 * len(rows))
        res[m] = {"mean_diff": mean, "ci": ci, "level": base}
        biased = abs(mean) > ci
        if biased:
            flagged.append(m)
        print(f"    {m:8s} {mean:+9.3f} +/- {ci:7.3f}   (typical level {base:8.2f}; diff = {100 * mean / base if base else 0:+5.1f}% of it)  "
              f"{'<-- BIAS' if biased else 'ok'}")
    # with 4 metrics, expect ~1 false alarm in 5 even for a perfectly fair engine
    print("  verdict: " + (f"asymmetry flagged in {', '.join(flagged)}" if flagged else "no asymmetry detectable at this sample size")
          + f"   (4 metrics tested: ~19% chance of a false flag by luck alone)")
    return {"rows": rows, "metrics": res, "flagged": flagged}


def exp_swap(scenario="classic", minutes=15, seeds=16, difficulty=None, metric="repairs"):
    sc = BP.get_scenario(scenario)
    sw = BP.swap_territories(sc)
    seeds = list(range(1, seeds + 1))
    orig = run_batch(sc, seeds, minutes, difficulty)
    swapped = run_batch(sw, seeds, minutes, difficulty)
    d = lambda rows: [r[f"{metric}_DIR"] - r[f"{metric}_COM"] for r in rows]   # DIR colony minus COM colony
    mo, ms = d(orig), d(swapped)
    mean_o, sd_o = mean_sd(mo)
    mean_s, sd_s = mean_sd(ms)
    n = len(seeds)
    comp = (mean_o + mean_s) / 2            # advantage of the DIR colony, wherever it lives
    terr = (mean_o - mean_s) / 2            # advantage of territory A, whoever lives there
    se = math.sqrt((sd_o ** 2 + sd_s ** 2) / (4 * n))
    level = sum(r[f"{metric}_DIR"] + r[f"{metric}_COM"] for r in orig + swapped) / (2 * len(orig + swapped))
    a_name = [e["colony"] for e in sc["colonies"] if e["territory"] == "A"][0]
    b_name = [e["colony"] for e in sc["colonies"] if e["territory"] == "B"][0]
    print(f"  {sc['name']}: {a_name} (label DIR, home A) vs {b_name} (label COM, home B); {n} runs each way x {minutes} sim-min; metric = {metric}")
    print(f"    DIR-minus-COM  at original homes: {mean_o:+.2f}    homes swapped: {mean_s:+.2f}      (typical level {level:.2f})")
    print(f"    COMPOSITION effect (the DIR colony's edge, on any land):    {comp:+.2f} +/- {1.96 * se:.2f}   = {100 * comp / level:+.1f}% of level")
    print(f"    TERRAIN effect     (territory A's edge, for any colony):    {terr:+.2f} +/- {1.96 * se:.2f}   = {100 * terr / level:+.1f}% of level")
    sig = lambda v: "SIGNIFICANT" if abs(v) > 1.96 * se else "not distinguishable from 0"
    print(f"    -> composition: {sig(comp)};  terrain: {sig(terr)}")
    return {"orig": orig, "swapped": swapped, "composition": comp, "terrain": terr, "ci": 1.96 * se, "metric": metric}


def exp_power(scenario="classic", seeds=12, minutes=15, difficulty=None):
    """How noisy is this world, and how many runs does it take to see a 10% effect?"""
    rows = run_batch(scenario, range(1, seeds + 1), minutes, difficulty)
    series = {}
    for m in MIRROR_METRICS:
        series[f"{m} (DIR-COM)"] = ([r[f"{m}_DIR"] - r[f"{m}_COM"] for r in rows],
                                    sum(r[f"{m}_DIR"] + r[f"{m}_COM"] for r in rows) / (2 * len(rows)))
    for key in ("peak_tension", "war_min", "treaties", "scrapped", "pop"):
        xs = [r[key] for r in rows]
        series[key] = (xs, sum(xs) / len(xs))
    print(f"  noise in '{scenario}': {seeds} runs x {minutes} sim-min")
    print(f"    {'metric':22s} {'mean':>8s} {'sd':>8s}   runs per arm to detect a 10%-of-typical-level effect")
    res = {}
    for name, (xs, level) in series.items():
        m, sd = mean_sd(xs)
        need = runs_needed(sd, 0.1 * abs(level)) if level else float("inf")
        res[name] = {"mean": m, "sd": sd, "level": level, "runs_for_10pct": need}
        print(f"    {name:22s} {m:8.2f} {sd:8.2f}   {need if need != float('inf') and sd > 0 else 'n/a'}")
    return {"rows": rows, "summary": res}


# ------------------------------------------------------------------------------------------ CLI
def cmd_list(_):
    print("MAPS");
    for n, m in BP.MAPS.items():
        bad = BP.validate_map(m)
        print(f"  {n:8s} {'OK' if not bad else 'PROBLEMS: ' + '; '.join(bad[:3])}   {m.get('description', '')}")
    print("COLONIES")
    for n, c in BP.COLONIES.items():
        print(f"  {n:24s} {c['faction']}  {len(c['robots'])} robots  {c.get('description', '')}")
    print("SCENARIOS")
    for n, s in BP.SCENARIOS.items():
        print(f"  {n:34s} map={s['map']}  {s.get('description', '')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["list", "race", "mirror", "swap", "power", "run", "roles"])
    ap.add_argument("scenario", nargs="?", default=None)
    ap.add_argument("--minutes", type=float, default=15)
    ap.add_argument("--seeds", type=int, default=16)
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--metric", choices=list(MIRROR_METRICS), default="repairs")
    ap.add_argument("--unfair", action="store_true", help="use the old fixed update order (for comparison)")
    ap.add_argument("--difficulty", choices=["EASY", "NORMAL", "HARD"], default=None)
    a = ap.parse_args()
    t0 = time.time()
    if a.cmd == "list":
        return cmd_list(a)
    print(f"== {a.cmd} ==")
    if a.cmd == "race":
        res = exp_race(a.n)
    elif a.cmd == "mirror":
        res = exp_mirror(a.minutes, a.seeds, a.difficulty, not a.unfair)
    elif a.cmd == "swap":
        res = exp_swap(a.scenario or "classic", a.minutes, a.seeds, a.difficulty, a.metric)
    elif a.cmd == "power":
        res = exp_power(a.scenario or "classic", a.seeds, a.minutes, a.difficulty)
    elif a.cmd == "roles":      # use --minutes 45: colonies on HARD take that long to fail
        res = exp_roles(a.scenario or "classic", a.minutes, a.seeds, a.difficulty or "HARD")
    else:
        rows = run_batch(a.scenario or "classic", range(1, a.seeds + 1), a.minutes, a.difficulty)
        for r in rows:
            print("  ", {k: r[k] for k in ("seed", "minutes", "fell", "pop", "margin", "peak_tension", "treaties", "scrapped")})
        res = {"rows": rows}
    print(f"saved: {save(a.cmd, res)}   ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
