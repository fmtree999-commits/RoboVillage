"""Visual effects: sparks, steam, beams, rings, popups. Purely cosmetic - never touches the sim state.

Discrete moments arrive as sim events; continuous looks (leaks, smoke, charging glow) are polled
from the sim every frame.  A private RNG keeps visuals from disturbing the simulation's randomness.
"""
import math
import random

import pygame

from config import GRID_SIZE, MAP_PX, TILE_SIZE, CLASS_COLORS

T = TILE_SIZE
MODE_COLORS = {"SHUTDOWN": (120, 170, 255), "SABOTAGE": (255, 190, 60), "BERSERK": (255, 60, 60)}


def tc(x, y):
    return x * T + T / 2, y * T + T / 2


def fade(color, k):
    k = max(0.0, min(1.0, k))
    return int(color[0] * k), int(color[1] * k), int(color[2] * k)


class FX:
    MAX_PARTICLES = 700

    def __init__(self):
        self.rng = random.Random(7)
        self.particles = []   # [x, y, vx, vy, life, max_life, color, size, gravity, shape]
        self.beams = []       # [x1, y1, x2, y2, life, max_life, color, kind]
        self.rings = []       # [x, y, r0, r1, life, max_life, color]
        self.popups = []      # [x, y, text, color, life, max_life]
        self.clock = 0.0
        self.shake = 0.0
        self.layer = None

    # ---- spawning -------------------------------------------------------------
    def add(self, x, y, vx, vy, life, color, size=1, gravity=0.0, shape="spark"):
        if len(self.particles) < self.MAX_PARTICLES:
            self.particles.append([x, y, vx, vy, life, life, color, size, gravity, shape])

    def burst(self, x, y, n, color, speed=60, life=0.5, size=1, gravity=120.0, shape="spark"):
        for _ in range(n):
            a = self.rng.uniform(0, math.tau)
            s = self.rng.uniform(0.3, 1.0) * speed
            self.add(x, y, math.cos(a) * s, math.sin(a) * s - speed * 0.3,
                     life * self.rng.uniform(0.6, 1.0), color, size, gravity, shape)

    def ring(self, x, y, r0, r1, life, color):
        self.rings.append([x, y, r0, r1, life, life, color])

    def beam(self, x1, y1, x2, y2, life, color, kind="beam"):
        self.beams.append([x1, y1, x2, y2, life, life, color, kind])

    def popup(self, x, y, text, color):
        px, py = tc(x, y)
        self.popups.append([px, py - 10, text, color, 1.3, 1.3])
        if len(self.popups) > 40:
            self.popups.pop(0)

    # ---- sim events -----------------------------------------------------------
    def on_event(self, ev):
        k = ev["kind"]
        if k == "weld":
            x, y = tc(ev["x"], ev["y"])
            for _ in range(3):
                a = self.rng.uniform(math.pi * 1.1, math.pi * 1.9)
                s = self.rng.uniform(30, 90)
                col = self.rng.choice([(255, 240, 180), (255, 190, 80), (255, 120, 40)])
                self.add(x + self.rng.uniform(-3, 3), y + self.rng.uniform(-2, 4), math.cos(a) * s,
                         math.sin(a) * s, self.rng.uniform(0.25, 0.5), col, 1, 260)
            self.add(x, y, 0, 0, 0.08, (255, 255, 255), 3, 0)
        elif k == "spark":
            x, y = tc(ev["x"], ev["y"])
            self.burst(x, y, 4, (170, 220, 255), 70, 0.35, 1, 200)
        elif k == "stun":
            x1, y1 = tc(ev["x1"], ev["y1"])
            x2, y2 = tc(ev["x2"], ev["y2"])
            self.beam(x1, y1, x2, y2, 0.45, ev.get("color", (255, 80, 80)), "laser")
            self.burst(x2, y2, 14, (255, 255, 200), 90, 0.5, 1, 100)
            self.ring(x2, y2, 4, 20, 0.35, ev.get("color", (255, 80, 80)))
        elif k == "promote":
            x, y = tc(ev["x"], ev["y"])
            self.ring(x, y, 3, 30, 0.7, (255, 235, 140))
            self.burst(x, y, 14, (255, 235, 140), 70, 0.7, 1, -60)
        elif k == "rescue":
            x1, y1 = tc(ev["x1"], ev["y1"])
            x2, y2 = tc(ev["x2"], ev["y2"])
            self.beam(x1, y1, x2, y2, 0.6, (255, 235, 90), "lightning")
            self.burst(x2, y2, 22, (255, 245, 150), 100, 0.7, 1, 80)
            self.ring(x2, y2, 3, 26, 0.5, (255, 235, 90))
        elif k in ("mentor", "audit"):
            x2, y2 = tc(ev["x2"], ev["y2"])
            col = (120, 255, 170) if k == "mentor" else (255, 120, 90)
            self.beam(*tc(ev["x1"], ev["y1"]), x2, y2, 0.5, col, "dotted")
            for _ in range(4):
                self.add(x2 + self.rng.uniform(-8, 8), y2, 0, -self.rng.uniform(15, 35), 0.8, col, 2, 0, "plus")
        elif k == "hit":
            x, y = tc(ev["x"], ev["y"])
            self.burst(x, y, 12, (255, 90, 70), 110, 0.4, 2, 100)
            self.ring(x, y, 2, 16, 0.25, (255, 255, 255))
        elif k == "overflow":
            x, y = tc(ev["x"], ev["y"])
            col = MODE_COLORS.get(ev["mode"], (255, 255, 255))
            self.ring(x, y, 4, 60, 0.7, col)
            self.ring(x, y, 2, 36, 0.5, (255, 255, 255))
            self.burst(x, y, 18, col, 100, 0.6, 2, 0)
        elif k == "mutation":
            x, y = tc(ev["x"], ev["y"])
            for _ in range(30):
                a = self.rng.uniform(0, math.tau)
                s = self.rng.uniform(20, 90)
                col = self.rng.choice([(255, 80, 200), (80, 255, 200), (255, 230, 80), (120, 140, 255)])
                self.add(x, y, math.cos(a) * s, math.sin(a) * s - 30, 1.0, col, 2, 20, "star")
            self.ring(x, y, 4, 44, 0.9, (255, 120, 255))
        elif k == "scrap":
            x, y = tc(ev["x"], ev["y"])
            self.burst(x, y, 40, (255, 150, 50), 140, 0.9, 2, 160)
            self.burst(x, y, 20, (120, 120, 130), 80, 1.1, 3, 40, "puff")
            self.ring(x, y, 4, 56, 0.6, (255, 200, 100))
        elif k == "built":
            x, y = tc(ev["x"], ev["y"])
            for _ in range(24):
                self.add(x + self.rng.uniform(-10, 10), y + 8, 0, -self.rng.uniform(30, 90), 0.9,
                         self.rng.choice([(90, 255, 220), (255, 255, 255)]), 2, 0, "plus")
            self.ring(x, y, 4, 40, 0.8, (90, 255, 220))
        elif k == "fixed":
            x, y = tc(ev["x"], ev["y"])
            self.burst(x, y, 10, (120, 255, 160), 50, 0.6, 1, -30)
            self.ring(x, y, 2, 14, 0.4, (120, 255, 160))
        elif k == "blown":
            x, y = tc(ev["x"], ev["y"])
            self.burst(x, y, 24, (255, 240, 160), 130, 0.6, 2, 200)
            self.ring(x, y, 3, 30, 0.35, (255, 255, 255))
        elif k == "heal":
            x, y = tc(ev["x"], ev["y"])
            self.add(x + self.rng.uniform(-9, 9), y, 0, -self.rng.uniform(15, 30), 0.9, (140, 255, 170), 2, 0, "plus")
        elif k == "explosion":
            x, y = tc(ev["x"], ev["y"])
            self.burst(x, y, 50, (255, 170, 50), 170, 0.9, 2, 120)
            self.burst(x, y, 24, (255, 80, 40), 110, 0.8, 3, 60)
            self.burst(x, y, 20, (70, 70, 80), 70, 1.4, 3, -10, "puff")
            self.ring(x, y, 4, 70, 0.55, (255, 220, 120))
            self.ring(x, y, 2, 44, 0.4, (255, 255, 255))
            self.shake = max(self.shake, 7.0)
        elif k == "disaster":
            self.shake = max(self.shake, 3.5)
        elif k == "blackout":
            self.shake = max(self.shake, 2.0)
        elif k == "treaty":
            for _ in range(40):
                self.add(360 + self.rng.uniform(-60, 60), 330 + self.rng.uniform(-20, 20), self.rng.uniform(-60, 60),
                         -self.rng.uniform(40, 140), 1.6, self.rng.choice([(255, 190, 60), (80, 230, 140), (255, 255, 255)]), 2, 90, "star")
        elif k == "colony_lost":
            self.shake = 10.0
        elif k == "popup":
            self.popup(ev["x"], ev["y"], ev["text"], ev["color"])

    # ---- per-frame update -----------------------------------------------------
    def update(self, dt, sim):
        self.clock += dt
        self.shake = max(0.0, self.shake - 14.0 * dt)
        rng = self.rng
        alive = []
        for p in self.particles:
            p[4] -= dt
            if p[4] > 0:
                p[0] += p[2] * dt
                p[1] += p[3] * dt
                p[3] += p[8] * dt
                alive.append(p)
        self.particles = alive
        for lst in (self.beams, self.rings, self.popups):
            for item in lst:
                item[4] -= dt
            lst[:] = [i for i in lst if i[4] > 0]
        for p in self.popups:
            p[1] -= 18 * dt

        if sim.paused:
            return
        speed = max(1, sim.sim_speed)
        # leaking pipes vent steam; damaged cables spit sparks
        for col in sim.grid:
            for t in col:
                if t.kind == "PIPE" and t.health < 40:          # gas: sickly green fumes
                    if rng.random() < (2.0 + (40 - t.health) / 40 * 6.0) * dt * min(speed, 2):
                        x, y = tc(t.x, t.y)
                        self.add(x + rng.uniform(-8, 8), y - 2, rng.uniform(-6, 6), -rng.uniform(14, 30),
                                 rng.uniform(0.7, 1.3), (170, 235, 110), 3, -4, "puff")
                elif t.kind == "WATER" and t.health < 40:       # water: spurting droplets
                    if rng.random() < (3.0 + (40 - t.health) / 40 * 8.0) * dt * min(speed, 2):
                        x, y = tc(t.x, t.y)
                        self.add(x + rng.uniform(-6, 6), y - 4, rng.uniform(-25, 25), -rng.uniform(30, 70),
                                 rng.uniform(0.5, 0.9), (130, 190, 255), 1, 220, "spark")
                elif t.kind in ("CABLE", "RELAY") and t.health < 40:
                    if rng.random() < (0.6 + (40 - t.health) / 40 * 2.5) * dt * min(speed, 2):
                        x, y = tc(t.x, t.y)
                        self.burst(x + rng.uniform(-4, 4), y + rng.uniform(-8, 8), 3, (170, 220, 255), 55, 0.3, 1, 180)
        for r in sim.robots:
            x, y = r.vx * T + T / 2, r.vy * T + T / 2
            if r.state == "OFFLINE" and rng.random() < 1.6 * dt:
                self.add(x + rng.uniform(-4, 4), y - 6, rng.uniform(-4, 4), -rng.uniform(10, 22), 1.4, (130, 130, 140), 3, -2, "puff")
            elif r.state == "OFFLINE" and rng.random() < 0.5 * dt:
                self.burst(x, y, 3, (170, 220, 255), 50, 0.3, 1, 200)
            elif r.state == "CHARGING" and rng.random() < 3.0 * dt:
                self.add(x + rng.uniform(-8, 8), y + 8, 0, -rng.uniform(15, 35), 0.7, (80, 255, 150), 2, 0, "plus")
            elif r.state == "OVERFLOW" and rng.random() < 14 * dt:
                col = MODE_COLORS.get(r.uni_rules["overflow"], (255, 255, 255))
                self.add(x + rng.uniform(-9, 9), y - 4, rng.uniform(-10, 10), -rng.uniform(20, 50), 0.5, col, 2, 0)
            elif r.state == "STUNNED" and rng.random() < 6 * dt:
                self.add(x + rng.uniform(-8, 8), y - 8, 0, -8, 0.4, (255, 255, 120), 1, 0, "spark")

    # ---- drawing (world space) ---------------------------------------------------
    def draw_world(self, surf, sim):
        if self.layer is None:
            self.layer = pygame.Surface((MAP_PX, MAP_PX), pygame.SRCALPHA)
        layer = self.layer
        layer.fill((0, 0, 0, 0))

        # pulsing aura for rogues, condemned marks
        for r in sim.robots:
            if r.rogue_flag and r.state != "OFFLINE":
                x, y = int(r.vx * T + T / 2), int(r.vy * T + T / 2)
                pulse = 0.5 + 0.5 * math.sin(self.clock * 10)
                pygame.draw.circle(layer, (255, 40, 40, int(70 + 80 * pulse)), (x, y), int(15 + 3 * pulse), 2)
                pygame.draw.circle(layer, (255, 40, 40, int(25 + 30 * pulse)), (x, y), 14)

        for ring in self.rings:
            x, y, r0, r1, life, mx, col = ring
            k = 1 - life / mx
            rad = int(r0 + (r1 - r0) * k)
            pygame.draw.circle(layer, (*col, int(230 * (1 - k))), (int(x), int(y)), max(1, rad), 2)

        for p in self.particles:
            x, y, vx, vy, life, mx, col, size, grav, shape = p
            k = life / mx
            if shape == "puff":
                rad = int(size + (1 - k) * 5)
                pygame.draw.circle(layer, (*col, int(110 * k)), (int(x), int(y)), rad)

        surf.blit(layer, (0, 0))

        for p in self.particles:
            x, y, vx, vy, life, mx, col, size, grav, shape = p
            k = life / mx
            if shape == "spark":
                pygame.draw.rect(surf, fade(col, 0.35 + 0.65 * k), (int(x), int(y), size, size))
            elif shape == "plus":
                c = fade(col, 0.4 + 0.6 * k)
                pygame.draw.line(surf, c, (x - 2, y), (x + 2, y))
                pygame.draw.line(surf, c, (x, y - 2), (x, y + 2))
            elif shape == "star":
                c = fade(col, 0.3 + 0.7 * k)
                pygame.draw.rect(surf, c, (int(x) - 1, int(y), 3, 1))
                pygame.draw.rect(surf, c, (int(x), int(y) - 1, 1, 3))

        for b in self.beams:
            x1, y1, x2, y2, life, mx, col, kind = b
            k = life / mx
            if kind == "laser":
                flick = self.rng.choice([2, 3, 3, 4])
                pygame.draw.line(surf, fade(col, 0.6 * k + 0.2), (x1, y1), (x2, y2), flick + 2)
                pygame.draw.line(surf, (255, 255, 255), (x1, y1), (x2, y2), 1)
            elif kind == "lightning":
                pts = [(x1, y1)]
                n = 7
                for i in range(1, n):
                    f = i / n
                    pts.append((x1 + (x2 - x1) * f + self.rng.uniform(-5, 5), y1 + (y2 - y1) * f + self.rng.uniform(-5, 5)))
                pts.append((x2, y2))
                pygame.draw.lines(surf, fade(col, 0.5 + 0.5 * k), False, pts, 2)
                pygame.draw.lines(surf, (255, 255, 255), False, pts, 1)
            else:  # dotted
                dist = math.hypot(x2 - x1, y2 - y1)
                steps = max(1, int(dist / 5))
                for i in range(steps + 1):
                    f = i / steps
                    if (i + int(self.clock * 20)) % 2 == 0:
                        pygame.draw.rect(surf, fade(col, 0.4 + 0.6 * k), (int(x1 + (x2 - x1) * f), int(y1 + (y2 - y1) * f), 2, 2))

        # orbiting stars on stunned robots
        for r in sim.robots:
            if r.state == "STUNNED":
                cx, cy = r.vx * T + T / 2, r.vy * T + T / 2 - 12
                for i in range(3):
                    a = self.clock * 6 + i * math.tau / 3
                    pygame.draw.rect(surf, (255, 240, 100), (int(cx + math.cos(a) * 8), int(cy + math.sin(a) * 3), 2, 2))

    def draw_popups(self, screen, view, font):
        for x, y, text, col, life, mx in self.popups:
            sx, sy = view.world_to_screen(x, y)
            if not (0 <= sx < MAP_PX and 0 <= sy < MAP_PX):
                continue
            k = min(1.0, life / (mx * 0.4))
            img = font.render(text, True, fade(col, 0.4 + 0.6 * k))
            shadow = font.render(text, True, (10, 10, 14))
            rect = img.get_rect(center=(int(sx), int(sy)))
            rect.clamp_ip(pygame.Rect(0, 0, MAP_PX, MAP_PX))
            screen.blit(shadow, rect.move(1, 1))
            screen.blit(img, rect)
