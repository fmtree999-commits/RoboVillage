"""Windowless survival experiments.

    python headless_check.py [minutes] [seeds] [EASY|NORMAL|HARD]   e.g.  python headless_check.py 60 8 NORMAL
Reports how long each colony survived (or 'survived' if it lasted the whole run) plus its vital signs.
"""
import multiprocessing
import os
import random
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import world as W

DT = 1 / 30


def run(args):
    seed, minutes, diff = args
    random.seed(seed)
    sim = W.Simulation(difficulty=diff)
    worst_stage, min_online, blackout_secs, war_secs = 0, 99, 0.0, 0.0
    order = ["PEACE", "TENSE", "HOSTILE", "WAR"]
    for i in range(int(minutes * 60 / DT)):
        sim.update(DT)
        if sim.ended:
            break
        if i % 30 == 0:
            online = sum(1 for r in sim.robots if r.state != "OFFLINE")
            min_online = min(min_online, online)
            worst_stage = max(worst_stage, order.index(sim.pol.stage))
            blackout_secs += 0 if sim.env.generator else 1
            war_secs += 1 if sim.pol.stage == "WAR" else 0
    return dict(seed=seed, ended=sim.ended["time"] / 60 if sim.ended else None,
                cause=sim.ended["cause"] if sim.ended else "", pop=len(sim.robots),
                min_online=min_online, worst=order[worst_stage], war_min=war_secs / 60,
                dark_min=blackout_secs / 60, **{k: v for k, v in sim.stats.items() if k != "peak_pop"})


if __name__ == "__main__":
    minutes = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    seeds = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    diff = sys.argv[3] if len(sys.argv) > 3 else "NORMAL"
    with multiprocessing.Pool(min(seeds, os.cpu_count() or 1)) as pool:
        rows = pool.map(run, [(s, minutes, diff) for s in range(1, seeds + 1)])
    survived = [r for r in rows if r["ended"] is None]
    print(f"{diff}: {len(survived)}/{len(rows)} colonies survived {minutes} min")
    for r in rows:
        end = f"FELL at {r['ended']:.1f} min - {r['cause']}" if r["ended"] else "survived"
        print(f"  seed {r['seed']}: {end} | pop {r['pop']} worst-stage {r['worst']} war {r['war_min']:.1f}m "
              f"dark {r['dark_min']:.1f}m | dis {r['disasters']} expl {r['explosions']} scrap {r['scrapped']} "
              f"built {r['built']} treaties {r['treaties']} defect {r['defections']} strikes {r['strikes']}")
