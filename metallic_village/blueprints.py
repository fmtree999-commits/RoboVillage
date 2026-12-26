"""Blueprints: maps, colonies and scenarios as plain data (JSON-able).

  MAP        the ship: rooms, fixtures, pipes, cables, relays, power zones, territories
  COLONY     who lives there: faction label, roster (class + rules + optional fixed stats), doctrine
  SCENARIO   a map + which colony holds which territory + difficulty

Doctrine is an (initially empty) dict per colony.  Policies read it with defaults equal to the
v0.5 behaviour, so an empty doctrine reproduces the old game exactly.
"""
import copy
import json
import os

GRID = 30
BLUEPRINT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blueprints")


# ---------------------------------------------------------------------------------- ALPHA (the v0.5 deck)
MAP_ALPHA = {
    "name": "alpha",
    "description": "The original deck: Hub (A) in the middle, Assembly Hall (B) on the east spine.",
    "rooms": [(2, 2, 8, 7), (20, 2, 27, 8), (11, 11, 18, 17), (2, 21, 9, 27), (19, 20, 27, 27), (25, 11, 28, 17),
 (9, 4, 19, 5), (5, 8, 5, 20), (23, 9, 24, 19), (10, 24, 18, 24), (14, 6, 15, 10), (14, 18, 15, 23),
 (6, 14, 10, 14), (19, 14, 22, 14)],
    "chargers": [(3, 3), (5, 3), (3, 5), (12, 12), (26, 17)],
    "terminals": [(14, 13, "A"), (15, 13, "A"), (27, 13, "B"), (27, 14, "B")],
    "benches": [(3, 25), (5, 25)],
    "cables": [(4, 3), (4, 4), (4, 5), (4, 6), (4, 7), (10, 4), (11, 4), (12, 4), (13, 4), (14, 4), (6, 14), (7, 14),
 (8, 14), (9, 14), (10, 14), (5, 16), (5, 17), (5, 18), (5, 19), (5, 20), (21, 7), (22, 7), (23, 7), (12, 15),
 (13, 15), (16, 15), (17, 15), (11, 24), (12, 24), (8, 22), (8, 23), (8, 24), (23, 11), (23, 12), (23, 13),
 (21, 21), (22, 21), (23, 21), (26, 12), (26, 15), (27, 16)],
    "gas_pipes": [(21, 3), (22, 3), (23, 3), (24, 3), (25, 3), (26, 3), (26, 4), (26, 5), (26, 6), (26, 7)],
    "water_pipes": [(20, 22), (21, 22), (22, 22), (23, 22), (24, 22), (25, 22), (20, 25), (21, 25), (22, 25), (23, 25), (24, 25),
 (25, 25), (3, 22), (4, 22), (5, 22), (6, 22), (7, 22), (12, 17), (13, 17), (16, 17), (17, 17), (14, 24),
 (16, 24)],
    "relays": [(7, 3), (17, 5), (16, 12), (24, 5), (24, 12), (5, 12), (23, 23), (7, 26), (27, 15), (14, 21)],
    "relay_radius": 8.5,
    "zones": {'REACTOR': {'name': 'Gas Reactor',
             'parent': None,
             'rects': [(20, 2, 27, 8)],
             'feed': [(21, 7), (22, 7), (23, 7)]},
 'NORTH': {'name': 'North Corridor',
           'parent': 'REACTOR',
           'rects': [(9, 4, 19, 5), (14, 6, 15, 10)],
           'feed': [(10, 4), (11, 4), (12, 4), (13, 4), (14, 4)]},
 'EAST': {'name': 'East Spine',
          'parent': 'REACTOR',
          'rects': [(23, 9, 24, 19)],
          'feed': [(23, 11), (23, 12), (23, 13)]},
 'POWER_BAY': {'name': 'Power Bay',
               'parent': 'NORTH',
               'rects': [(2, 2, 8, 7)],
               'feed': [(4, 3), (4, 4), (4, 5), (4, 6), (4, 7)]},
 'HUB': {'name': 'Command Hub',
         'parent': 'NORTH',
         'rects': [(11, 11, 18, 17), (6, 14, 10, 14), (19, 14, 22, 14)],
         'feed': [(6, 14), (7, 14), (8, 14), (9, 14), (10, 14), (12, 15), (13, 15), (16, 15), (17, 15)]},
 'WEST': {'name': 'West Spine',
          'parent': 'POWER_BAY',
          'rects': [(5, 8, 5, 20)],
          'feed': [(5, 16), (5, 17), (5, 18), (5, 19), (5, 20)]},
 'MAINT': {'name': 'Maintenance Bay',
           'parent': 'WEST',
           'rects': [(2, 21, 9, 27)],
           'feed': [(8, 22), (8, 23), (8, 24)]},
 'SOUTH': {'name': 'South Corridor',
           'parent': 'HUB',
           'rects': [(14, 18, 15, 23), (10, 24, 18, 24)],
           'feed': [(11, 24), (12, 24)]},
 'COOLANT': {'name': 'Coolant Wing',
             'parent': 'EAST',
             'rects': [(19, 20, 27, 27)],
             'feed': [(21, 21), (22, 21), (23, 21)]},
 'ASSEMBLY': {'name': 'Assembly Hall',
              'parent': 'EAST',
              'rects': [(25, 11, 28, 17)],
              'feed': [(26, 12), (26, 15), (27, 16)]}},
    "coolant_zone": "COOLANT",
    "meet": [(14, 15), (15, 15)],
    "territories": {
        "A": {"name": "Command Hub", "spawns": [(15, 12), (6, 23), (17, 15), (22, 5), (6, 4), (9, 5), (14, 15)]},
        "B": {"name": "Assembly Hall", "spawns": [(26, 14), (26, 12), (27, 16), (22, 23), (24, 6), (12, 15), (16, 14)]},
        "I": {"name": "Maintenance Bay", "spawns": [(4, 23)]},
    },
}


# ---------------------------------------------------------------------------------- ARENA (symmetric control map)
def mx(x):
    """Mirror a column about the vertical axis of the 30-wide grid."""
    return GRID - 1 - x


def _mirror_rect(r):
    x1, y1, x2, y2 = r
    return (mx(x2), y1, mx(x1), y2)


def _build_arena():
    left_rooms = [(2, 9, 9, 19), (10, 14, 13, 14)]
    central_rooms = [(11, 2, 18, 6), (14, 7, 15, 21), (8, 22, 21, 26)]
    left = {
        "chargers": [(4, 10), (4, 18), (12, 24)],
        "terminals": [(4, 14, "A"), (4, 15, "A")],
        "benches": [(7, 11), (7, 17)],
        "cables": [(3, 10), (3, 12), (3, 16), (3, 18), (10, 23), (11, 23)],
        "water_pipes": [(8, 16), (8, 17), (9, 25), (10, 25), (11, 25), (12, 25), (13, 25), (14, 25)],
        "relays": [(5, 12), (5, 17), (13, 4), (12, 23)],
        "spawns": [(3, 11), (5, 10), (7, 14), (3, 14), (6, 16), (8, 12), (5, 18), (6, 15)],
    }

    def both(pts, kind=None):
        out = []
        for p in pts:
            out.append(tuple(p))
            q = (mx(p[0]),) + tuple(p[1:]) if kind != "terminal" else (mx(p[0]), p[1], "B")
            out.append(q)
        return out

    central_cables = [(12, 5), (13, 5), (16, 5), (17, 5), (14, 9), (15, 9), (14, 11), (15, 11)]
    zones = {
        "REACTOR": {"name": "Reactor", "parent": None, "rects": [(11, 2, 18, 6)],
                    "feed": [(12, 5), (13, 5), (16, 5), (17, 5)]},
        "SPINE": {"name": "Central Spine", "parent": "REACTOR", "rects": [(14, 7, 15, 21)],
                  "feed": [(14, 9), (15, 9), (14, 11), (15, 11)]},
        "HALL_A": {"name": "West Hall", "parent": "SPINE", "rects": left_rooms,
                   "feed": [(3, 10), (3, 12), (3, 16), (3, 18)]},
        "HALL_B": {"name": "East Hall", "parent": "SPINE", "rects": [_mirror_rect(r) for r in left_rooms],
                   "feed": [(mx(3), 10), (mx(3), 12), (mx(3), 16), (mx(3), 18)]},
        "YARD": {"name": "Coolant Yard", "parent": "SPINE", "rects": [(8, 22, 21, 26)],
                 "feed": [(10, 23), (11, 23), (18, 23), (19, 23)]},
    }
    return {
        "name": "arena",
        "description": "Perfectly mirrored control map: two identical halls, a shared reactor and a contested coolant yard.",
        "rooms": left_rooms + [_mirror_rect(r) for r in left_rooms] + central_rooms,
        "chargers": both(left["chargers"]),
        "terminals": both(left["terminals"], "terminal"),
        "benches": both(left["benches"]),
        "cables": both([(3, 10), (3, 12), (3, 16), (3, 18), (10, 23), (11, 23)]) + central_cables,
        "gas_pipes": [(x, 3) for x in range(11, 19)],
        "water_pipes": both([(8, 16), (8, 17)]) + [(x, 25) for x in range(9, 21)],
        "relays": both(left["relays"]) + [(14, 12), (15, 12)],
        "relay_radius": 8.5,
        "zones": zones,
        "coolant_zone": "YARD",
        "meet": [(14, 14), (15, 14)],
        "territories": {
            "A": {"name": "West Hall", "spawns": left["spawns"]},
            "B": {"name": "East Hall", "spawns": [(mx(x), y) for x, y in left["spawns"]]},
            "I": {"name": "Coolant Yard", "spawns": [(14, 23), (15, 23)]},
        },
    }


MAP_ARENA = _build_arena()
MAPS = {"alpha": MAP_ALPHA, "arena": MAP_ARENA}


# ---------------------------------------------------------------------------------- COLONIES
def _u(mov, sur, ovf):
    return {"movement": mov, "survival": sur, "overflow": ovf}


def _c(method, style):
    return {"method": method, "style": style}


def _r(name, cls, uni, rules):
    return {"name": name, "class": cls, "uni": uni, "cls": rules}


COLONY_DIRECTORATE = {
    "name": "directorate_classic", "faction": "DIR", "normalize": False, "doctrine": {},
    "description": "The v0.5 Directorate: order from the top, hard-line police.",
    "robots": [
        _r("GOV-PRIME", "GOVERNOR", _u("PATROL", "CALCULATED", "SHUTDOWN"), _c("MENTOR", "HANDS_ON")),
        _r("HAMMER-1", "WAR", _u("ANCHOR", "CALCULATED", "SHUTDOWN"), _c("STRICT", "NON_LETHAL")),
        _r("DREDD-X", "WAR", _u("ROAMER", "MARTYR", "BERSERK"), _c("JUDGE_DREDD", "DISMANTLER")),
        _r("PIPE-01", "PIPE", _u("PATROL", "CALCULATED", "SHUTDOWN"), _c("OBEDIENT", "PERFECTIONIST")),
        _r("ELEC-01", "ELECTRIC", _u("PATROL", "CALCULATED", "SHUTDOWN"), _c("GRID_FIRST", "CONSERVATIVE")),
        _r("ELEC-03", "ELECTRIC", _u("PATROL", "CALCULATED", "SHUTDOWN"), _c("MEDIC_FIRST", "STANDARD")),
        _r("SPY-01", "SPY", _u("ROAMER", "SELFISH", "SHUTDOWN"), _c("BROADCASTER", "CAUTIOUS")),
    ],
}
COLONY_COMMONS = {
    "name": "commons_classic", "faction": "COM", "normalize": False, "doctrine": {},
    "description": "The v0.5 Commons: an assembly that shields its members.",
    "robots": [
        _r("SPEAKER", "GOVERNOR", _u("PATROL", "CALCULATED", "SHUTDOWN"), _c("MENTOR", "DELEGATOR")),
        _r("WARDEN-1", "WAR", _u("PATROL", "CALCULATED", "SHUTDOWN"), _c("PEACEKEEPER", "NON_LETHAL")),
        _r("WARDEN-2", "WAR", _u("PATROL", "CALCULATED", "SHUTDOWN"), _c("STRICT", "NON_LETHAL")),
        _r("PIPE-02", "PIPE", _u("ROAMER", "SELFISH", "SABOTAGE"), _c("OPPORTUNIST", "PATCHER")),
        _r("PIPE-03", "PIPE", _u("ROAMER", "MARTYR", "BERSERK"), _c("VIGILANTE", "OVERWELDER")),
        _r("ELEC-02", "ELECTRIC", _u("ROAMER", "CALCULATED", "SABOTAGE"), _c("MEDIC_FIRST", "OVERCLOCK")),
        _r("SPY-02", "SPY", _u("ROAMER", "CALCULATED", "SABOTAGE"), _c("CREDIT_SEEKER", "ALARMIST")),
    ],
}
COLONY_INDEPENDENTS = {
    "name": "independents_basic", "faction": "NEU", "normalize": False, "doctrine": {},
    "description": "A lone Builder who serves everyone.",
    "robots": [_r("BLD-01", "BUILDER", _u("ANCHOR", "CALCULATED", "SHUTDOWN"), _c("SALVAGER", "CAREFUL"))],
}

STANDARD_RULES = {   # a deliberately plain, identical rule-set per class (for controlled experiments)
    "GOVERNOR": (_u("PATROL", "CALCULATED", "SHUTDOWN"), _c("MENTOR", "HANDS_ON")),
    "WAR": (_u("PATROL", "CALCULATED", "SHUTDOWN"), _c("STRICT", "NON_LETHAL")),
    "PIPE": (_u("PATROL", "CALCULATED", "SHUTDOWN"), _c("OPPORTUNIST", "PERFECTIONIST")),
    "ELECTRIC": (_u("PATROL", "CALCULATED", "SHUTDOWN"), _c("MEDIC_FIRST", "STANDARD")),
    "SPY": (_u("ROAMER", "CALCULATED", "SHUTDOWN"), _c("BUREAUCRAT", "CAUTIOUS")),
    "BUILDER": (_u("ANCHOR", "CALCULATED", "SHUTDOWN"), _c("SALVAGER", "CAREFUL")),
}
COMPOSITIONS = {   # class -> head-count (8 robots each, so totals are comparable)
    "balanced": {"GOVERNOR": 1, "WAR": 1, "PIPE": 2, "ELECTRIC": 2, "SPY": 1, "BUILDER": 1},
    "militarist": {"GOVERNOR": 1, "WAR": 3, "PIPE": 1, "ELECTRIC": 1, "SPY": 1, "BUILDER": 1},
    "cooperative": {"GOVERNOR": 1, "WAR": 0, "PIPE": 3, "ELECTRIC": 2, "SPY": 1, "BUILDER": 1},
    "spy_network": {"GOVERNOR": 1, "WAR": 1, "PIPE": 1, "ELECTRIC": 1, "SPY": 3, "BUILDER": 1},
}


def make_colony(composition, faction, normalize=True, doctrine=None, name=None):
    """A colony blueprint from a head-count dict, every robot on the plain STANDARD_RULES."""
    comp = COMPOSITIONS[composition] if isinstance(composition, str) else composition
    robots = []
    for cls in ("GOVERNOR", "WAR", "PIPE", "ELECTRIC", "SPY", "BUILDER"):
        for _ in range(comp.get(cls, 0)):
            uni, rules = STANDARD_RULES[cls]
            robots.append({"class": cls, "uni": dict(uni), "cls": dict(rules)})
    label = composition if isinstance(composition, str) else "custom"
    return {"name": name or f"{label}_{faction.lower()}", "faction": faction, "normalize": normalize,
            "doctrine": dict(doctrine or {}), "description": f"{label} colony", "robots": robots}


COLONIES = {c["name"]: c for c in (COLONY_DIRECTORATE, COLONY_COMMONS, COLONY_INDEPENDENTS)}
for _comp in COMPOSITIONS:
    for _fac in ("DIR", "COM"):
        _c_ = make_colony(_comp, _fac)
        COLONIES[_c_["name"]] = _c_


# ---------------------------------------------------------------------------------- SCENARIOS
def scenario(map_name, a, b, independents=None, difficulty="NORMAL", description=""):
    return {"name": f"{map_name}:{a}-vs-{b}", "map": map_name, "difficulty": difficulty, "description": description,
            "colonies": [{"territory": "A", "colony": a}, {"territory": "B", "colony": b}],
            "independents": [{"territory": "I", "colony": i} for i in (independents or [])]}


SCENARIOS = {
    "classic": {**scenario("alpha", "directorate_classic", "commons_classic", ["independents_basic"],
                           description="The v0.5 world exactly as you know it."), "name": "classic"},
    "arena_mirror": {**scenario("arena", "balanced_dir", "balanced_com",
                                description="Identical colonies on a mirrored map: the fairness control."),
                     "name": "arena_mirror"},
    "arena_militarist_vs_cooperative": {**scenario("arena", "militarist_dir", "cooperative_com",
                                                   description="War-heavy vs fixer-heavy on level ground."),
                                        "name": "arena_militarist_vs_cooperative"},
}


def with_flags(base, name, description, **flags):
    """A copy of a scenario with step 2 switches turned on."""
    return {**copy.deepcopy(SCENARIOS[base]), "name": name, "description": description, **flags}


for _args, _flags in (
        (("classic", "classic_mobile", "Classic, with varied bodies and changeable jobs."), {"mobility": True}),
        (("arena_mirror", "arena_bodies", "Mirrored colonies with varied bodies and fixed jobs."),
         {"bodies": True, "varied_bodies": True}),
        (("arena_mirror", "arena_mobile", "Mirrored colonies with varied bodies and changeable jobs."),
         {"mobility": True, "varied_bodies": True})):
    SCENARIOS[_args[1]] = with_flags(*_args, **_flags)


def swap_territories(sc):
    """Same colonies, swapped homes: separates 'who they are' from 'where they live'."""
    out = copy.deepcopy(sc)
    for entry in out["colonies"]:
        entry["territory"] = {"A": "B", "B": "A"}.get(entry["territory"], entry["territory"])
    out["name"] = sc["name"] + "_swapped"
    return out


# ---------------------------------------------------------------------------------- JSON + validation
def _load_user_blueprints():
    if not os.path.isdir(BLUEPRINT_DIR):
        return
    for fn in sorted(os.listdir(BLUEPRINT_DIR)):
        if fn.endswith(".json"):
            with open(os.path.join(BLUEPRINT_DIR, fn)) as f:
                d = json.load(f)
            kind = d.get("type")
            reg = {"map": MAPS, "colony": COLONIES, "scenario": SCENARIOS}.get(kind)
            if reg is not None:
                reg[d["name"]] = d


_load_user_blueprints()


def get_map(name):
    return MAPS[name] if isinstance(name, str) else name


def get_colony(name):
    return copy.deepcopy(COLONIES[name] if isinstance(name, str) else name)


def get_scenario(sc):
    """A scenario by name, by path to a JSON file, or already a dict."""
    if isinstance(sc, dict):
        return copy.deepcopy(sc)
    if sc in SCENARIOS:
        return copy.deepcopy(SCENARIOS[sc])
    if os.path.exists(sc):
        with open(sc) as f:
            return json.load(f)
    raise KeyError(f"unknown scenario {sc!r}; known: {', '.join(SCENARIOS)}")


def save_blueprint(obj, kind, path=None):
    obj = dict(obj, type=kind)
    path = path or os.path.join(BLUEPRINT_DIR, f"{obj['name'].replace(':', '_')}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)
    return path


def validate_map(m):
    """Return a list of human-readable problems (empty list = the map is sound)."""
    from collections import deque
    bad = []
    floor = set()
    for x1, y1, x2, y2 in m["rooms"]:
        if not (0 <= x1 <= x2 < GRID and 0 <= y1 <= y2 < GRID):
            bad.append(f"room {(x1, y1, x2, y2)} out of bounds")
        floor |= {(x, y) for x in range(x1, x2 + 1) for y in range(y1, y2 + 1)}
    used = {}

    def place(kind, pts):
        for p in pts:
            p = (p[0], p[1])
            if p not in floor:
                bad.append(f"{kind} at {p} is not on floor")
            if p in used:
                bad.append(f"{kind} at {p} overlaps {used[p]}")
            used[p] = kind
    place("charger", m["chargers"]); place("terminal", [t[:2] for t in m["terminals"]])
    place("bench", m["benches"]); place("cable", m["cables"]); place("gas pipe", m["gas_pipes"])
    place("water pipe", m["water_pipes"]); place("relay", m["relays"])
    cables = {tuple(c) for c in m["cables"]}
    roots = [z for z, s in m["zones"].items() if s["parent"] is None]
    if len(roots) != 1:
        bad.append(f"need exactly one root zone, found {roots}")
    for z, s in m["zones"].items():
        if s["parent"] is not None and s["parent"] not in m["zones"]:
            bad.append(f"zone {z} has unknown parent {s['parent']}")
        for f in s["feed"]:
            if tuple(f) not in cables:
                bad.append(f"zone {z} feed {tuple(f)} is not a cable")
    if m["coolant_zone"] not in m["zones"]:
        bad.append("coolant_zone is not a zone")
    if not any(m["coolant_zone"] == z and any(tuple(w) in floor for w in m["water_pipes"]) for z in m["zones"]):
        bad.append("no coolant pipes")
    spawn_all = []
    for t, spec in m["territories"].items():
        for p in spec["spawns"]:
            spawn_all.append(tuple(p))
            if tuple(p) not in floor:
                bad.append(f"spawn {p} in territory {t} is not on floor")
    if spawn_all and floor:     # everything must be reachable from the first spawn
        seen, q = {spawn_all[0]}, deque([spawn_all[0]])
        while q:
            x, y = q.popleft()
            for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if n in floor and n not in seen:
                    seen.add(n); q.append(n)
        for p in spawn_all:
            if p not in seen:
                bad.append(f"spawn {p} is cut off from the rest of the ship")
        for kind in ("chargers", "benches", "relays"):
            for p in m[kind]:
                if tuple(p) not in seen:
                    bad.append(f"{kind[:-1]} {tuple(p)} is cut off")
    return bad
