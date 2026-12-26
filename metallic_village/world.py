"""World model: tiles, simulation engine, robot AI, god actions and (de)serialisation.

The simulation never draws anything.  Visual/audio feedback is emitted as plain dict events
(`sim.events`) that fx.py / audio.py consume, so the engine stays headless-testable.
Ship systems live in environment.py, the two governments in politics.py.
"""
import random
from collections import deque

from config import *  # noqa: F401,F403
from environment import Environment
import blueprints as BP
import roles as ROLE
from politics import Politics
from robot import Robot, mutate_rules, random_rules

STAT_KEYS = ["disasters", "blackouts", "explosions", "overflows", "offline_events", "rescues", "scrapped",
             "built", "mutations", "strikes", "defections", "treaties", "summits", "civil_wars", "arrests",
             "peak_pop"]
CAT_BY_WORD = (("DISASTER", "DISASTER"), ("EXPLOSION", "DISASTER"), ("BLACKOUT", "POWER"), ("GENERATOR", "POWER"))


class Tile:
    def __init__(self, x, y, kind="FLOOR"):
        self.x, self.y = x, y
        self.kind = kind  # FLOOR WALL CHARGER TERMINAL BENCH PIPE(gas) WATER CABLE RELAY
        self.health = 100.0
        self.powered = True
        self.patched = False   # quick-fixed by a PATCHER: holds, but decays twice as fast
        self.disabled = 0.0    # seconds a charger/terminal stays knocked out
        self.faction = "ALL"   # which government runs a terminal


class Simulation:
    MAX_ROBOTS = 20
    BUILD_TIME = 14.0
    PATCH_LEVEL = 70.0
    SAVE_VERSION = 7

    def __init__(self, seed=None, populate=True, difficulty=None, scenario="classic", fair_order=True):
        if seed is not None:
            random.seed(seed)
        self.scenario = BP.get_scenario(scenario)
        self.map = BP.get_map(self.scenario["map"])
        difficulty = difficulty or self.scenario.get("difficulty", "NORMAL")
        self.fair_order = fair_order     # shuffle update + path tie-breaking order (kills list-order bias)
        self.doctrines = {}              # faction -> dict of policy overrides (empty = v0.5 behaviour)
        self.grid = [[Tile(x, y) for y in range(GRID_SIZE)] for x in range(GRID_SIZE)]
        self.robots = []
        self.tickets = []          # shared board: (x, y, kind)
        self.ticket_owner = {}     # fault -> id of the Spy who reported it
        self.ticket_fac = {}       # fault -> faction of the reporting Spy
        self.false_alarms = set()
        self.scrap = []
        self.counters = {}
        self.next_id = 1
        self.events = []
        self.logs = ["Spaceship deck initialized."]
        self.story_feed = []       # notable moments: {t, msg, imp, cat, at}
        self._story_seen = {}
        self.stats = {k: 0 for k in STAT_KEYS}
        self.history = deque(maxlen=240)   # (t, dop, cor, adr, rogue, offline, tension) once per sim-second
        if self.scenario.get("mobility"):       # only then, so v0.5 stats (and golden digests) are unchanged
            self.stats.update(role_changes=0, conscripts=0, vacancy_secs=0.0)
        self.time = 0.0
        self._hist_clock = 0.0
        self._milestone = 0
        self.extinct_t = 0.0
        self._seen_standoff = False
        self.ended = None
        self.difficulty = difficulty
        self.paused = False
        self.sim_speed = 1
        self.stress_mult = 1.0
        self.entropy_rate = 1.2
        self.selected_robot = None
        self._floor = None
        self._tiles = [t for col in self.grid for t in col]
        self.critical = set()
        # step 2 switches: opt-in per scenario, all off in the v0.5/v0.6 worlds
        self.mobility = bool(self.scenario.get("mobility", False))
        self.bodies = self.mobility or bool(self.scenario.get("bodies", False))
        self.development = bool(self.scenario.get("development", False))
        self.match_roles = bool(self.scenario.get("match_roles", False))
        self.roles = ROLE.RoleMarket(self)
        self.role_log = []         # (t, name, old role, new role, reason)
        self.env = Environment(self)
        self.pol = Politics(self)
        if populate:
            self.build_deck()
            self.spawn_colonies()

    # ------------------------------------------------------------------ helpers
    @property
    def grid_online(self):
        return self.env.generator

    def log(self, msg, imp=0, cat="INFO", at=None):
        """imp 0: log only.  1: also the story feed.  2+: also the on-map news ticker."""
        self.logs.append(msg)
        if len(self.logs) > 12:
            self.logs.pop(0)
        if imp >= 1:
            last = self._story_seen.get(msg)
            if last is not None and self.time - last < 10:
                return
            self._story_seen[msg] = self.time
            if len(self._story_seen) > 300:
                self._story_seen.clear()
            if cat == "INFO":
                cat = next((c for w, c in CAT_BY_WORD if w in msg), "INFO")
            self.story_feed.append({"t": self.time, "msg": msg, "imp": imp, "cat": cat,
                                    "at": list(at) if at else None})
            if len(self.story_feed) > 400:
                del self.story_feed[:100]

    def emit(self, kind, **kw):
        kw["kind"] = kind
        self.events.append(kw)
        if kind in ("spark", "blown") and "x" in kw:
            self.env.spark(kw["x"], kw["y"])   # arcs and sparks ignite gas

    def popup(self, x, y, text, color=(255, 255, 255)):
        self.emit("popup", x=x, y=y, text=text, color=color)

    def get_tile(self, x, y):
        if 0 <= x < GRID_SIZE and 0 <= y < GRID_SIZE:
            return self.grid[x][y]
        return None

    def grid_tiles(self):
        return self._tiles

    def is_walkable(self, x, y):
        t = self.get_tile(x, y)
        return t is not None and t.kind != "WALL"

    def occupant(self, x, y, ignore=None):
        return next((r for r in self.robots if r is not ignore and r.x == x and r.y == y), None)

    def robot_by_id(self, rid):
        return next((r for r in self.robots if r.id == rid), None)

    def tiles_of(self, kind):
        return [t for t in self._tiles if t.kind == kind]

    @property
    def floor_tiles(self):
        if self._floor is None:
            self._floor = [(t.x, t.y) for t in self._tiles if t.kind != "WALL"]
        return self._floor

    @staticmethod
    def dist(a, b):
        return abs(a.x - b.x) + abs(a.y - b.y)

    # ------------------------------------------------------------------ deck + roster
    def build_deck(self):
        m = self.map
        for t in self._tiles:
            t.kind = "WALL"
        for x1, y1, x2, y2 in m["rooms"]:
            for x in range(x1, x2 + 1):
                for y in range(y1, y2 + 1):
                    self.grid[x][y].kind = "FLOOR"
        holders = {e["territory"]: BP.get_colony(e["colony"])["faction"]
                   for e in self.scenario["colonies"] + self.scenario.get("independents", [])}
        for x, y in m["chargers"]:
            self.grid[x][y].kind = "CHARGER"
        for x, y, territory in m["terminals"]:
            self.grid[x][y].kind = "TERMINAL"
            self.grid[x][y].faction = holders.get(territory, "ALL")
        for x, y in m["benches"]:
            self.grid[x][y].kind = "BENCH"
        for kind, coords in (("CABLE", m["cables"]), ("PIPE", m["gas_pipes"]), ("WATER", m["water_pipes"]),
                             ("RELAY", m["relays"])):
            for x, y in coords:
                if self.grid[x][y].kind == "FLOOR":
                    self.grid[x][y].kind = kind
                    self.grid[x][y].health = random.uniform(72.0, 100.0)   # uneven wear: no lockstep failures
        self._floor = None
        self.compute_critical()

    def compute_critical(self):
        self.critical = set()   # faults that can switch the ship off
        m = self.map
        for x, y in m["gas_pipes"]:
            self.critical.add((x, y, "PIPE"))
        for z in m["zones"].values():
            for x, y in z["feed"]:
                self.critical.add((x, y, "CABLE"))
        for t in self.tiles_of("WATER"):
            if self.env.zone_of.get((t.x, t.y)) == m["coolant_zone"]:
                self.critical.add((t.x, t.y, "WATER"))

    def add_robot(self, name, rclass, x, y, uni, cls, faction="NEU"):
        r = Robot(self.next_id, name, rclass, x, y, uni, cls, faction)
        self.next_id += 1
        if self.bodies:
            ROLE.random_body(r)
        self.robots.append(r)
        return r

    def spawn_colonies(self):
        """Place every colony's robots on its territory's spawn points (in blueprint order)."""
        for entry in self.scenario["colonies"] + self.scenario.get("independents", []):
            colony = BP.get_colony(entry["colony"])
            spawns = self.map["territories"][entry["territory"]]["spawns"]
            if len(colony["robots"]) > len(spawns):
                raise ValueError(f"colony {colony['name']} has {len(colony['robots'])} robots but territory "
                                 f"{entry['territory']} only has {len(spawns)} spawn points")
            if colony.get("doctrine"):
                self.doctrines[colony["faction"]] = dict(colony["doctrine"])
            for slot, (spec, (x, y)) in enumerate(zip(colony["robots"], spawns)):
                name = spec.get("name") or self.next_name(spec["class"])
                r = self.add_robot(name, spec["class"], x, y, spec["uni"], spec["cls"], colony["faction"])
                if colony.get("normalize"):       # identical bodies for controlled experiments
                    r.wisdom, r.volatility, r.battery = 6, 1.0, 90.0
                    r.dopamine, r.cortisol, r.adrenaline = 50.0, 20.0, 20.0
                    if self.bodies:
                        if self.scenario.get("varied_bodies"):
                            ROLE.slot_body(r, slot)       # varied, but the same set for every colony
                        else:
                            ROLE.set_body(r, 6, 6, 6)     # hp_max = 100, same as without bodies
                for k, v in (spec.get("stats") or {}).items():
                    setattr(r, k, v)
                if self.bodies and not colony.get("normalize") and spec.get("stats"):
                    ROLE.random_body(r)               # re-split the budget around an overridden mind
                if self.match_roles and r.rclass in ROLE.MATCH:
                    ROLE.set_body(r, *ROLE.MATCH[r.rclass])
            for rclass in CLASS_PREFIX:
                self.counters[rclass] = sum(1 for r in self.robots if r.rclass == rclass)
        self.roles.setup()
        self.selected_robot = self.robots[0] if self.robots else None

    def doctrine(self, faction, key, default):
        """Policy lookup: a colony's doctrine overrides the default (an empty doctrine = v0.5 behaviour)."""
        return self.doctrines.get(faction, {}).get(key, default)

    def next_name(self, rclass):
        self.counters[rclass] = self.counters.get(rclass, 0) + 1
        return f"{CLASS_PREFIX[rclass]}-{self.counters[rclass]:02d}"

    # ------------------------------------------------------------------ pathing
    def find_next_step(self, start, goal, robot=None):
        if start == goal:
            return None
        queue = deque([start])
        came_from = {start: None}
        occupied = {(r.x, r.y) for r in self.robots if (r.x, r.y) != start}
        blocked = {(r.x, r.y) for r in self.robots if r.state == "OFFLINE"}   # immovable wrecks
        if robot is not None:   # deep water / toxic gas: go around (PIPE robots are waterproof)
            blocked |= self.env.deep_gas
            if robot.rclass != "PIPE":
                blocked |= self.env.deep_water
            if robot.rclass == "ELECTRIC":
                blocked |= self.env.shock_water     # electricians stay out of live water
        blocked -= {start, goal}
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        if self.fair_order:     # a fixed direction order makes left/right (and first/last) colonies path differently
            random.shuffle(dirs)

        while queue:
            curr = queue.popleft()
            if curr != start and (curr == goal or adjacent(curr[0], curr[1], goal[0], goal[1])):
                while came_from[curr] != start:
                    curr = came_from[curr]
                return curr
            neighbors = [(curr[0] + dx, curr[1] + dy) for dx, dy in dirs]
            neighbors.sort(key=lambda p: 1 if p in occupied else 0)
            for nxt in neighbors:
                if nxt not in came_from and nxt not in blocked and self.is_walkable(nxt[0], nxt[1]):
                    came_from[nxt] = curr
                    queue.append(nxt)
        return None

    def step_toward(self, robot, tx, ty):
        nxt = self.find_next_step((robot.x, robot.y), (tx, ty), robot)
        if not nxt:
            return
        nx, ny = nxt
        blocker = self.occupant(nx, ny, ignore=robot)
        if blocker:
            robot.add_ccc(adr=4.0, mult=self.stress_mult)
            blocker.add_ccc(adr=3.0, mult=self.stress_mult)
            if robot.state == "OVERFLOW" and robot.uni_rules["overflow"] == "BERSERK":
                blocker.hp -= 15
                blocker.add_ccc(cor=15.0, adr=12.0, mult=self.stress_mult)
                self.emit("hit", x=blocker.x, y=blocker.y)
                self.log(f"ALERT: {robot.name} attacked {blocker.name}!", 1, "COMBAT", (blocker.x, blocker.y))
                return
            robot.blocked_ticks += 1
            if robot.blocked_ticks >= 3 and blocker.state not in ("OFFLINE", "STUNNED", "OVERFLOW"):
                self.squeeze_past(robot, blocker)
            return
        robot.blocked_ticks = 0
        robot.x, robot.y = nx, ny
        robot.battery -= 0.12 * self.pace(robot)

    def pace(self, r):
        """Speed relative to an average body (6); always 1.0 without bodies."""
        return r.speed / 6.0 if self.bodies else 1.0

    def squeeze_past(self, a, b):
        """Two robots in a standoff swap places (the stress was already paid while blocked)."""
        a.x, a.y, b.x, b.y = b.x, b.y, a.x, a.y
        a.blocked_ticks = b.blocked_ticks = 0
        a.thought = f"Squeezed past {b.name}"
        a.battery -= 0.12 * self.pace(a)
        b.battery -= 0.12 * self.pace(b)
        if not self._seen_standoff:
            self._seen_standoff = True
            self.log(f"FIRST STANDOFF: {a.name} and {b.name} had to squeeze past each other in a tight corridor", 1, "LIFE", (a.x, a.y))

    def move_robot(self, r, tx, ty, dt):
        r.move_cooldown -= dt
        speed_delay = 0.14 if r.rclass == "SPY" else (0.28 if r.rclass in ("WAR", "BUILDER") else 0.20)
        w = self.env.water[r.x][r.y]
        if w >= 0.25 and r.rclass != "PIPE":     # PIPE robots are waterproof
            speed_delay *= {"WAR": 2.0, "BUILDER": 1.7, "GOVERNOR": 1.4, "SPY": 1.3}.get(r.rclass, 1.5)
            if r.rclass == "WAR" and w >= 0.7:
                r.thought = "Bogged down in the flood!"
                return
        if r.move_cooldown <= 0:
            # with bodies, carry the leftover time so small speed differences aren't lost between frames
            carry = max(-dt, r.move_cooldown) if self.bodies else 0.0
            r.move_cooldown = speed_delay / self.pace(r) + carry
            if w >= 0.25 and r.rclass == "SPY" and random.random() < 0.2:
                r.add_ccc(cor=2.0, mult=self.stress_mult)   # wheels slip on the wet floor
                self.popup(r.x, r.y, "SLIP", (150, 200, 255))
                return
            self.step_toward(r, tx, ty)

    # ------------------------------------------------------------------ fault bookkeeping
    def fault_resolved(self, f):
        t = self.get_tile(f[0], f[1])
        return t.health >= HEALED or (t.patched and t.health >= self.PATCH_LEVEL)

    def prune_resolved_faults(self):
        """Drop fixed faults from tickets and every robot's memory; robots chasing one get frustrated."""
        def gone(f):
            return f not in self.false_alarms and self.fault_resolved(f)
        self.tickets = [f for f in self.tickets if not gone(f)]
        for f in [f for f in self.ticket_owner if f not in self.tickets]:
            del self.ticket_owner[f]
        for f in [f for f in self.ticket_fac if f not in self.tickets]:
            del self.ticket_fac[f]
        for r in self.robots:
            r.known_faults = [f for f in r.known_faults if not gone(f)]
            if r.target and gone(r.target):
                r.target = None
                r.add_ccc(adr=6.0, mult=self.stress_mult)
                r.thought = "Frustrated: someone already fixed it!"
                self.popup(r.x, r.y, "!@#", (255, 140, 80))

    def sound_alarm(self):
        """Blackout klaxon: every repairer hears which critical systems are down, sight or no sight."""
        for r in self.robots:
            if r.state == "OFFLINE" or r.rclass not in FAULT_KINDS:
                continue
            for f in sorted(self.critical):   # set order varies between processes
                if f[2] in FAULT_KINDS[r.rclass] and f not in r.known_faults:
                    t = self.grid[f[0]][f[1]]
                    if t.health < 65.0 and not self.fault_resolved(f):
                        r.known_faults.append(f)

    def file_report(self, fault, spy):
        if fault not in self.tickets:
            self.tickets.append(fault)
        self.ticket_owner[fault] = spy.id
        self.ticket_fac[fault] = spy.faction

    # ------------------------------------------------------------------ god actions
    def rupture_tile(self, x, y):
        t = self.get_tile(x, y)
        if not t:
            return False
        if t.kind in ALL_FAULT_KINDS:
            t.health = min(t.health, 10.0)
            t.patched = False
            self.emit("blown", x=x, y=y)
            self.popup(x, y, "BREAK!", (255, 120, 80))
            self.log(f"GOD ACTION: Ruptured {t.kind} at ({x},{y})")
            return True
        if t.kind in ("CHARGER", "TERMINAL"):
            t.disabled = 30.0
            t.powered = False
            self.emit("blown", x=x, y=y)
            self.popup(x, y, "OFFLINE", (255, 120, 80))
            self.log(f"GOD ACTION: Knocked out {t.kind} at ({x},{y}) for 30s")
            return True
        return False

    def fix_tile(self, x, y):
        t = self.get_tile(x, y)
        if not t:
            return False
        if t.kind in ALL_FAULT_KINDS:
            t.health, t.patched = 100.0, False
            self.emit("fixed", x=x, y=y)
            self.popup(x, y, "FIXED", (120, 255, 160))
            return True
        if t.kind in ("CHARGER", "TERMINAL"):
            t.disabled, t.powered = 0.0, True
            self.emit("fixed", x=x, y=y)
            return True
        return False

    def spawn_leak(self):
        faults = [t for t in self._tiles if t.kind in ALL_FAULT_KINDS]
        if faults:
            p = random.choice(faults)
            self.rupture_tile(p.x, p.y)

    def inject_chaos(self):
        for rob in self.robots:
            rob.add_ccc(cor=35, adr=35)
        self.log("GOD ACTION: Injected village-wide CCC spike!")

    def revive_robot(self, r):
        r.battery = max(r.battery, 60.0)
        r.hp = max(r.hp, 0.60 * r.hp_max)
        if self.bodies:
            self.roles.reboot(r)             # anything re-activated comes back reset
        r.state = "IDLE"
        r.rogue_flag = False
        self.emit("rescue", x1=r.x, y1=r.y, x2=r.x, y2=r.y)
        self.popup(r.x, r.y, "REVIVED", (120, 255, 160))
        self.log(f"GOD ACTION: Revived {r.name}")

    def zap_robot(self, r):
        r.state, r.state_timer, r.rogue_flag = "STUNNED", 6.0, False
        r.add_ccc(adr=15)
        self.emit("stun", x1=r.x, y1=r.y - 1, x2=r.x, y2=r.y, color=(255, 255, 120))
        self.popup(r.x, r.y, "ZAP!", (255, 255, 120))
        self.log(f"GOD ACTION: Zapped {r.name}")

    def place_robot(self, r, x, y):
        """Pick a robot up and drop it somewhere else (it is NOT amused)."""
        if not self.is_walkable(x, y) or self.occupant(x, y, ignore=r):
            return False
        r.x, r.y = x, y
        r.waypoint, r.target, r.blocked_ticks = None, None, 0
        r.add_ccc(cor=10, adr=6, mult=self.stress_mult)
        self.popup(x, y, "?!", (255, 200, 120))
        self.log(f"GOD ACTION: Moved {r.name} to ({x},{y})")
        return True

    def set_difficulty(self, name):
        self.difficulty = name
        self.log(f"Difficulty set to {name}")

    # ------------------------------------------------------------------ main update
    def update(self, dt):
        if self.paused or self.ended:
            return
        self.time += dt

        age = 1.0 + DIFFICULTY[self.difficulty]["age"] * self.time / 60.0   # the ship wears out
        for t in self._tiles:
            if t.disabled > 0:
                t.disabled = max(0.0, t.disabled - dt)
            if t.kind in ALL_FAULT_KINDS and t.health > 0:
                decay = random.uniform(0, 0.15) * self.entropy_rate * age * (2.0 if t.patched else 1.0)
                t.health = max(0.0, t.health - decay * dt)

        self.env.update(dt)
        self.pol.update(dt)
        self.roles.update(dt)
        self.prune_resolved_faults()

        order = list(self.robots)
        if self.fair_order:     # nobody gets to act first just because they are listed first
            random.shuffle(order)
        for r in order:
            if r in self.robots:
                self.update_robot(r, dt)
            if self.bodies:
                self.roles.practice(r, dt)
        glide = min(1.0, 12.0 * dt)
        for r in self.robots:
            r.vx += (r.x - r.vx) * glide
            r.vy += (r.y - r.vy) * glide

        self._hist_clock += dt
        if self._hist_clock >= 1.0:
            self._hist_clock -= 1.0
            self.sample_history()
            self.check_colony()
        if len(self.events) > 400:
            del self.events[:-400]

    def sample_history(self):
        live = [r for r in self.robots if r.state != "OFFLINE"] or self.robots
        n = max(1, len(live))
        self.history.append((self.time,
                             sum(r.dopamine for r in live) / n,
                             sum(r.cortisol for r in live) / n,
                             sum(r.adrenaline for r in live) / n,
                             sum(1 for r in self.robots if r.rogue_flag),
                             sum(1 for r in self.robots if r.state == "OFFLINE"),
                             self.pol.tension))

    def check_colony(self):
        """Milestones, records - and the end: when no robot is left functioning, nobody can ever fix anything."""
        online = sum(1 for r in self.robots if r.state != "OFFLINE")
        self.stats["peak_pop"] = max(self.stats["peak_pop"], len(self.robots))
        mins = int(self.time // 600)
        if mins > self._milestone:
            self._milestone = mins
            self.log(f"The colony has endured {mins * 10} minutes ({online} robots functioning).", 2, "MILESTONE")
        self.extinct_t = self.extinct_t + 1.0 if online == 0 else 0.0
        if self.extinct_t >= 5.0:
            if not self.env.generator:
                cause = "The generator failed, the lights went out, and the last robot ran down."
            elif self.pol.stage == "WAR":
                cause = "The civil war consumed the colony."
            elif self.scrap:
                cause = "Nobody was left to rebuild the fallen."
            else:
                cause = "The last functioning robot gave out."
            self.ended = {"time": self.time, "cause": cause, "stats": dict(self.stats),
                          "difficulty": self.difficulty}
            self.log(f"THE COLONY HAS FALLEN after {int(self.time // 60)}m{int(self.time % 60):02d}s. {cause}", 3, "MILESTONE")
            self.emit("colony_lost")

    # ------------------------------------------------------------------ per-robot update
    def charge_threshold(self, r):
        base = {"SELFISH": 35.0, "CALCULATED": 22.0, "MARTYR": 5.0}[r.uni_rules["survival"]]
        if r.rclass == "ELECTRIC":
            if r.cls_rules["method"] == "SELF_FIRST":
                base = max(base, 60.0)
            if r.cls_rules["style"] == "CONSERVATIVE":
                base = max(base, 40.0)
        return base

    def hazard_effects(self, r, dt):
        """Floor hazards: toxic gas, live water, darkness. Returns True if the robot got zapped."""
        w, g = self.env.water[r.x][r.y], self.env.gas[r.x][r.y]
        if g >= 0.3:
            r.add_ccc(cor=3.0 * g * dt, mult=self.stress_mult)
            if g >= 0.6:
                r.hp -= 2.0 * dt
        if not self.env.lit(r.x, r.y):
            r.add_ccc(cor=0.3 * dt, mult=self.stress_mult)   # nobody likes the dark
        if g >= 0.6 or (w >= 0.3 and r.rclass == "ELECTRIC"):
            self.retreat_from_hazard(r)
        if w >= 0.3 and r.rclass == "ELECTRIC" and random.random() < 0.25 * dt:
            r.hp -= 5.0                     # a nasty jolt - but it doesn't paralyse, so they can walk out
            r.add_ccc(cor=10.0, adr=4.0, mult=self.stress_mult)
            self.emit("spark", x=r.x, y=r.y)
            self.popup(r.x, r.y, "SHOCK!", (160, 210, 255))
            self.log(f"{r.name} was electrocuted wading through water!", 1, "LIFE", (r.x, r.y))
        return False

    def retreat_from_hazard(self, r):
        """Instinct: walk to the nearest dry, gas-free tile (works even when the whole area is flooded)."""
        env = self.env
        if r.move_cooldown > 0.0:
            return
        r.move_cooldown = 0.2 / self.pace(r)
        seen, queue = {(r.x, r.y)}, deque([((r.x, r.y), None, 0)])
        while queue:
            (cx, cy), first, depth = queue.popleft()
            if depth and env.water[cx][cy] < 0.2 and env.gas[cx][cy] < 0.3:
                if first:
                    r.x, r.y = first
                    r.waypoint, r.target = None, None
                return
            if depth >= 12:
                continue
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if (nx, ny) not in seen and self.is_walkable(nx, ny) and not self.occupant(nx, ny, ignore=r):
                    seen.add((nx, ny))
                    queue.append(((nx, ny), first or (nx, ny), depth + 1))

    def update_robot(self, r, dt):
        if r.hp <= 0 or r.battery <= 0:
            if r.state != "OFFLINE":
                why = "damage" if r.hp <= 0 else "battery"
                self.log(f"OFFLINE: {r.name} ({why})", 1, "LIFE", (r.x, r.y))
                self.stats["offline_events"] += 1
                self.popup(r.x, r.y, "OFFLINE", (160, 160, 175))
                if self.mobility:
                    r.offline_since = self.time
            r.state = "OFFLINE"
            r.rogue_flag = False
            r.target = None
            r.thought = "OFFLINE: Needs Electric jump-start / repair"
            return

        r.boost_timer = max(0.0, r.boost_timer - dt)
        r.action_cd = max(0.0, r.action_cd - dt)
        r.immunity = max(0.0, r.immunity - dt)
        r.role_cd = max(0.0, r.role_cd - dt)

        if self.hazard_effects(r, dt):
            return
        if r.state == "STUNNED":
            r.state_timer -= dt
            if r.state_timer <= 0:
                r.state = "IDLE"
                r.rogue_flag = False
                r.thought = "Rebooted from stun."
            return

        # Passive battery drain & CCC decay
        r.battery = max(0.0, r.battery - 0.15 * dt)
        decay_rate = (0.4 + r.wisdom * 0.08) * dt
        r.cortisol = max(0.0, r.cortisol - decay_rate)
        r.adrenaline = max(0.0, r.adrenaline - decay_rate)
        r.dopamine = max(10.0, r.dopamine - (0.15 + max(0.0, r.dopamine - 60.0) * 0.03) * dt)

        if r.battery < 22.0:
            r.add_ccc(cor=1.8 * dt, mult=self.stress_mult)

        # Retraining: helpless until the course ends (a stun only pauses it)
        if r.pending_role:
            r.state = "TRAINING"
            r.train_timer -= dt
            r.thought = f"Retraining as {r.pending_role}: {max(0.0, r.train_timer):.0f}s"
            if r.train_timer <= 0:
                self.roles.apply_role(r, r.pending_role)
            return

        # CCC Overflow
        if r.state != "OVERFLOW" and (r.cortisol >= 100 or r.adrenaline >= 100):
            r.state = "OVERFLOW"
            r.state_timer = 8.0
            r.trauma += 1
            mode = r.uni_rules["overflow"]
            if mode in ("SABOTAGE", "BERSERK"):
                r.rogue_flag = True
            self.stats["overflows"] += 1
            self.log(f"CCC OVERFLOW: {r.name} entered {mode}!", 2 if mode != "SHUTDOWN" else 1, "COMBAT", (r.x, r.y))
            self.emit("overflow", x=r.x, y=r.y, mode=mode)
            if r.trauma >= 3:
                desc = r.mutate_random_rule()
                self.stats["mutations"] += 1
                self.log(f"TRAUMA MUTATION on {r.name}: {desc}", 2, "LIFE", (r.x, r.y))
                self.emit("mutation", x=r.x, y=r.y)
                self.popup(r.x, r.y, "MUTATED!", (255, 120, 255))
            return

        if r.state == "OVERFLOW":
            r.state_timer -= dt
            mode = r.uni_rules["overflow"]
            r.thought = f"CCC OVERFLOW ({mode})! {r.state_timer:.1f}s"
            if mode == "SHUTDOWN":
                r.cortisol = max(0, r.cortisol - 8 * dt)
                r.adrenaline = max(0, r.adrenaline - 8 * dt)
            elif mode == "SABOTAGE":
                self.run_sabotage(r, dt)
            elif mode == "BERSERK":
                self.run_berserk(r, dt)
            if r.state_timer <= 0:
                r.state = "IDLE"
                r.rogue_flag = False
                r.cortisol = min(r.cortisol, 45.0)
                r.adrenaline = min(r.adrenaline, 45.0)
            return

        if r.is_confused():
            r.state = "CONFUSED"
            r.thought = "CONFUSED: Conflicting high emotions!"
            r.move_cooldown -= dt
            if r.move_cooldown <= 0:
                r.move_cooldown = 0.45
                dx, dy = random.choice([(1, 0), (-1, 0), (0, 1), (0, -1), (0, 0)])
                nx, ny = r.x + dx, r.y + dy
                if self.is_walkable(nx, ny) and not self.occupant(nx, ny, ignore=r):
                    r.x, r.y = nx, ny
            return

        self.scan_surroundings(r, dt)

        # Survival / charging
        if r.battery < self.charge_threshold(r) or r.state == "CHARGING":
            chargers = [t for t in self.tiles_of("CHARGER") if t.powered]
            if chargers:
                nearest = min(chargers, key=lambda t: abs(t.x - r.x) + abs(t.y - r.y))
                if adjacent(nearest.x, nearest.y, r.x, r.y):
                    r.state = "CHARGING"
                    r.thought = f"Recharging ({r.battery:.0f}%)"
                    r.battery = min(100.0, r.battery + 18.0 * dt)
                    r.add_ccc(dop=2.0 * dt, cor=-3.0 * dt)
                    if r.battery >= 95.0:
                        r.state = "IDLE"
                    return
                r.state = "MOVING"
                r.thought = "Low battery -> heading to charger"
                self.move_robot(r, nearest.x, nearest.y, dt)
                return
            r.add_ccc(cor=3.0 * dt, mult=self.stress_mult)
            r.thought = "PANIC: All charging pads offline!"

        # Damage repair at a maintenance bench
        if r.hp < 0.60 * r.hp_max or (r.state == "HEALING" and r.hp < 0.95 * r.hp_max):
            benches = [t for t in self.tiles_of("BENCH") if t.powered]
            if benches:
                bench = min(benches, key=lambda t: abs(t.x - r.x) + abs(t.y - r.y))
                if adjacent(bench.x, bench.y, r.x, r.y):
                    r.state = "HEALING"
                    r.thought = f"Bench repairs ({r.hp:.0f} HP)"
                    r.hp = min(r.hp_max, r.hp + 10.0 * dt)
                    r.add_ccc(dop=1.5 * dt)
                    if random.random() < 6 * dt:
                        self.emit("heal", x=bench.x, y=bench.y)
                    return
                r.state = "MOVING"
                r.thought = "Damaged -> heading to repair bench"
                self.move_robot(r, bench.x, bench.y, dt)
                return
        elif r.state == "HEALING":
            r.state = "IDLE"

        # Strike: down tools and go home
        if r.strike_timer > 0:
            r.strike_timer -= dt
            r.state = "STRIKING"
            r.thought = f"ON STRIKE ({max(0, r.strike_timer):.0f}s)"
            if (r.x, r.y) != (r.home_x, r.home_y):
                self.move_robot(r, r.home_x, r.home_y, dt)
            if r.strike_timer <= 0:
                r.state = "IDLE"
                r.thought = "Strike over: back to work"
            return

        handled = False
        if r.rclass in ("PIPE", "ELECTRIC"):
            handled = self.behave_repairer(r, dt)
        elif r.rclass == "SPY":
            handled = self.behave_spy(r, dt)
        elif r.rclass == "GOVERNOR":
            handled = self.behave_governor(r, dt)
        elif r.rclass == "WAR":
            handled = self.behave_war(r, dt)
        elif r.rclass == "BUILDER":
            handled = self.behave_builder(r, dt)
        if not handled:
            self.apply_movement_rule(r, dt)

    def scan_surroundings(self, r, dt):
        """Robots only learn about what they can actually SEE (line of sight; half range in the dark)."""
        r.scan_cd -= dt
        if r.scan_cd > 0:
            return
        r.scan_cd = 0.25 / self.roles.efficiency(r)
        nosy = r.rclass == "SPY" and r.cls_rules["style"] == "NOSY"
        radius = self.env.sight_radius(r, 7 if nosy else 4)
        signal = self.env.signal(r.x, r.y)
        alarming = 0
        for tx, ty, d in self.env.visible(r.x, r.y):
            if d > radius:
                continue
            t = self.grid[tx][ty]
            if t.kind in ALL_FAULT_KINDS and t.health < 65.0:
                fault = (tx, ty, t.kind)
                if self.fault_resolved(fault):
                    continue
                if t.health < 25.0:
                    alarming += 1
                if fault not in r.known_faults:
                    r.known_faults.append(fault)
                if (r.rclass == "SPY" and r.cls_rules["method"] == "BROADCASTER" and signal
                        and fault not in self.tickets):
                    self.file_report(fault, r)
                    self.log(f"{r.name} broadcast {t.kind} leak at ({tx},{ty})")
        if alarming:   # a view full of wreckage is scary, but fear saturates
            r.add_ccc(cor=min(0.8, 0.15 * alarming), mult=self.stress_mult)
        witness = 1.5 if nosy else 1.0
        for other in self.robots:
            if other is not r and other.rogue_flag and self.dist(other, r) <= 5 and self.env.can_see(r, other, 5):
                r.add_ccc(cor=2.4 * witness, adr=1.2, mult=self.stress_mult)

    # ------------------------------------------------------------------ movement rules
    def apply_movement_rule(self, r, dt):
        mov = r.uni_rules["movement"]
        if mov == "ANCHOR":
            r.state = "IDLE"
            r.thought = "Holding station (ANCHOR)"
            if r.x != r.home_x or r.y != r.home_y:
                r.state = "MOVING"
                self.move_robot(r, r.home_x, r.home_y, dt)
        elif mov == "PATROL":
            self.wander(r, dt, radius=5)
        else:
            self.wander(r, dt, radius=None)

    def pick_waypoint(self, r, radius):
        pool = self.floor_tiles
        if radius is not None:
            pool = [p for p in pool if max(abs(p[0] - r.home_x), abs(p[1] - r.home_y)) <= radius]
        for _ in range(8):
            c = random.choice(pool)
            if abs(c[0] - r.x) + abs(c[1] - r.y) < (2 if radius else 6):
                continue
            if self.find_next_step((r.x, r.y), c, r) is not None:
                return c
        return None

    def wander(self, r, dt, radius):
        """ROAMER (whole deck) / PATROL (5 tiles around home): walk to a waypoint, look around, repeat."""
        label = "Patrolling local sector" if radius else "Roaming deck"
        if r.dwell > 0:
            r.dwell -= dt
            r.state = "IDLE"
            r.thought = f"{label}: surveying..."
            return
        if r.waypoint is not None:
            r.wp_timer -= dt
            arrived = adjacent(r.waypoint[0], r.waypoint[1], r.x, r.y)
            if arrived or r.wp_timer <= 0:
                r.waypoint = None
                r.dwell = random.uniform(1.0, 3.0) if arrived else 0.0
                r.state = "IDLE"
                return
        if r.waypoint is None:
            r.waypoint = self.pick_waypoint(r, radius)
            r.wp_timer = 25.0
            if r.waypoint is None:
                r.state = "IDLE"
                return
        r.state = "MOVING"
        r.thought = f"{label} -> ({r.waypoint[0]},{r.waypoint[1]})"
        self.move_robot(r, r.waypoint[0], r.waypoint[1], dt)

    def run_sabotage(self, r, dt):
        for dx in range(-1, 2):
            for dy in range(-1, 2):
                t = self.get_tile(r.x + dx, r.y + dy)
                if t and t.kind in ALL_FAULT_KINDS and t.health > 10:
                    t.health = max(0.0, t.health - 35.0 * dt)
                    t.patched = False
                    if random.random() < 8 * dt:
                        self.emit("spark", x=t.x, y=t.y)
                    return
        self.apply_movement_rule(r, dt)

    def run_berserk(self, r, dt):
        others = [o for o in self.robots if o != r and o.state != "OFFLINE"]
        if others:
            victim = min(others, key=lambda o: self.dist(o, r))
            self.move_robot(r, victim.x, victim.y, dt)

    def flee_from(self, r, other, dt):
        r.move_cooldown -= dt
        if r.move_cooldown > 0:
            return
        r.move_cooldown = 0.14 / self.pace(r)
        best, best_d = None, self.dist(r, other)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = r.x + dx, r.y + dy
            if self.is_walkable(nx, ny) and not self.occupant(nx, ny, ignore=r):
                d = abs(nx - other.x) + abs(ny - other.y)
                if d > best_d:
                    best, best_d = (nx, ny), d
        if best:
            r.x, r.y = best
            r.battery -= 0.12 * self.pace(r)

    def nearest_signal_tile(self, r):
        best, bd = None, 10 ** 9
        for x, y in self.floor_tiles:
            if self.env.cover[x][y]:
                d = abs(x - r.x) + abs(y - r.y)
                if d < bd:
                    best, bd = (x, y), d
        return best

    # ------------------------------------------------------------------ PIPE / ELECTRIC
    def behave_repairer(self, r, dt):
        kinds = FAULT_KINDS[r.rclass]
        method, style = r.cls_rules["method"], r.cls_rules["style"]
        signal = self.env.signal(r.x, r.y)

        # Only Electric robots can jump-start offline peers (not the other side's, in a cold war)
        if r.rclass == "ELECTRIC":
            dead_peers = [o for o in self.robots if o != r and o.state == "OFFLINE"
                          and (self.pol.shared() or "NEU" in (o.faction, r.faction) or o.faction == r.faction)]
            urgent = [f for f in self.tickets
                      if f[2] == "CABLE" and self.get_tile(f[0], f[1]).health < 40]
            if dead_peers and (method == "MEDIC_FIRST" or not urgent):
                peer = min(dead_peers, key=lambda o: self.dist(o, r))
                r.thought = f"Rescuing stranded {peer.name}"
                if adjacent(peer.x, peer.y, r.x, r.y):
                    peer.battery = 50.0
                    peer.hp = max(0.50 * peer.hp_max, peer.hp)
                    peer.state = "IDLE"
                    if self.bodies:
                        self.roles.reboot(peer)
                    r.battery -= 8.0
                    r.add_ccc(dop=15.0)
                    peer.grievance = max(0.0, peer.grievance - 10.0)
                    self.stats["rescues"] += 1
                    if peer.faction != r.faction and "NEU" not in (peer.faction, r.faction):
                        self.pol.cooperate(3.0, "cross-faction rescue")
                    self.emit("rescue", x1=r.x, y1=r.y, x2=peer.x, y2=peer.y)
                    self.popup(peer.x, peer.y, "RESCUED", (255, 235, 90))
                    self.log(f"RESCUE: {r.name} jump-started {peer.name}!", 1, "LIFE", (peer.x, peer.y))
                else:
                    r.state = "MOVING"
                    self.move_robot(r, peer.x, peer.y, dt)
                return True

        candidates = []
        if signal:   # the Hub's ticket board is only readable with WiFi
            candidates += [f for f in self.tickets if f[2] in kinds and self.pol.ticket_ok(r, f)]
        if method != "OBEDIENT":
            candidates += [f for f in r.known_faults if f[2] in kinds]
        if method == "VIGILANTE":  # preventive maintenance: fixes anything it can see
            for tx, ty, d in self.env.visible(r.x, r.y):
                t = self.grid[tx][ty]
                if d <= 4 and t.kind in kinds and t.health < 85.0:
                    candidates.append((tx, ty, t.kind))
        candidates = [f for f in dict.fromkeys(candidates)
                      if (f in self.false_alarms or not self.fault_resolved(f))
                      and r.skip.get(f, 0.0) <= self.time]

        if not candidates:
            r.target = None
            if method == "OBEDIENT" and not signal and any(f[2] in kinds for f in self.tickets):
                spot = self.nearest_signal_tile(r)    # lost without orders: walk back into coverage
                if spot:
                    r.state = "MOVING"
                    r.thought = "No signal - seeking WiFi for orders"
                    self.move_robot(r, spot[0], spot[1], dt)
                    return True
            return False

        def urgency(f):   # nearest first, but ship-critical faults jump the queue
            return abs(f[0] - r.x) + abs(f[1] - r.y) - (12 if f in self.critical else 0) - \
                (25 if (not self.env.generator and f in self.critical) else 0)
        fault = r.target if r.target in candidates else min(candidates, key=urgency)
        r.target = fault
        tx, ty, _ = fault
        tile = self.get_tile(tx, ty)

        if not adjacent(tx, ty, r.x, r.y):
            if self.find_next_step((r.x, r.y), (tx, ty), r) is None:
                r.skip[fault] = self.time + 15.0   # unreachable for now (wreck / flood in the way?)
                r.target = None
                return False
            r.state = "MOVING"
            r.thought = f"Heading to {tile.kind} at ({tx},{ty})"
            self.move_robot(r, tx, ty, dt)
            return True

        if fault in self.false_alarms:   # an ALARMIST's fake ticket
            self.false_alarms.discard(fault)
            if fault in self.tickets:
                self.tickets.remove(fault)
            self.ticket_owner.pop(fault, None)
            r.target = None
            r.add_ccc(adr=8.0, cor=2.0, mult=self.stress_mult)
            r.thought = "FALSE ALARM! Nothing wrong here..."
            self.popup(tx, ty, "FALSE ALARM", (255, 170, 90))
            self.log(f"FALSE ALARM: {r.name} found {tile.kind} at ({tx},{ty}) perfectly fine", 1, "LIFE", (tx, ty))
            return True

        # Welding / arcing next to a gas cloud is how ships blow up
        gas_here = max(self.env.gas[tx][ty], self.env.gas[r.x][r.y])
        if gas_here >= 0.4 and style in ("PERFECTIONIST", "CONSERVATIVE"):
            r.state = "IDLE"
            r.thought = "Safety protocol: waiting for the gas to clear"
            return True
        if gas_here >= 0.45 and random.random() < 0.05 * dt:
            self.env.spark(tx, ty)
            return True

        rate, drain, finish = 22.0, 0.4, HEALED
        if r.rclass == "PIPE":
            if style == "PATCHER":
                rate, finish = rate * 1.6, self.PATCH_LEVEL + 5.0
            elif style == "PERFECTIONIST":
                rate *= 0.7
            elif style == "OVERWELDER":
                rate *= 1.4
        else:
            if style == "CONSERVATIVE":
                rate, drain = rate * 0.85, drain * 0.5
            elif style == "OVERCLOCK":
                rate, drain = rate * 1.7, drain * 1.5
        if r.boost_timer > 0:
            rate *= 1.25
        rate *= self.roles.efficiency(r)

        r.state = "WORKING"
        r.thought = f"Repairing {tile.kind} ({tile.health:.0f}%)"
        tile.health = min(100.0, tile.health + rate * dt)
        r.battery -= drain * dt
        if random.random() < 10 * dt:
            self.emit("weld", x=tx, y=ty)

        # OVERCLOCK: running hot blows fuses
        if r.rclass == "ELECTRIC" and style == "OVERCLOCK" and random.random() < 0.05 * dt:
            for t in [t for t in self._tiles if t.kind == "CABLE" and abs(t.x - r.x) + abs(t.y - r.y) <= 2]:
                t.health = max(0.0, t.health - 45.0)
                t.patched = False
            r.state, r.state_timer = "STUNNED", 3.0
            r.thought = "BLOWN FUSE!"
            r.add_ccc(cor=12.0, mult=self.stress_mult)
            self.emit("blown", x=r.x, y=r.y)
            self.popup(r.x, r.y, "FUSE!", (255, 230, 90))
            self.log(f"OVERCLOCK: {r.name} blew a fuse!", 1, "LIFE", (r.x, r.y))
            return True

        if tile.health >= finish:
            self.complete_repair(r, fault, tile, patched=tile.health < HEALED)
        return True

    def complete_repair(self, r, fault, tile, patched):
        style = r.cls_rules["style"]
        r.target = None
        r.state = "IDLE"
        if fault in self.tickets:
            self.tickets.remove(fault)
        for o in self.robots:
            if fault in o.known_faults:
                o.known_faults.remove(fault)
        owner_id = self.ticket_owner.pop(fault, None)
        fac = self.ticket_fac.pop(fault, None)
        if fac and fac != r.faction and "NEU" not in (fac, r.faction) and self.pol.stage != "WAR":
            self.pol.cooperate(1.0, "helped the other faction")
        self.emit("fixed", x=fault[0], y=fault[1])
        if patched:
            tile.patched = True
            r.add_ccc(dop=6.0, cor=-3.0)
            self.popup(fault[0], fault[1], "PATCHED", (255, 210, 120))
        else:
            tile.patched = False
            r.add_ccc(dop=15.0 if style == "PERFECTIONIST" else 10.0, cor=-5.0)
            self.popup(fault[0], fault[1], "FIXED", (120, 255, 160))
            if r.rclass == "PIPE" and style == "OVERWELDER" and random.random() < 0.15:
                tile.health = 35.0
                r.add_ccc(cor=10.0, mult=self.stress_mult)
                self.emit("blown", x=fault[0], y=fault[1])
                self.popup(fault[0], fault[1], "BLOCKED!", (255, 120, 80))
                self.log(f"OVERWELD: {r.name} blocked the pipe at ({fault[0]},{fault[1]})!", 1, "LIFE", (fault[0], fault[1]))
        spy = self.robot_by_id(owner_id) if owner_id is not None else None
        if spy and spy is not r and spy.cls_rules["method"] == "CREDIT_SEEKER" and spy.state != "OFFLINE":
            spy.add_ccc(dop=12.0)
            r.add_ccc(adr=5.0, mult=self.stress_mult)
            self.log(f"CREDIT: {spy.name} claimed {r.name}'s repair", 1, "LIFE")
            if spy.faction != r.faction and "NEU" not in (spy.faction, r.faction):
                r.grievance += 6.0
                self.pol.incident(1.5, "credit dispute")

    # ------------------------------------------------------------------ SPY
    def behave_spy(self, r, dt):
        method, style = r.cls_rules["method"], r.cls_rules["style"]

        if style == "CAUTIOUS":
            rogues = [o for o in self.robots if o != r and o.rogue_flag and self.dist(o, r) <= 6
                      and self.env.can_see(r, o, 6)]
            if rogues:
                other = min(rogues, key=lambda o: self.dist(o, r))
                r.state = "MOVING"
                r.thought = f"Keeping clear of rogue {other.name}"
                self.flee_from(r, other, dt)
                return True

        if style == "ALARMIST" and len(self.false_alarms) < 3 and random.random() < 0.02 * dt:
            cands = [t for t in self._tiles if t.kind in ALL_FAULT_KINDS and t.health >= HEALED]
            if cands:
                t = random.choice(cands)
                fault = (t.x, t.y, t.kind)
                if fault not in self.tickets:
                    self.false_alarms.add(fault)
                    self.file_report(fault, r)
                    self.log(f"{r.name} broadcast {t.kind} leak at ({t.x},{t.y})")  # looks genuine...

        unreported = [f for f in r.known_faults if f not in self.tickets]
        if not unreported:
            return False
        terms = [t for t in self.tiles_of("TERMINAL") if t.powered
                 and (self.pol.shared() or t.faction == r.faction or r.faction == "NEU")]
        if not terms:
            r.thought = "No terminal available - holding reports"
            return False
        term = min(terms, key=lambda t: abs(t.x - r.x) + abs(t.y - r.y))
        if adjacent(term.x, term.y, r.x, r.y):
            for f in unreported:
                self.file_report(f, r)
            r.known_faults.clear()
            r.add_ccc(dop=8.0)
            r.thought = "Uploaded fault data to the terminal!"
            self.popup(term.x, term.y, "UPLOAD", (190, 120, 255))
            return True
        r.state = "MOVING"
        r.thought = "Carrying fault report to a terminal"
        self.move_robot(r, term.x, term.y, dt)
        return True

    # ------------------------------------------------------------------ GOVERNOR
    def behave_governor(self, r, dt):
        method, style = r.cls_rules["method"], r.cls_rules["style"]
        pol = self.pol

        if pol.summit is not None and r.faction in ("DIR", "COM") and pol.leader(r.faction) is r:
            mx, my = pol.meet_point(r.faction)
            if (r.x, r.y) == (mx, my):
                r.state = "IDLE"
                r.thought = "Waiting at the summit table"
            else:
                r.state = "MOVING"
                r.thought = "Travelling to the summit"
                self.move_robot(r, mx, my, dt)
            return True

        def friendly(o):
            return pol.shared() or o.faction in (r.faction, "NEU")

        if style == "PURGER":
            for o in self.robots:
                if o is not r and o.rclass != "GOVERNOR" and o.trauma >= 2 and not o.condemned and friendly(o):
                    o.condemned = True
                    o.grievance += 25.0
                    if o.faction != r.faction:
                        pol.incident(5.0, "purge")
                    self.popup(o.x, o.y, "CONDEMNED", (255, 80, 80))
                    self.log(f"PURGE: {r.name} condemned {o.name} (trauma {o.trauma})", 2, "POLITICS", (o.x, o.y))

        alive = [o for o in self.robots if o is not r and o.state != "OFFLINE" and o.rclass != "GOVERNOR"]
        if method == "MENTOR":
            pool = [o for o in alive if (o.cortisol > 65 or o.adrenaline > 65) and friendly(o)]
        elif method == "MICROMANAGER":
            pool = [o for o in alive if o.state in ("WORKING", "MOVING") and o.rclass in ("PIPE", "ELECTRIC", "BUILDER")
                    and o.faction in (r.faction, "NEU")]
        else:  # TYRANT
            pool = [o for o in alive if self.tyrant_can_rewrite(o) and o.faction in (r.faction, "NEU")] \
                if r.action_cd <= 0 else []
        if not pool:
            return False
        target = min(pool, key=lambda o: self.dist(o, r))

        if style == "DELEGATOR" and method != "TYRANT":
            if self.dist(target, r) > 8 or not (self.env.signal(r.x, r.y) and self.env.signal(target.x, target.y)):
                return False      # radio orders need WiFi at both ends
            strength = 0.6
        elif not adjacent(target.x, target.y, r.x, r.y):
            r.state = "MOVING"
            r.thought = f"Approaching {target.name}"
            self.move_robot(r, target.x, target.y, dt)
            return True
        else:
            strength = 1.0

        if r.action_cd > 0:
            return True
        strength *= self.roles.efficiency(r)
        if method == "MENTOR":
            r.action_cd = 1.0
            target.add_ccc(dop=14.0 * strength, cor=-12.0 * strength, adr=-10.0 * strength)
            target.grievance = max(0.0, target.grievance - 8.0 * strength)
            if target.faction != r.faction and "NEU" not in (target.faction, r.faction):
                pol.cooperate(1.5, "cross-faction mentoring")
            r.add_ccc(dop=5.0)
            r.thought = f"Mentoring {target.name}"
            self.emit("mentor", x1=r.x, y1=r.y, x2=target.x, y2=target.y)
        elif method == "MICROMANAGER":
            r.action_cd = 3.0
            target.add_ccc(adr=10.0 * strength, cor=4.0 * strength, mult=self.stress_mult)
            target.boost_timer = 6.0
            target.grievance += 2.0
            r.add_ccc(dop=3.0)
            r.thought = f"Auditing {target.name}"
            self.emit("audit", x1=r.x, y1=r.y, x2=target.x, y2=target.y)
            self.popup(target.x, target.y, "FASTER!", (255, 140, 120))
        else:
            r.action_cd = 20.0 / self.roles.efficiency(r)
            self.tyrant_rewrite(r, target)
        return True

    @staticmethod
    def tyrant_can_rewrite(o):
        return o.uni_rules["survival"] != "MARTYR" or o.uni_rules["movement"] != "ANCHOR"

    def tyrant_rewrite(self, r, o):
        slot = old = val = None
        for slot, val in (("survival", "MARTYR"), ("movement", "ANCHOR")):
            if o.uni_rules[slot] != val:
                old = o.uni_rules[slot]
                o.uni_rules[slot] = val
                if slot == "movement":
                    o.home_x, o.home_y = o.x, o.y
                    o.waypoint = None
                break
        o.add_ccc(adr=15.0, cor=10.0, mult=self.stress_mult)
        o.grievance += 20.0
        r.thought = f"Rewriting {o.name}'s {slot.upper()}"
        self.emit("audit", x1=r.x, y1=r.y, x2=o.x, y2=o.y)
        self.popup(o.x, o.y, "REWRITTEN", (255, 80, 200))
        self.log(f"TYRANT: {r.name} rewrote {o.name}: {slot.upper()} {old}->{val}", 2, "POLITICS", (o.x, o.y))

    # ------------------------------------------------------------------ WAR
    def war_sees(self, r, o):
        if self.env.can_see(r, o, self.env.sight_radius(r, 7)):
            return True
        return self.env.signal(r.x, r.y) and self.env.signal(o.x, o.y)   # the alert network needs WiFi

    def behave_war(self, r, dt):
        method, style = r.cls_rules["method"], r.cls_rules["style"]
        pol = self.pol
        r.pursuing = None
        targets = []
        for o in self.robots:
            if o is r or o.state == "OFFLINE" or not self.war_sees(r, o):
                continue
            d = self.dist(o, r)
            friendly = o.faction == r.faction or "NEU" in (o.faction, r.faction)
            if o.rogue_flag or o.condemned:
                if friendly or pol.shared() or d <= 4:      # outside your jurisdiction? only if it's on top of you
                    targets.append((0, d, o, "rogue"))
            elif o.immunity > 0:
                continue                                      # just arrested: leave them be
            elif pol.hostile(r, o):
                targets.append((1 if o.rclass == "WAR" else 2, d, o, "foe"))
            elif method == "JUDGE_DREDD" and (friendly or pol.treaty <= 0) and (
                    o.adrenaline > self.doctrine(r.faction, "arrest_adrenaline", 85)
                    or o.cortisol > self.doctrine(r.faction, "arrest_cortisol", 92) or (o.state == "STRIKING" and pol.stage in ("HOSTILE", "WAR"))):
                targets.append((1, d, o, "arrest"))          # self-authorised
            elif method == "PEACEKEEPER" and o.adrenaline > 80 and o.rclass != "WAR":
                targets.append((1, d, o, "calm"))
        if style == "NON_LETHAL" and method == "PEACEKEEPER":
            # Ombudsman: shield your own from the other side's police
            for o in self.robots:
                if (o.rclass == "WAR" and o.faction not in (r.faction, "NEU") and o.state != "OFFLINE"
                        and o.pursuing is not None and self.war_sees(r, o)):
                    victim = self.robot_by_id(o.pursuing)
                    if victim and victim.faction == r.faction and not victim.rogue_flag and victim.state != "OFFLINE":
                        targets.append((0, self.dist(o, r), o, "intervene"))
        if not targets:
            return False
        _, _, target, mode = min(targets, key=lambda t: (t[0], t[1]))
        if mode in ("arrest", "foe", "rogue"):
            r.pursuing = target.id
        if not adjacent(target.x, target.y, r.x, r.y):
            r.state = "MOVING"
            verb = {"rogue": "Intercepting rogue", "arrest": "Arresting", "calm": "De-escalating",
                    "foe": "Engaging", "intervene": "Protecting our own from"}[mode]
            r.thought = f"{verb} {target.name}!"
            self.move_robot(r, target.x, target.y, dt)
            return True

        cross = target.faction != r.faction and "NEU" not in (target.faction, r.faction)
        if mode == "calm":
            target.add_ccc(dop=8.0, cor=-10.0, adr=-35.0)
            r.add_ccc(dop=6.0)
            r.thought = f"Talked {target.name} down"
            if cross:
                pol.cooperate(1.0, "peacekeeping")
            self.emit("mentor", x1=r.x, y1=r.y, x2=target.x, y2=target.y)
            self.popup(target.x, target.y, "CALM DOWN", (120, 200, 255))
            return True

        if mode == "intervene":
            target.state, target.state_timer, target.pursuing = "STUNNED", 5.0 * self.roles.efficiency(r), None
            r.add_ccc(dop=6.0)
            pol.incident(8.0, "intervention")
            self.emit("stun", x1=r.x, y1=r.y, x2=target.x, y2=target.y, color=FACTION_COLORS["COM"])
            self.log(f"INTERVENTION: {r.name} stopped {target.name} from persecuting a Commons member!", 2, "POLITICS", (target.x, target.y))
            return True

        if style == "ANNIHILATOR" and mode == "rogue":
            self.scrap_robot(target, r)
            return True

        was_condemned = target.condemned
        target.state, target.state_timer = "STUNNED", (4.0 if mode == "arrest" else (5.0 if mode == "foe" else 6.0))
        target.state_timer *= self.roles.efficiency(r)
        target.rogue_flag = False
        target.condemned = False
        target.adrenaline = 20.0 if mode == "rogue" else min(target.adrenaline, 35.0)
        target.cortisol = min(target.cortisol, 60.0)
        incident = {"rogue": 1.5, "arrest": 6.0, "foe": 3.0}[mode]
        target.immunity = {"arrest": 45.0, "foe": 15.0, "rogue": 20.0}[mode]
        if style == "DISMANTLER" and mode != "arrest":     # dismantling is for rogues and enemies, not suspects
            target.hp -= 35.0 * self.roles.efficiency(r)
            target.battery = max(0.0, target.battery - 20.0)
            self.popup(target.x, target.y, "DISMANTLED", (255, 120, 90))
            incident += 4.0
            target.grievance += 8.0
        target.grievance += {"rogue": 4.0, "arrest": 15.0, "foe": 10.0}[mode]
        if mode == "arrest":
            target.add_ccc(adr=12.0, mult=self.stress_mult)
            self.stats["arrests"] += 1
        if cross:
            pol.incident(incident, f"{r.name} vs {target.name}")
        r.add_ccc(dop=12.0)
        self.emit("stun", x1=r.x, y1=r.y, x2=target.x, y2=target.y, color=FACTION_COLORS.get(r.faction, CLASS_COLORS["WAR"]))
        word = {"arrest": "arrested", "foe": "attacked enemy"}.get(mode, "executed judgement on" if was_condemned else "subdued rogue")
        self.log(f"{r.name} {word} {target.name}!", 2 if (cross or mode == "foe") else 1, "COMBAT", (target.x, target.y))
        return True

    def scrap_robot(self, victim, killer=None):
        if victim not in self.robots:
            return
        self.robots.remove(victim)
        record = {"x": victim.x, "y": victim.y, "rclass": victim.rclass, "name": victim.name,
                  "uni": dict(victim.uni_rules), "cls": dict(victim.cls_rules),
                  "wisdom": victim.wisdom, "volatility": victim.volatility, "faction": victim.faction}
        if self.bodies:
            record.update(power=victim.power, speed=victim.speed)
        self.scrap.append(record)
        self.stats["scrapped"] += 1
        self.emit("scrap", x=victim.x, y=victim.y)
        self.popup(victim.x, victim.y, "SCRAPPED", (255, 90, 60))
        by = f"{killer.name} annihilated" if killer else "Lost"
        self.log(f"SCRAPPED: {by} {victim.name}!", 3, "COMBAT", (victim.x, victim.y))
        for o in self.robots:
            if o.state != "OFFLINE" and abs(o.x - victim.x) + abs(o.y - victim.y) <= 7:
                o.add_ccc(cor=20.0, adr=6.0, mult=self.stress_mult)
                if o.faction == victim.faction:
                    o.grievance += 10.0
        if killer:
            killer.add_ccc(dop=10.0)
            if killer.faction != victim.faction and "NEU" not in (killer.faction, victim.faction):
                self.pol.incident(20.0, "robot annihilated")
        if self.selected_robot is victim:
            self.selected_robot = killer or (self.robots[0] if self.robots else None)

    # ------------------------------------------------------------------ BUILDER
    def behave_builder(self, r, dt):
        method, style = r.cls_rules["method"], r.cls_rules["style"]

        if r.carrying is None:
            if not self.scrap:
                return False
            s = min(self.scrap, key=lambda s: abs(s["x"] - r.x) + abs(s["y"] - r.y))
            if adjacent(s["x"], s["y"], r.x, r.y):
                self.scrap.remove(s)
                self.popup(s["x"], s["y"], "SALVAGED", (255, 190, 90))
                if method == "HOARDER":
                    r.add_ccc(dop=8.0)
                    r.thought = f"Hoarding {s['name']}'s remains"
                    self.log(f"{r.name} hoarded the scrap of {s['name']}", 1, "LIFE")
                else:
                    r.carrying, r.build_progress = s, 0.0
                    r.thought = f"Salvaged {s['name']}"
                return True
            if self.find_next_step((r.x, r.y), (s["x"], s["y"]), r) is None:
                return False
            r.state = "MOVING"
            r.thought = f"Collecting scrap of {s['name']}"
            self.move_robot(r, s["x"], s["y"], dt)
            return True

        benches = self.tiles_of("BENCH")
        if not benches:
            return False
        bench = min(benches, key=lambda t: abs(t.x - r.x) + abs(t.y - r.y))
        if not adjacent(bench.x, bench.y, r.x, r.y):
            r.state = "MOVING"
            r.thought = f"Carrying {r.carrying['name']} to the fabricator"
            self.move_robot(r, bench.x, bench.y, dt)
            return True
        if len(self.robots) >= self.MAX_ROBOTS:
            r.state = "IDLE"
            r.thought = "Deck at capacity - holding the build"
            return True
        if not bench.powered:
            r.state = "IDLE"
            r.thought = "No power for the fabricator"
            return True
        r.state = "WORKING"
        r.build_progress += dt * (2.0 if style == "RUSHED" else 1.0)
        r.battery -= 0.3 * dt
        r.thought = f"Fabricating {r.carrying['name']} ({min(100, r.build_progress / self.BUILD_TIME * 100):.0f}%)"
        if random.random() < 12 * dt:
            self.emit("weld", x=bench.x, y=bench.y)
        if r.build_progress >= self.BUILD_TIME:
            self.finish_build(r, bench)
        return True

    def finish_build(self, r, bench):
        s = r.carrying
        method, style = r.cls_rules["method"], r.cls_rules["style"]
        rclass = s["rclass"]
        uni, cls = dict(s["uni"]), dict(s["cls"])
        if style == "EXPERIMENTAL":
            rclass = random.choice(BUILDABLE_CLASSES)
            uni, cls = random_rules(rclass)
        elif method == "SALVAGER":
            uni, cls, _ = mutate_rules(rclass, uni, cls)   # rebuilt, but not quite the same
        spot = self.free_tile_near(bench.x, bench.y)
        new = self.add_robot(self.next_name(rclass), rclass, spot[0], spot[1], uni, cls, s.get("faction", "NEU"))
        new.battery = 70.0
        if style == "CAREFUL":
            new.wisdom, new.volatility = min(9, s["wisdom"] + 2), max(0.7, s["volatility"] * 0.85)
        elif style == "RUSHED":
            new.wisdom, new.volatility = max(3, s["wisdom"] - 1), min(1.4, s["volatility"] * 1.15)
        if self.bodies:
            if style != "EXPERIMENTAL":                          # a new design keeps its random body
                ROLE.refit_body(new, s.get("power", new.power), s.get("speed", new.speed))
            self.roles.reboot(new)
        r.carrying, r.build_progress, r.state = None, 0.0, "IDLE"
        r.add_ccc(dop=20.0)
        self.stats["built"] += 1
        self.emit("built", x=new.x, y=new.y)
        self.popup(new.x, new.y, "ONLINE!", (120, 255, 220))
        self.log(f"BUILT: {r.name} fabricated {new.name} ({style}/{method})", 3, "LIFE", (new.x, new.y))

    def free_tile_near(self, x, y):
        seen, queue = {(x, y)}, deque([(x, y)])
        while queue:
            cx, cy = queue.popleft()
            if self.grid[cx][cy].kind != "BENCH" and self.is_walkable(cx, cy) and not self.occupant(cx, cy):
                return cx, cy
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if (nx, ny) not in seen and self.is_walkable(nx, ny):
                    seen.add((nx, ny))
                    queue.append((nx, ny))
        return x, y

    # ------------------------------------------------------------------ chronicle
    def chronicle_text(self):
        lines = ["METALLIC VILLAGE - CHRONICLE", f"Difficulty: {self.difficulty}", ""]
        for e in self.story_feed:
            if e["imp"] >= 2:
                lines.append(f"[{int(e['t'] // 60):02d}:{int(e['t'] % 60):02d}] {e['msg']}")
        lines += ["", "STATS: " + ", ".join(f"{k}={v}" for k, v in self.stats.items())]
        if self.ended:
            lines.append(f"THE END: {self.ended['cause']}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ serialisation
    def to_dict(self):
        state = random.getstate()
        return {
            "version": self.SAVE_VERSION, "difficulty": self.difficulty, "scenario": self.scenario,
            "fair_order": self.fair_order, "doctrines": self.doctrines,
            "time": self.time, "hist_clock": self._hist_clock, "stress_mult": self.stress_mult,
            "entropy_rate": self.entropy_rate, "next_id": self.next_id, "counters": self.counters,
            "milestone": self._milestone, "extinct_t": self.extinct_t, "ended": self.ended, "stats": self.stats,
            "grid": [[[t.kind, t.health, t.patched, t.disabled, t.faction, t.powered] for t in col] for col in self.grid],
            "seen_standoff": self._seen_standoff, "story_seen": self._story_seen,
            "robots": [r.to_dict() for r in self.robots],
            "tickets": [list(f) for f in self.tickets],
            "ticket_owner": [[list(k), v] for k, v in self.ticket_owner.items()],
            "ticket_fac": [[list(k), v] for k, v in self.ticket_fac.items()],
            "false_alarms": [list(f) for f in self.false_alarms],
            "scrap": self.scrap, "logs": list(self.logs), "story": self.story_feed,
            "history": [list(h) for h in self.history],
            "env": self.env.to_dict(), "pol": self.pol.to_dict(),
            "roles": self.roles.to_dict(), "role_log": [list(e) for e in self.role_log],
            "selected": self.selected_robot.id if self.selected_robot else None,
            "rng": [state[0], list(state[1]), state[2]],
        }

    @classmethod
    def from_dict(cls, d):
        if d.get("version") != cls.SAVE_VERSION:
            raise ValueError(f"save is from an older version ({d.get('version')}); start a new village")
        sim = cls(populate=False, difficulty=d["difficulty"], scenario=d["scenario"], fair_order=d["fair_order"])
        sim.doctrines = d["doctrines"]
        sim.time, sim.stress_mult, sim.entropy_rate = d["time"], d["stress_mult"], d["entropy_rate"]
        sim._hist_clock, sim.next_id, sim.counters = d["hist_clock"], d["next_id"], d["counters"]
        sim._milestone, sim.extinct_t, sim.ended, sim.stats = d["milestone"], d["extinct_t"], d["ended"], d["stats"]
        for x, col in enumerate(d["grid"]):
            for y, (kind, health, patched, disabled, faction, powered) in enumerate(col):
                t = sim.grid[x][y]
                t.kind, t.health, t.patched, t.disabled, t.faction, t.powered = kind, health, patched, disabled, faction, powered
        sim._seen_standoff, sim._story_seen = d["seen_standoff"], d["story_seen"]
        sim._floor = None
        sim.compute_critical()
        sim.robots = [Robot.from_dict(rd) for rd in d["robots"]]
        sim.tickets = [tuple(f) for f in d["tickets"]]
        sim.ticket_owner = {tuple(k): v for k, v in d["ticket_owner"]}
        sim.ticket_fac = {tuple(k): v for k, v in d["ticket_fac"]}
        sim.false_alarms = {tuple(f) for f in d["false_alarms"]}
        sim.scrap, sim.logs, sim.story_feed = d["scrap"], d["logs"], d["story"]
        sim.history.extend(tuple(h) for h in d["history"])
        sim.env.load(d["env"])
        sim.pol.load(d["pol"])
        sim.roles.load(d["roles"])
        sim.role_log = [tuple(e) for e in d["role_log"]]
        sim.selected_robot = next((r for r in sim.robots if r.id == d["selected"]),
                                  sim.robots[0] if sim.robots else None)
        if d.get("rng"):
            v, internal, gauss = d["rng"]
            random.setstate((v, tuple(internal), gauss))
        return sim
