"""Bodies and roles.

A BODY is three stats on a fixed budget:  POWER + MIND (= wisdom) + SPEED = 18.
A ROLE is a job (the old 'class').  Each role has a FIT = weighted stats, and the colony keeps a table of
organisation (seats per role).  When seats empty, the colony fills them:

   surplus robots first  ->  promotion of a robot whose fit is good enough  ->  conscription (after a wait, with a penalty)

Brakes on flapping: retraining time (helpless meanwhile), a cooldown after every change, and a new role
starts at low skill.  Fixers (PIPE/ELECTRIC) are the commodity workforce: their fit is 6 for everybody.
"""
import random
from collections import Counter

import blueprints as BP

ELITE = ("GOVERNOR", "WAR", "SPY")
FIXERS = ("PIPE", "ELECTRIC")
ROLES = ELITE + FIXERS
PRIORITY = ("GOVERNOR", "WAR", "SPY", "PIPE", "ELECTRIC")
STATUS = {"GOVERNOR": 4, "WAR": 3, "SPY": 2, "PIPE": 1, "ELECTRIC": 1}
FIT_W = {"WAR": (0.70, 0.10, 0.20), "GOVERNOR": (0.15, 0.70, 0.15), "SPY": (0.0, 0.30, 0.70),
         "PIPE": (1 / 3, 1 / 3, 1 / 3), "ELECTRIC": (1 / 3, 1 / 3, 1 / 3)}      # (power, mind, speed)
FIT_MIN = {"WAR": 7.2, "GOVERNOR": 7.2, "SPY": 7.0}
TRAIN_TIME = {"GOVERNOR": 40.0, "WAR": 30.0, "SPY": 25.0, "PIPE": 15.0, "ELECTRIC": 15.0}
MATCH = {"WAR": (9, 4, 5), "GOVERNOR": (4, 9, 5), "SPY": (4, 5, 9)}               # (power, mind, speed) of a well-matched body
PRIMARY = {"WAR": "power", "GOVERNOR": "wisdom", "SPY": "speed"}
BUDGET = 18
RETRAIN_COOLDOWN = 240.0
GRACE = 45.0              # an offline robot's seat counts as vacant after this long
CONSCRIPT_AFTER = 90.0    # seconds a seat stays empty before somebody is drafted into it
TICK = 5.0


def set_body(r, power, mind, speed):
    r.power, r.wisdom, r.speed = float(power), float(mind), float(speed)
    r.hp_max = 76.0 + 4.0 * r.power
    r.hp = r.hp_max


def slot_body(r, slot):
    """Varied mind and body chosen by a robot's place in its colony, so mirrored colonies get identical sets."""
    rng = random.Random(104729 * (slot + 1))
    r.wisdom = rng.randint(3, 9)
    random_body(r, key=slot)


def random_body(r, key=None):
    """A random split of the budget.  Uses its own RNG so the main simulation stream is untouched."""
    rng = random.Random(7919 * (r.id if key is None else key) + 13)
    remaining = BUDGET - r.wisdom
    lo, hi = max(3, int(remaining) - 12), min(12, int(remaining) - 3)
    power = rng.randint(lo, hi)
    set_body(r, power, r.wisdom, remaining - power)


def refit_body(r, power, speed):
    """Keep this mind, and share the rest of the budget between power and speed in the given proportion."""
    rest = BUDGET - r.wisdom
    lo, hi = max(3.0, rest - 12.0), min(12.0, rest - 3.0)
    p = max(lo, min(hi, rest * power / (power + speed)))
    set_body(r, p, r.wisdom, rest - p)


class RoleMarket:
    def __init__(self, sim):
        self.sim = sim
        self.seats = {}
        self.clock = 0.0
        self.vacant_since = {}

    def setup(self):
        self.seats = {}
        for r in self.sim.robots:
            if r.faction in ("DIR", "COM") and r.rclass in ROLES:
                self.seats.setdefault(r.faction, {k: 0 for k in ROLES})[r.rclass] += 1

    # ------------------------------------------------------------------ fit & efficiency
    @staticmethod
    def fit(r, role):
        w = FIT_W[role]
        return w[0] * r.power + w[1] * r.wisdom + w[2] * r.speed

    def efficiency(self, r):
        """How well this robot does its current job (1.0 = a trained robot with a body of average fit)."""
        if not self.sim.bodies or r.rclass not in ROLES:
            return 1.0
        stat = max(0.6, min(1.5, 1.0 + 0.12 * (self.fit(r, r.rclass) - 6.0)))
        return stat * (0.6 + 0.4 * r.skill.get(r.rclass, 90.0) / 100.0)

    def practice(self, r, dt):
        """Skill grows with work (faster for quick minds); stats drift towards the role's key stat if development is on."""
        if r.state not in ("WORKING", "MOVING") or r.rclass not in ROLES:
            return
        r.skill[r.rclass] = min(100.0, r.skill.get(r.rclass, 90.0) + (1.0 / 6.0) * (r.wisdom / 6.0) * dt)
        key = PRIMARY.get(r.rclass)
        if self.sim.development and key and getattr(r, key) < 11.99:
            donors = [s for s in ("power", "wisdom", "speed") if s != key and getattr(r, s) > 3.05]
            if donors:
                d = max(donors, key=lambda s: getattr(r, s))
                amt = min(0.003 * dt, getattr(r, d) - 3.0)
                setattr(r, d, getattr(r, d) - amt)
                setattr(r, key, getattr(r, key) + amt)
                new_max = 76.0 + 4.0 * r.power
                r.hp = min(new_max, r.hp + max(0.0, new_max - r.hp_max))
                r.hp_max = new_max

    # ------------------------------------------------------------------ the market
    def update(self, dt):
        if not self.sim.mobility:
            return
        self.clock += dt
        if self.clock < TICK:
            return
        self.clock -= TICK
        for fac in list(self.seats):
            self.balance(fac)

    @staticmethod
    def role_of(r):
        return r.pending_role or r.rclass

    def balance(self, fac):
        sim = self.sim
        policy = sim.doctrine(fac, "role_policy", "assign")
        if policy == "fixed":
            return
        seats = sim.doctrine(fac, "seats", self.seats[fac])
        members = [r for r in sim.robots if r.faction == fac and (r.rclass in ROLES or r.pending_role)]
        present = [r for r in members if r.state != "OFFLINE" or sim.time - r.offline_since < GRACE]
        census = Counter(self.role_of(r) for r in present)
        vac = {role: seats.get(role, 0) - census.get(role, 0) for role in PRIORITY}
        for role in PRIORITY:
            key = (fac, role)
            if vac[role] > 0:
                self.vacant_since.setdefault(key, sim.time)
                sim.stats["vacancy_secs"] += vac[role] * TICK
            else:
                self.vacant_since.pop(key, None)

        def movable(r):
            return (r.state not in ("OFFLINE", "STUNNED", "OVERFLOW", "TRAINING", "STRIKING") and not r.rogue_flag
                    and r.role_cd <= 0 and r.pending_role is None and r.rclass in ROLES)
        surplus = []
        for role in PRIORITY:
            extra = census.get(role, 0) - seats.get(role, 0)
            if extra > 0:
                pool = sorted((r for r in present if self.role_of(r) == role and movable(r)), key=lambda r: self.fit(r, role))
                surplus += pool[:extra]

        for role in PRIORITY:
            while vac[role] > 0:
                reason, cand = "reassigned", self.pick(role, surplus, policy)
                if cand is None and role in ELITE:
                    fixers = [r for r in present if movable(r) and self.role_of(r) in FIXERS and r not in surplus]
                    cand, reason = self.pick(role, fixers, policy, FIT_MIN[role]), "promoted"
                    age = sim.time - self.vacant_since.get((fac, role), sim.time)
                    if cand is None and age >= (45.0 if role == "GOVERNOR" else CONSCRIPT_AFTER):
                        others = [r for r in present if movable(r) and self.role_of(r) != role and r not in surplus
                                  and not (self.role_of(r) in ELITE and census.get(self.role_of(r), 0) <= seats.get(self.role_of(r), 0))]
                        cand, reason = self.pick(role, others, policy), "conscripted"
                if cand is None:
                    break
                old = self.role_of(cand)
                if cand in surplus:
                    surplus.remove(cand)
                else:
                    vac[old] = vac.get(old, 0) + 1
                self.begin_training(cand, role, reason, policy)
                vac[role] -= 1

    def pick(self, role, pool, policy, min_fit=None):
        ok = [r for r in pool if min_fit is None or self.fit(r, role) >= min_fit]
        if not ok:
            return None
        if policy == "free":                      # self-selection: whoever steps forward
            return random.choice(ok)
        return max(ok, key=lambda r: (self.fit(r, role), r.skill.get(role, 0.0)))   # the colony picks its best match

    # ------------------------------------------------------------------ changing role
    def begin_training(self, r, role, reason, policy="assign"):
        sim = self.sim
        old = self.role_of(r)
        step = STATUS[role] - STATUS[old]
        r.pending_role, r.train_timer = role, TRAIN_TIME[role]
        r.state, r.target, r.waypoint, r.rogue_flag, r.pursuing = "TRAINING", None, None, False, None
        r.role_cd = RETRAIN_COOLDOWN
        sim.stats["role_changes"] += 1
        if reason == "conscripted":
            sim.stats["conscripts"] += 1
        if step > 0:
            r.add_ccc(dop=15.0)
        elif step < 0 and policy != "free":
            r.grievance += 6.0 * -step            # being posted down is humiliating
        word = {"promoted": "PROMOTION", "conscripted": "CONSCRIPTION", "reassigned": "REASSIGNED"}[reason]
        fit = self.fit(r, role)
        imp = 2 if role in ELITE else 1
        sim.log(f"{word}: {r.name} ({old}) is retraining as {role} (fit {fit:.1f})", imp, "LIFE", (r.x, r.y))
        sim.emit("promote", x=r.x, y=r.y)
        sim.role_log.append((round(sim.time, 1), r.name, old, role, reason))

    def apply_role(self, r, role):
        sim = self.sim
        old = r.rclass
        r.rule_memory[old] = dict(r.cls_rules)
        r.rclass = role
        r.cls_rules = dict(r.rule_memory.get(role) or BP.STANDARD_RULES[role][1])
        r.skill.setdefault(role, 15.0)
        r.pending_role, r.train_timer, r.state = None, 0.0, "IDLE"
        r.target, r.waypoint, r.carrying = None, None, None
        sim.popup(r.x, r.y, role, (255, 235, 140))
        sim.log(f"{r.name} completes training: now a {role} (skill {r.skill[role]:.0f}%)", 1, "LIFE", (r.x, r.y))

    def reboot(self, r):
        """Re-activated (rescued or rebuilt): training and skills are lost; an elite drops to the bottom rung."""
        sim = self.sim
        old = r.rclass
        # only demote where the market can promote again; otherwise the job would be lost for good
        climbable = (sim.mobility and r.faction in self.seats
                     and sim.doctrine(r.faction, "role_policy", "assign") != "fixed")
        if climbable and old in ELITE:
            seats = sim.doctrine(r.faction, "seats", self.seats.get(r.faction, {}))
            have = Counter(o.rclass for o in sim.robots if o is not r and o.faction == r.faction)
            r.rclass = max(FIXERS, key=lambda k: seats.get(k, 0) - have[k])
            r.cls_rules = dict(BP.STANDARD_RULES[r.rclass][1])
        r.skill, r.rule_memory = {r.rclass: 15.0}, {}
        r.pending_role, r.train_timer = None, 0.0     # role_cd stays: a reset is no shortcut back up
        sim.popup(r.x, r.y - 1, "RESET", (255, 110, 90))
        sim.log(f"RESET: {r.name} is re-activated reset: a novice {r.rclass}", 2, "LIFE", (r.x, r.y))
        sim.role_log.append((round(sim.time, 1), r.name, old, r.rclass, "reset"))

    # ------------------------------------------------------------------ serialisation
    def to_dict(self):
        return {"seats": self.seats, "clock": self.clock,
                "vacant": [[f, role, t] for (f, role), t in self.vacant_since.items()]}

    def load(self, d):
        self.seats, self.clock = d["seats"], d["clock"]
        self.vacant_since = {(f, role): t for f, role, t in d["vacant"]}
