"""The Robot: physical stats, Chemical Chaos Component (CCC) and rule DNA."""
import random
from config import UNIVERSAL_RULES, CLASS_RULES


def random_rules(rclass):
    uni = {slot: random.choice(opts) for slot, opts in UNIVERSAL_RULES.items()}
    cls = {slot: random.choice(opts) for slot, opts in CLASS_RULES[rclass].items()}
    return uni, cls


def mutate_rules(rclass, uni_rules, cls_rules):
    """Return (uni, cls, description) with one random rule slot changed."""
    uni, cls = dict(uni_rules), dict(cls_rules)
    if random.random() < 0.5:
        slot = random.choice(list(uni.keys()))
        old = uni[slot]
        uni[slot] = random.choice([r for r in UNIVERSAL_RULES[slot] if r != old])
        return uni, cls, f"{slot}: {old}->{uni[slot]}"
    slot = random.choice(list(cls.keys()))
    old = cls[slot]
    cls[slot] = random.choice([r for r in CLASS_RULES[rclass][slot] if r != old])
    return uni, cls, f"{slot}: {old}->{cls[slot]}"


class Robot:
    def __init__(self, rid, name, rclass, x, y, uni_rules, cls_rules, faction="NEU"):
        self.id = rid
        self.faction = faction     # DIR (Directorate) / COM (Commons) / NEU (independent)
        self.grievance = 0.0       # resentment: drives strikes and defection
        self.strike_timer = 0.0
        self.pursuing = None       # id of the robot a War unit is currently going after
        self.scan_cd = 0.0
        self.immunity = 0.0        # recently arrested: police leave you alone for a while
        # body + role mobility (only active in scenarios with bodies/mobility switched on)
        self.power = 6.0           # POWER + MIND (= wisdom) + SPEED always sum to the body budget (18)
        self.speed = 6.0
        self.hp_max = 100.0
        self.skill = {}            # role -> 0..100 proficiency
        self.rule_memory = {}      # role -> the cartridge rules it had when it last held that role
        self.pending_role = None   # role being trained for
        self.train_timer = 0.0
        self.role_cd = 0.0         # no further role change until this runs out
        self.offline_since = -1.0
        self.name = name
        self.rclass = rclass
        self.x, self.y = x, y
        self.vx, self.vy = float(x), float(y)   # smooth visual position
        self.home_x, self.home_y = x, y

        # Core physical stats
        self.battery = random.uniform(75.0, 100.0)
        self.hp = 100.0
        self.wisdom = random.randint(3, 9)
        self.volatility = random.uniform(0.7, 1.3)

        # 3-Channel Chemical Chaos Component (CCC)
        self.dopamine = random.uniform(40.0, 65.0)
        self.cortisol = random.uniform(10.0, 30.0)
        self.adrenaline = random.uniform(10.0, 30.0)
        self.trauma = 0

        # Chassis + Module rule DNA
        self.uni_rules = dict(uni_rules)
        self.cls_rules = dict(cls_rules)

        # State & memory
        self.state = "IDLE"  # IDLE MOVING WORKING CHARGING HEALING CONFUSED OVERFLOW OFFLINE STUNNED STRIKING
        self.thought = "Booting systems..."
        self.target = None
        self.state_timer = 0.0
        self.move_cooldown = 0.0
        self.known_faults = []     # (x, y, kind)
        self.skip = {}             # fault -> sim time until which it's treated as unreachable
        self.rogue_flag = False
        self.condemned = False     # marked by a PURGER governor
        self.blocked_ticks = 0
        self.waypoint = None       # wander destination
        self.wp_timer = 0.0
        self.dwell = 0.0
        self.boost_timer = 0.0     # MICROMANAGER pressure: works faster for a while
        self.action_cd = 0.0
        self.carrying = None       # BUILDER: scrap being rebuilt
        self.build_progress = 0.0

    # ---- chemistry -------------------------------------------------------
    def clamp_ccc(self):
        self.dopamine = max(0.0, min(100.0, self.dopamine))
        self.cortisol = max(0.0, min(100.0, self.cortisol))
        self.adrenaline = max(0.0, min(100.0, self.adrenaline))

    def add_ccc(self, dop=0.0, cor=0.0, adr=0.0, mult=1.0):
        if cor > 0 and self.cls_rules.get("style") == "ALARMIST":
            cor *= 1.5  # alarmists panic more easily
        self.dopamine += dop
        self.cortisol += cor * self.volatility * mult
        self.adrenaline += adr * self.volatility * mult
        self.clamp_ccc()

    @property
    def mind(self):
        return self.wisdom

    def is_confused(self):
        return self.dopamine > 70 and (self.cortisol > 70 or self.adrenaline > 70)

    def mutate_random_rule(self):
        self.uni_rules, self.cls_rules, desc = mutate_rules(self.rclass, self.uni_rules, self.cls_rules)
        self.thought = f"MUTATED {desc}"
        self.trauma = 0
        self.condemned = False
        return desc

    # ---- persistence -----------------------------------------------------
    def to_dict(self):
        d = {k: getattr(self, k) for k in (
            "id", "name", "rclass", "x", "y", "home_x", "home_y", "battery", "hp", "wisdom",
            "volatility", "dopamine", "cortisol", "adrenaline", "trauma", "state", "thought",
            "state_timer", "move_cooldown", "rogue_flag", "condemned", "blocked_ticks", "wp_timer",
            "dwell", "boost_timer", "action_cd", "build_progress", "carrying", "faction", "grievance",
            "strike_timer", "pursuing", "scan_cd", "immunity", "power", "speed", "hp_max", "pending_role",
            "train_timer", "role_cd", "offline_since")}
        d["skill"] = dict(self.skill)
        d["rule_memory"] = {k: dict(v) for k, v in self.rule_memory.items()}
        d["uni_rules"] = dict(self.uni_rules)
        d["cls_rules"] = dict(self.cls_rules)
        d["known_faults"] = [list(f) for f in self.known_faults]
        d["skip"] = [[list(f), t] for f, t in self.skip.items()]
        d["target"] = list(self.target) if self.target else None
        d["waypoint"] = list(self.waypoint) if self.waypoint else None
        return d

    @classmethod
    def from_dict(cls, d):
        r = cls(d["id"], d["name"], d["rclass"], d["x"], d["y"], d["uni_rules"], d["cls_rules"], d["faction"])
        for k, v in d.items():
            if k in ("uni_rules", "cls_rules", "known_faults", "target", "waypoint", "skip", "skill", "rule_memory"):
                continue
            setattr(r, k, v)
        r.known_faults = [tuple(f) for f in d["known_faults"]]
        r.skill = dict(d["skill"])
        r.rule_memory = {k: dict(v) for k, v in d["rule_memory"].items()}
        r.skip = {tuple(f): t for f, t in d.get("skip", [])}
        r.target = tuple(d["target"]) if d["target"] else None
        r.waypoint = tuple(d["waypoint"]) if d["waypoint"] else None
        r.vx, r.vy = float(r.x), float(r.y)
        return r
