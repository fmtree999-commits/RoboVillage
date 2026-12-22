"""Two governments keep each other in check.

DIRECTORATE  - order from the top: Governor, War police, tickets filed at the Command Hub.
COMMONS      - an assembly: Speaker, Wardens who shield members from police overreach, tickets filed
               at the Assembly Hall.   (BUILDERs stay INDEPENDENT.)

Conflict:   arrests, dismantling, tyrant rewrites, purges and strikes push TENSION up and pile
            GRIEVANCE onto the robots involved.  High grievance -> strikes (HOSTILE+) and DEFECTION.
Settlement: contact breeds FAMILIARITY, shared disasters rally everyone, and when tension is high
            the two Governors can hold a SUMMIT.  Their wisdom and method decide the outcome - a
            TYRANT or PURGER makes peace much harder.  A treaty bans cross-faction arrests for a while.
"""
import random

from config import *  # noqa: F401,F403

STAGES = ["PEACE", "TENSE", "HOSTILE", "WAR"]


class Politics:
    def __init__(self, sim):
        self.sim = sim
        self.tension = 12.0
        self.familiarity = 8.0
        self.stage = "PEACE"
        self.treaty = 0.0
        self.quiet = 0.0
        self.clock = 0.0
        self.summit = None
        self.summit_cd = 60.0
        self.last_why = ""

    def meet_point(self, fac):
        """Where this faction's governor sits at a summit (the map defines two adjacent meeting tiles)."""
        m = self.sim.map["meet"]
        return tuple(m[0] if fac == "DIR" else m[1])

    # ------------------------------------------------------------------ levers other systems pull
    def incident(self, amount, why=""):
        self.tension = min(100.0, self.tension + amount)
        self.quiet = 0.0
        self.last_why = why

    def cooperate(self, amount, why=""):
        self.tension = max(0.0, self.tension - amount)
        self.familiarity = min(100.0, self.familiarity + amount * 0.6)

    def shared(self):
        """Information and policing are shared between factions."""
        return self.stage == "PEACE" or self.treaty > 0

    def ticket_ok(self, r, fault):
        fac = self.sim.ticket_fac.get(fault, "ALL")
        return self.shared() or fac in ("ALL", r.faction) or r.faction == "NEU"

    def hostile(self, a, b):
        return (self.stage == "WAR" and self.treaty <= 0 and a.faction != b.faction
                and "NEU" not in (a.faction, b.faction))

    def leader(self, fac):
        return next((r for r in self.sim.robots
                     if r.rclass == "GOVERNOR" and r.faction == fac and r.state != "OFFLINE"), None)

    def counts(self):
        out = {}
        for f in ("DIR", "COM", "NEU"):
            members = [r for r in self.sim.robots if r.faction == f]
            out[f] = (sum(1 for r in members if r.state != "OFFLINE"), len(members))
        return out

    # ------------------------------------------------------------------ simulation
    def update(self, dt):
        self.clock += dt
        if self.clock >= 1.0:
            self.clock -= 1.0
            self.tick()

    def tick(self):
        sim = self.sim
        self.treaty = max(0.0, self.treaty - 1.0)
        self.quiet += 1.0
        # tension fades when nothing provokes it; contact makes it fade faster
        if self.stage == "WAR":
            self.tension = max(0.0, self.tension - (0.08 + (1.2 if self.treaty > 0 else 0.0)))
        elif self.quiet > 15:
            self.tension = max(0.0, self.tension - (0.30 + self.familiarity / 150.0 + (0.5 if self.treaty > 0 else 0.0)))
        # familiarity: robots from different factions working side by side
        live = [r for r in sim.robots if r.state != "OFFLINE" and r.faction != "NEU"]
        pairs = 0
        for i, a in enumerate(live):
            for b in live[i + 1:]:
                if a.faction != b.faction and abs(a.x - b.x) + abs(a.y - b.y) <= 2 and not self.hostile(a, b):
                    pairs += 1
        self.familiarity = max(0.0, min(100.0, self.familiarity + min(0.8, pairs * 0.06) - 0.05))

        # scapegoating: when everyone is frazzled, each government blames the other
        if live and self.treaty <= 0 and self.stage != "WAR":
            stress = sum(max(r.cortisol, r.adrenaline) for r in live) / len(live)
            if stress > 38:
                self.tension = min(100.0, self.tension + (stress - 38) * 0.045)
                self.quiet = min(self.quiet, 10.0)
        self.update_stage()
        self.grievances(live)
        self.run_summit()
        if self.stage == "WAR":
            self.check_collapse()

    def update_stage(self):
        t, old = self.tension, self.stage
        new = old
        if old == "PEACE" and t >= 30:
            new = "TENSE"
        elif old == "TENSE":
            new = "HOSTILE" if t >= 60 else ("PEACE" if t < 24 else old)
        elif old == "HOSTILE":
            new = "WAR" if t >= 85 else ("TENSE" if t < 52 else old)
        elif old == "WAR" and t < 55:
            new = "HOSTILE"
        if new != old:
            self.stage = new
            sim = self.sim
            if new == "WAR":
                sim.stats["civil_wars"] += 1
                sim.log("CIVIL WAR! The Directorate and the Commons are at each other's throats!", 3, "POLITICS")
                sim.emit("stage", stage=new)
            elif old == "WAR":
                sim.log("CEASEFIRE: the fighting dies down, but nobody trusts anybody.", 3, "POLITICS")
            elif STAGES.index(new) > STAGES.index(old):
                msg = {"TENSE": "Relations between the governments are souring.",
                       "HOSTILE": "HOSTILE: strikes and standoffs - the factions have stopped cooperating."}[new]
                sim.log(msg, 3 if new == "HOSTILE" else 2, "POLITICS")
                sim.emit("stage", stage=new)
            else:
                sim.log(f"Tensions ease to {new}.", 2, "POLITICS")

    def grievances(self, live):
        sim = self.sim
        for r in sim.robots:
            r.grievance = max(0.0, r.grievance - 0.35)
        for r in live:
            if r.rclass in ("GOVERNOR", "BUILDER"):
                continue
            if r.grievance >= 70 and self.stage != "PEACE":
                other = "COM" if r.faction == "DIR" else "DIR"
                sim.log(f"DEFECTION: {r.name} abandons the {FACTION_NAMES[r.faction]} for the {FACTION_NAMES[other]}!", 3, "POLITICS", (r.x, r.y))
                r.faction, r.grievance, r.strike_timer = other, 25.0, 0.0
                sim.stats["defections"] += 1
                sim.popup(r.x, r.y, "DEFECTED", FACTION_COLORS[other])
                self.incident(4.0, "defection")
            elif (self.stage in ("HOSTILE", "WAR") and r.grievance >= sim.doctrine(r.faction, "strike_grievance", 45) and r.strike_timer <= 0
                  and r.rclass != "WAR" and random.random() < 0.08):
                r.strike_timer = 30.0
                sim.stats["strikes"] += 1
                sim.log(f"STRIKE: {r.name} downs tools in protest!", 2, "POLITICS", (r.x, r.y))
                sim.popup(r.x, r.y, "STRIKE!", (255, 220, 90))
                self.incident(2.0, "strike")

    def run_summit(self):
        sim = self.sim
        gd, gc = self.leader("DIR"), self.leader("COM")
        if self.summit is None:
            self.summit_cd -= 1.0
            if (self.stage != "PEACE" or self.tension >= 25) and self.treaty <= 0 and gd and gc and self.summit_cd <= 0:
                self.summit = {"t": 0.0}
                sim.log(f"SUMMIT: {gd.name} and {gc.name} agree to meet at the Command Hub.", 2, "POLITICS")
            return
        self.summit["t"] += 1.0
        if not (gd and gc):
            sim.log("SUMMIT cancelled: a governor is out of action.", 2, "POLITICS")
            self.summit, self.summit_cd = None, 60.0
        elif self.summit["t"] > 110:
            sim.log("SUMMIT collapses - the governors never managed to meet.", 2, "POLITICS")
            self.incident(3.0, "failed summit")
            self.summit, self.summit_cd = None, 80.0
        elif abs(gd.x - gc.x) + abs(gd.y - gc.y) <= 3:
            self.negotiate(gd, gc)

    def negotiate(self, gd, gc):
        sim = self.sim
        p = 0.35 + 0.015 * (gd.wisdom + gc.wisdom) + self.familiarity / 300.0
        for g in (gd, gc):
            p += {"MENTOR": 0.12, "MICROMANAGER": 0.0, "TYRANT": -0.22}[g.cls_rules["method"]]
            p += -0.08 if g.cls_rules["style"] == "PURGER" else 0.0
        if self.tension > 50:
            p -= (self.tension - 50) / 200.0
        p = max(0.05, min(0.9, p))
        sim.stats["summits"] += 1
        if random.random() < p:
            self.tension = max(0.0, self.tension - 35.0)
            self.treaty = 240.0
            self.familiarity = min(100.0, self.familiarity + 10.0)
            sim.stats["treaties"] += 1
            sim.log(f"TREATY: {gd.name} and {gc.name} sign a peace accord ({p:.0%} odds)!", 3, "POLITICS", (gd.x, gd.y))
            sim.emit("treaty")
            sim.popup(gd.x, gd.y, "TREATY!", (140, 255, 190))
            for g in (gd, gc):
                g.add_ccc(dop=25.0, cor=-20.0, adr=-20.0)
            self.summit_cd = 200.0
        else:
            self.incident(6.0, "failed talks")
            sim.log(f"TALKS COLLAPSE: {gd.name} and {gc.name} part in anger ({p:.0%} odds).", 3, "POLITICS", (gd.x, gd.y))
            for g in (gd, gc):
                g.add_ccc(adr=15.0, mult=sim.stress_mult)
            self.summit_cd = 70.0
        self.summit = None

    def check_collapse(self):
        """One side wiped out in a civil war: the survivors absorb everyone and the war is over."""
        sim = self.sim
        for loser, winner in (("DIR", "COM"), ("COM", "DIR")):
            members = [r for r in sim.robots if r.faction == loser]
            if not [r for r in members if r.state != "OFFLINE"]:
                sim.log(f"The {FACTION_NAMES[loser]} has fallen! The {FACTION_NAMES[winner]} rules alone.", 3, "POLITICS")
                for r in members:
                    r.faction = winner
                    r.grievance = 20.0
                self.tension, self.stage = 20.0, "PEACE"
                self.treaty = 0.0
                return

    # ------------------------------------------------------------------ serialisation
    def to_dict(self):
        return {k: getattr(self, k) for k in ("tension", "familiarity", "stage", "treaty", "quiet", "clock",
                                              "summit", "summit_cd", "last_why")}

    def load(self, d):
        for k, v in d.items():
            setattr(self, k, v)
