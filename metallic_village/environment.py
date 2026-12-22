"""Ship systems.  Pipes and cables are not decoration - they run the ship:

  gas pipes + coolant pipes -> GENERATOR -> power tree of zones (feed cables) -> light, chargers,
  terminals, benches, WiFi relays.  Leaking pipes flood or gas the floor; sparks ignite gas.
"""
import math
import random

from config import *  # noqa: F401,F403

SIGHT = 7


class Environment:
    def __init__(self, sim):
        self.sim = sim
        self.map = sim.map
        self.zones = self.map["zones"]
        self.zone_of = {}
        self.zone_ok = {z: True for z in self.zones}
        self.generator = True
        self.gas_frac = self.cool_frac = 1.0
        self.water = [[0.0] * GRID_SIZE for _ in range(GRID_SIZE)]
        self.gas = [[0.0] * GRID_SIZE for _ in range(GRID_SIZE)]
        self.cover = [[False] * GRID_SIZE for _ in range(GRID_SIZE)]
        self.clock = 0.0
        self.disaster_t = 120.0
        self.vis = {}
        self.deep_water, self.deep_gas, self.shock_water = set(), set(), set()
        for zname, spec in self.zones.items():
            for (x1, y1, x2, y2) in spec["rects"]:
                for x in range(x1, x2 + 1):
                    for y in range(y1, y2 + 1):
                        self.zone_of[(x, y)] = zname
        self.order = []   # topological order (parents first)
        left = dict(self.zones)
        while left:
            for z in [z for z, s in left.items() if s["parent"] is None or s["parent"] in self.order]:
                self.order.append(z)
                del left[z]

    # ------------------------------------------------------------------ queries
    def zone_name(self, x, y):
        z = self.zone_of.get((x, y))
        return self.zones[z]["name"] if z else "the deck"

    def lit(self, x, y):
        z = self.zone_of.get((x, y))
        return self.zone_ok.get(z, True)

    def signal(self, x, y):
        return self.cover[x][y]

    def hazard_at(self, x, y):
        return self.water[x][y], self.gas[x][y]

    # ------------------------------------------------------------------ line of sight (static map -> cached)
    def los(self, x0, y0, x1, y1):
        grid = self.sim.grid
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err, x, y = dx - dy, x0, y0
        while (x, y) != (x1, y1):
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy
            if (x, y) != (x1, y1) and grid[x][y].kind == "WALL":
                return False
        return True

    def visible(self, x, y):
        """[(tx, ty, distance)] of every tile within SIGHT tiles that has a clear line of sight."""
        key = (x, y)
        v = self.vis.get(key)
        if v is None:
            v = []
            for dx in range(-SIGHT, SIGHT + 1):
                for dy in range(-SIGHT, SIGHT + 1):
                    d = math.hypot(dx, dy)
                    tx, ty = x + dx, y + dy
                    if d <= SIGHT + 0.3 and 0 <= tx < GRID_SIZE and 0 <= ty < GRID_SIZE and self.los(x, y, tx, ty):
                        v.append((tx, ty, d))
            self.vis[key] = v
        return v

    def can_see(self, a, b, radius=SIGHT):
        d = math.hypot(a.x - b.x, a.y - b.y)
        if d > radius:
            return False
        return self.los(a.x, a.y, b.x, b.y)

    def sight_radius(self, r, base=4):
        return max(2, base // 2) if not self.lit(r.x, r.y) else base

    # ------------------------------------------------------------------ main tick
    def update(self, dt):
        self.clock += dt
        if self.clock >= 0.5:
            step, self.clock = self.clock, 0.0
            self.slow_tick(step)

    def slow_tick(self, dt):
        sim = self.sim
        grid = sim.grid
        # --- generator
        gas = [grid[x][y] for x, y in self.map["gas_pipes"] if grid[x][y].kind == "PIPE"]
        cool = [t for t in sim.tiles_of("WATER") if self.zone_of.get((t.x, t.y)) == self.map["coolant_zone"]]
        self.gas_frac = sum(t.health >= 40 for t in gas) / max(1, len(gas))
        self.cool_frac = sum(t.health >= 40 for t in cool) / max(1, len(cool))
        gen = self.gas_frac >= 0.6 and self.cool_frac >= 0.6
        if gen != self.generator:
            self.generator = gen
            if gen:
                sim.log("GENERATOR back online - power returning to the ship", 3, "POWER")
            else:
                why = "fuel starvation" if self.gas_frac < 0.6 else "coolant failure"
                sim.log(f"GENERATOR DOWN ({why})! The whole ship loses power!", 3, "POWER")
                sim.emit("blackout")
        # --- zone power tree
        for z in self.order:
            spec = self.zones[z]
            feed = [grid[x][y] for x, y in spec["feed"] if grid[x][y].kind == "CABLE"]
            local = (sum(t.health >= 40 for t in feed) / max(1, len(feed))) >= 0.5
            parent_ok = gen if spec["parent"] is None else self.zone_ok[spec["parent"]]
            ok = local and parent_ok
            if ok != self.zone_ok[z]:
                self.zone_ok[z] = ok
                if ok:
                    sim.log(f"Power restored in {spec['name']}", 1, "POWER")
                else:
                    cause = "no upstream power" if (local and not parent_ok) else "feed cables failed"
                    sim.log(f"BLACKOUT in {spec['name']} ({cause})", 3 if local is False else 1, "POWER")
                    sim.emit("blackout")
                    sim.stats["blackouts"] += 1
                    if sim.pol.stage != "WAR" and sim.pol.treaty <= 0:
                        sim.pol.incident(3.0, "blackout blame")
        for kind in ("CHARGER", "TERMINAL", "BENCH", "RELAY"):
            for t in sim.tiles_of(kind):
                t.powered = self.lit(t.x, t.y) and t.disabled <= 0
        # --- wifi coverage
        for col in self.cover:
            for y in range(GRID_SIZE):
                col[y] = False
        for t in sim.tiles_of("RELAY"):
            if t.powered and t.health >= 40:
                RR = self.map["relay_radius"]
                R = int(RR) + 1
                for dx in range(-R, R + 1):
                    for dy in range(-R, R + 1):
                        x, y = t.x + dx, t.y + dy
                        if 0 <= x < GRID_SIZE and 0 <= y < GRID_SIZE and dx * dx + dy * dy <= RR ** 2:
                            self.cover[x][y] = True
        # --- telemetry: powered terminals + WiFi coverage auto-file tickets (blind spots need Spies)
        if any(t.powered for t in sim.tiles_of("TERMINAL")):
            for t in sim.grid_tiles():
                if t.kind in ALL_FAULT_KINDS and t.health < 50 and self.cover[t.x][t.y]:
                    f = (t.x, t.y, t.kind)
                    if f not in sim.tickets and not sim.fault_resolved(f):
                        sim.tickets.append(f)
                        sim.ticket_fac[f] = "ALL"
        if not self.generator or not all(self.zone_ok.values()):
            sim.sound_alarm()
        # --- leaks, flooding, gas
        for t in sim.grid_tiles():
            if t.kind == "PIPE" and t.health < 40:
                self.gas[t.x][t.y] = min(1.0, self.gas[t.x][t.y] + (1 - t.health / 40) * 0.5 * dt)
            elif t.kind == "WATER" and t.health < 40:
                self.water[t.x][t.y] = min(1.0, self.water[t.x][t.y] + (1 - t.health / 40) * 0.6 * dt)
        self.diffuse(self.water, dt, drain=0.012, spread=0.5)
        self.diffuse(self.gas, dt, drain=0.02, spread=0.6)
        self.deep_water = {(x, y) for x in range(GRID_SIZE) for y in range(GRID_SIZE) if self.water[x][y] >= 0.6}
        self.deep_gas = {(x, y) for x in range(GRID_SIZE) for y in range(GRID_SIZE) if self.gas[x][y] >= 0.6}
        self.shock_water = {(x, y) for x in range(GRID_SIZE) for y in range(GRID_SIZE) if self.water[x][y] >= 0.35}
        # water shorts cables; shorting cables spark (and sparks ignite gas)
        for t in sim.tiles_of("CABLE") + sim.tiles_of("RELAY"):
            if self.water[t.x][t.y] >= 0.3:
                t.health = max(0.0, t.health - 6.0 * dt)
                t.patched = False
                if random.random() < 0.4:
                    sim.emit("spark", x=t.x, y=t.y)
            elif t.health < 20 and random.random() < 0.08 * dt * 2:
                sim.emit("spark", x=t.x, y=t.y)
        # --- disasters
        diff = DIFFICULTY[sim.difficulty]
        self.disaster_t -= dt
        if self.disaster_t <= 0:
            age_pressure = max(0.4, 1.0 - 0.006 * sim.time / 60.0)
            self.disaster_t = diff["disaster"] * random.uniform(0.7, 1.3) * age_pressure
            self.disaster()

    def diffuse(self, field, dt, drain, spread):
        sim = self.sim
        cells = [(x, y) for x in range(GRID_SIZE) for y in range(GRID_SIZE) if field[x][y] > 0.015]
        delta = {}
        for x, y in cells:
            v = field[x][y]
            nbrs = [(nx, ny) for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
                    if 0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE and sim.is_walkable(nx, ny)
                    and field[nx][ny] < v - 0.03]
            if nbrs:
                share = v * min(0.9, spread * dt)
                delta[(x, y)] = delta.get((x, y), 0.0) - share
                for n in nbrs:
                    delta[n] = delta.get(n, 0.0) + share / len(nbrs)
        for (x, y), d in delta.items():
            field[x][y] = max(0.0, min(1.0, field[x][y] + d))
        for x, y in cells:
            field[x][y] = max(0.0, field[x][y] - drain * dt)

    # ------------------------------------------------------------------ sparks, explosions
    def spark(self, x, y):
        """A spark / arc / weld flash at (x, y): ignites any gas nearby."""
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = x + dx, y + dy
                if 0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE and self.gas[nx][ny] >= 0.45:
                    self.explode(x, y)
                    return True
        return False

    def explode(self, x, y):
        sim = self.sim
        sim.emit("explosion", x=x, y=y)
        sim.popup(x, y, "BOOM!", (255, 170, 60))
        sim.stats["explosions"] += 1
        hurt = []
        for r in sim.robots:
            d = max(abs(r.x - x), abs(r.y - y))
            if d <= 2:
                r.hp -= 35.0 if d <= 1 else 18.0
                r.add_ccc(cor=35.0, adr=25.0, mult=sim.stress_mult)
                hurt.append(r.name)
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                t = sim.get_tile(x + dx, y + dy)
                if t and t.kind in ALL_FAULT_KINDS:
                    t.health = max(0.0, t.health - 25.0)
                    t.patched = False
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                if 0 <= x + dx < GRID_SIZE and 0 <= y + dy < GRID_SIZE:
                    self.gas[x + dx][y + dy] = 0.0
        sim.log(f"EXPLOSION in {self.zone_name(x, y)}!" + (f" Hurt: {', '.join(hurt[:3])}" if hurt else ""), 3, "DISASTER", (x, y))

    # ------------------------------------------------------------------ disasters
    def disaster(self):
        sim = self.sim
        kind = random.choice(["burst", "burst", "surge", "meteor", "relay", "flood"])
        floor = [p for p in sim.floor_tiles if p in self.zone_of]
        sim.stats["disasters"] += 1
        if kind == "burst":
            pipes = [t for t in sim.grid_tiles() if t.kind in ("PIPE", "WATER")]
            t = random.choice(pipes)
            t.health, t.patched = 5.0, False
            what = "gas main" if t.kind == "PIPE" else "water main"
            sim.log(f"DISASTER: a {what} burst in {self.zone_name(t.x, t.y)}!", 3, "DISASTER", (t.x, t.y))
            sim.emit("blown", x=t.x, y=t.y)
        elif kind == "surge":
            z = random.choice(list(self.zones))
            cables = [sim.grid[x][y] for x, y in self.zones[z]["feed"]]
            for t in random.sample(cables, min(2, len(cables))):
                t.health = max(0.0, t.health - 65.0)
                t.patched = False
                sim.emit("blown", x=t.x, y=t.y)
                self.spark(t.x, t.y)
            sim.log(f"DISASTER: power surge in {self.zones[z]['name']}!", 3, "DISASTER", self.zones[z]["feed"][0])
        elif kind == "meteor":
            x, y = random.choice(floor)
            sim.emit("explosion", x=x, y=y)
            for r in sim.robots:
                if max(abs(r.x - x), abs(r.y - y)) <= 1:
                    r.hp -= 30.0
                    r.add_ccc(cor=30.0, adr=10.0, mult=sim.stress_mult)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    t = sim.get_tile(x + dx, y + dy)
                    if t and t.kind in ALL_FAULT_KINDS:
                        t.health, t.patched = min(t.health, 12.0), False
            sim.log(f"DISASTER: micrometeorite strike in {self.zone_name(x, y)}!", 3, "DISASTER", (x, y))
        elif kind == "relay":
            relays = sim.tiles_of("RELAY")
            if relays:
                t = random.choice(relays)
                t.health = 10.0
                sim.log(f"DISASTER: WiFi relay failed in {self.zone_name(t.x, t.y)} - signal lost!", 3, "DISASTER", (t.x, t.y))
                sim.emit("blown", x=t.x, y=t.y)
        else:
            x, y = random.choice(floor)
            self.water[x][y] = 1.0
            sim.log(f"DISASTER: flooding in {self.zone_name(x, y)}!", 3, "DISASTER", (x, y))
        sim.emit("disaster")
        if sim.pol.stage != "WAR":
            sim.pol.cooperate(5.0, "shared crisis")   # a common enemy brings factions together

    # ------------------------------------------------------------------ serialisation
    def to_dict(self):
        return {
            "clock": self.clock, "disaster_t": self.disaster_t, "generator": self.generator,
            "zone_ok": self.zone_ok, "gas_frac": self.gas_frac, "cool_frac": self.cool_frac,
            "water": [[x, y, v] for x in range(GRID_SIZE) for y, v in enumerate(self.water[x]) if v > 0],
            "gas": [[x, y, v] for x in range(GRID_SIZE) for y, v in enumerate(self.gas[x]) if v > 0],
            "cover": [[x, y] for x in range(GRID_SIZE) for y in range(GRID_SIZE) if self.cover[x][y]],
        }

    def load(self, d):
        self.clock, self.disaster_t, self.generator = d["clock"], d["disaster_t"], d["generator"]
        self.zone_ok.update(d["zone_ok"])
        self.gas_frac, self.cool_frac = d["gas_frac"], d["cool_frac"]
        for x, y, v in d["water"]:
            self.water[x][y] = v
        for x, y, v in d["gas"]:
            self.gas[x][y] = v
        self.deep_water = {(x, y) for x in range(GRID_SIZE) for y in range(GRID_SIZE) if self.water[x][y] >= 0.6}
        self.deep_gas = {(x, y) for x in range(GRID_SIZE) for y in range(GRID_SIZE) if self.gas[x][y] >= 0.6}
        self.shock_water = {(x, y) for x in range(GRID_SIZE) for y in range(GRID_SIZE) if self.water[x][y] >= 0.35}
        for col in self.cover:
            for y in range(GRID_SIZE):
                col[y] = False
        for x, y in d["cover"]:
            self.cover[x][y] = True
