"""Rendering, camera and input: the 'play god' layer on top of the simulation."""
import random

import pygame

from config import *  # noqa: F401,F403
from sprites import build_sprite_library
import roles as ROLE

T = TILE_SIZE
ZOOMS = [1.0, 1.5, 2.0, 3.0]
SPEEDS = [1, 3, 6]
TOOLS = ["SELECT", "BREAK", "FIX", "ZAP"]
OVERLAYS = ["NONE", "WIFI", "POWER"]
FEED_TABS = ["HIGHLIGHTS", "STORY", "LOG"]
CAT_COLORS = {"DISASTER": (255, 130, 110), "POWER": (120, 210, 255), "POLITICS": (255, 210, 110),
              "COMBAT": (255, 165, 100), "LIFE": (140, 225, 160), "MILESTONE": (255, 255, 255),
              "INFO": (150, 158, 178)}
STAGE_COLORS = {"PEACE": (90, 235, 140), "TENSE": (250, 200, 70), "HOSTILE": (255, 140, 60), "WAR": (255, 70, 70)}


class View:
    """Zoom + camera over the 720x720 world surface."""

    def __init__(self):
        self.zi = 0
        self.cx = self.cy = MAP_PX / 2
        self.follow = False

    @property
    def zoom(self):
        return ZOOMS[self.zi]

    def crop(self):
        w = int(MAP_PX / self.zoom)
        x = int(max(0, min(MAP_PX - w, self.cx - w / 2)))
        y = int(max(0, min(MAP_PX - w, self.cy - w / 2)))
        return pygame.Rect(x, y, w, w)

    def world_to_screen(self, wx, wy):
        r = self.crop()
        return (wx - r.x) * self.zoom, (wy - r.y) * self.zoom

    def tile_at(self, sx, sy):
        r = self.crop()
        return int((r.x + sx / self.zoom) // T), int((r.y + sy / self.zoom) // T)

    def zoom_by(self, d):
        self.zi = max(0, min(len(ZOOMS) - 1, self.zi + d))


def wrap_text(font, text, width):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if font.size(trial)[0] <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


class UI:
    def __init__(self, game, fonts):
        self.game = game
        self.font_sm, self.font_md, self.font_lg = fonts
        self.view = View()
        self.tool = "SELECT"
        self.overlay = "NONE"
        self.feed_tab = 0
        self.buttons = []
        self.story_hits = []
        self.mouse = (0, 0)
        self.drag = None
        self.show_mood = True
        self.all_bubbles = False
        self.show_help = False
        self.show_roster = False
        self.roster_rect = pygame.Rect(0, 0, 0, 0)
        self.toast_text, self.toast_t = "", 0.0
        self.world = pygame.Surface((MAP_PX, MAP_PX))
        self.haz = pygame.Surface((MAP_PX, MAP_PX), pygame.SRCALPHA)
        self.sprites = build_sprite_library(TILE_SIZE)
        self.rng = random.Random(3)   # cosmetic jitter only
        self.clock = 0.0

    # ------------------------------------------------------------------ small helpers
    @property
    def sim(self):
        return self.game.sim

    def toast(self, text):
        self.toast_text, self.toast_t = text, 3.0

    def click_sound(self):
        self.game.audio.play("click", self.game.now)

    def select(self, r):
        self.sim.selected_robot = r

    def toggle_roster(self):
        self.show_roster = not self.show_roster

    def pick_robot(self, r):
        self.select(r)
        self.show_roster = False

    def cycle_robot(self, step):
        rs = self.sim.robots
        if not rs:
            return
        cur = self.sim.selected_robot
        i = (rs.index(cur) + step) % len(rs) if cur in rs else 0
        self.select(rs[i])

    def set_follow(self, on):
        self.view.follow = on
        if on and self.view.zi == 0:
            self.view.zi = 2

    def toggle_pause(self):
        self.sim.paused = not self.sim.paused

    def set_speed(self, s):
        self.sim.sim_speed = s

    def cycle_difficulty(self):
        names = list(DIFFICULTY)
        self.sim.set_difficulty(names[(names.index(self.sim.difficulty) + 1) % len(names)])
        self.toast(f"Difficulty: {self.sim.difficulty}")

    def cycle_overlay(self):
        self.overlay = OVERLAYS[(OVERLAYS.index(self.overlay) + 1) % len(OVERLAYS)]
        self.toast(f"Overlay: {self.overlay}")

    def jump_to(self, at, zoom_index=2):
        self.view.follow = False
        self.view.zi = max(self.view.zi, zoom_index)
        self.view.cx, self.view.cy = at[0] * T + T / 2, at[1] * T + T / 2

    # ------------------------------------------------------------------ input
    def handle_event(self, e):
        if e.type == pygame.KEYDOWN:
            self.on_key(e)
        elif e.type == pygame.MOUSEMOTION:
            self.mouse = e.pos
        elif e.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = e.pos
            if self.show_roster and e.button == 1 and not self.roster_rect.collidepoint(e.pos):
                self.show_roster = False      # clicking elsewhere closes the list (and still does its job)
                if self.buttons and self.buttons[-1][0].collidepoint(e.pos):
                    return                    # ...except on the name button, which would reopen it
            if e.pos[0] < MAP_PX:
                self.on_map_click(e)
            elif e.button == 1:
                for rect, cb in self.buttons:
                    if rect.collidepoint(e.pos):
                        self.click_sound()
                        cb()
                        return
                for rect, at in self.story_hits:
                    if rect.collidepoint(e.pos) and at:
                        self.jump_to(at)
                        return
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            self.finish_drag(e.pos)
        elif e.type == pygame.MOUSEWHEEL and self.mouse[0] < MAP_PX:
            self.view.zoom_by(1 if e.y > 0 else -1)

    def on_key(self, e):
        k, sim = e.key, self.sim
        if k == pygame.K_SPACE:
            self.toggle_pause()
        elif k in (pygame.K_1, pygame.K_2, pygame.K_3):
            self.set_speed(SPEEDS[k - pygame.K_1])
        elif k == pygame.K_TAB:
            self.cycle_robot(-1 if e.mod & pygame.KMOD_SHIFT else 1)
        elif k == pygame.K_f:
            self.set_follow(not self.view.follow)
        elif k in (pygame.K_z, pygame.K_EQUALS, pygame.K_PLUS):
            self.view.zoom_by(1)
        elif k in (pygame.K_x, pygame.K_MINUS):
            self.view.zoom_by(-1)
        elif k == pygame.K_t:
            self.tool = TOOLS[(TOOLS.index(self.tool) + 1) % len(TOOLS)]
        elif k == pygame.K_o:
            self.cycle_overlay()
        elif k == pygame.K_c:
            self.feed_tab = (self.feed_tab + 1) % len(FEED_TABS)
        elif k == pygame.K_d:
            self.cycle_difficulty()
        elif k == pygame.K_e:
            self.game.export_chronicle()
        elif k == pygame.K_r and sim.selected_robot:
            sim.revive_robot(sim.selected_robot)
        elif k == pygame.K_s:
            self.game.save()
        elif k == pygame.K_l:
            self.game.load()
        elif k == pygame.K_m:
            self.show_mood = not self.show_mood
        elif k == pygame.K_b:
            self.all_bubbles = not self.all_bubbles
        elif k == pygame.K_n:
            self.toast("Sound OFF" if self.game.audio.toggle() else "Sound ON")
        elif k in (pygame.K_h, pygame.K_F1):
            self.show_help = not self.show_help
        elif k == pygame.K_ESCAPE:
            self.tool, self.drag, self.show_help = "SELECT", None, False
            self.show_roster = False
            self.set_follow(False)

    def on_map_click(self, e):
        sim = self.sim
        tx, ty = self.view.tile_at(*e.pos)
        if not (0 <= tx < GRID_SIZE and 0 <= ty < GRID_SIZE):
            return
        robot = sim.occupant(tx, ty)
        if e.button == 3:   # right-click: follow a robot / stop following
            if robot:
                self.select(robot)
                self.set_follow(True)
            else:
                self.set_follow(False)
            return
        if e.button != 1:
            return
        if self.tool == "SELECT":
            if robot:
                self.select(robot)
                self.drag = robot
        elif self.tool == "BREAK":
            sim.rupture_tile(tx, ty)
        elif self.tool == "FIX":
            sim.fix_tile(tx, ty)
        elif self.tool == "ZAP" and robot:
            sim.zap_robot(robot)

    def finish_drag(self, pos):
        if self.drag and pos[0] < MAP_PX:
            tx, ty = self.view.tile_at(*pos)
            if (tx, ty) != (self.drag.x, self.drag.y):
                self.sim.place_robot(self.drag, tx, ty)
        self.drag = None

    def update(self, dt):
        self.clock += dt
        self.toast_t = max(0.0, self.toast_t - dt)
        v, sim = self.view, self.sim
        keys = pygame.key.get_pressed()
        pan = 420 / v.zoom * dt
        for key, dx, dy in ((pygame.K_LEFT, -1, 0), (pygame.K_RIGHT, 1, 0), (pygame.K_UP, 0, -1), (pygame.K_DOWN, 0, 1)):
            if keys[key]:
                v.cx += dx * pan
                v.cy += dy * pan
                v.follow = False
        if v.follow and sim.selected_robot:
            r = sim.selected_robot
            k = min(1.0, 6 * dt)
            v.cx += (r.vx * T + T / 2 - v.cx) * k
            v.cy += (r.vy * T + T / 2 - v.cy) * k
        v.cx = max(0, min(MAP_PX, v.cx))
        v.cy = max(0, min(MAP_PX, v.cy))

    # ------------------------------------------------------------------ world drawing
    def draw_tile(self, surf, t):
        rx, ry = t.x * T, t.y * T
        spr = self.sprites
        surf.blit(spr["WALL"] if t.kind == "WALL" else spr["FLOOR"], (rx, ry))
        k = t.kind
        if k == "CHARGER":
            col = (40, 220, 120) if t.powered else (110, 45, 45)
            pygame.draw.rect(surf, col, (rx + 3, ry + 3, T - 6, T - 6), 2)
            pygame.draw.circle(surf, col, (rx + 12, ry + 12), 3)
        elif k == "TERMINAL":
            fc = FACTION_COLORS.get(t.faction, (240, 210, 255))
            pygame.draw.rect(surf, (190, 100, 255) if t.powered else (80, 50, 90), (rx + 4, ry + 4, T - 8, T - 8))
            pygame.draw.rect(surf, fc if t.powered else (110, 90, 120), (rx + 6, ry + 6, T - 12, 4))
            pygame.draw.rect(surf, fc, (rx + 3, ry + 3, T - 6, T - 6), 1)
        elif k == "BENCH":
            col = (220, 145, 55) if t.powered else (110, 80, 50)
            pygame.draw.rect(surf, col, (rx + 3, ry + 3, T - 6, T - 6), 2)
            pygame.draw.line(surf, col, (rx + 6, ry + 12), (rx + 18, ry + 12), 1)
        elif k == "PIPE":      # GAS main: lime -> red as it fails
            q = t.health / 100.0
            col = (int(150 + 85 * (1 - q)), int(225 * q + 70 * (1 - q)), int(70 * q + 60 * (1 - q)))
            pygame.draw.line(surf, col, (rx + 1, ry + 12), (rx + 23, ry + 12), 6)
            pygame.draw.line(surf, (235, 255, 200), (rx + 1, ry + 10), (rx + 23, ry + 10), 1)
            if t.patched:
                pygame.draw.rect(surf, (230, 170, 60), (rx + 9, ry + 8, 6, 8), 1)
        elif k == "WATER":     # WATER main: blue -> red
            q = t.health / 100.0
            col = (int(60 + 175 * (1 - q)), int(130 * q + 70 * (1 - q)), int(255 * q + 60 * (1 - q)))
            pygame.draw.line(surf, col, (rx + 1, ry + 12), (rx + 23, ry + 12), 6)
            pygame.draw.line(surf, (210, 235, 255), (rx + 1, ry + 10), (rx + 23, ry + 10), 1)
            pygame.draw.circle(surf, (230, 245, 255), (rx + 8, ry + 12), 1)
            pygame.draw.circle(surf, (230, 245, 255), (rx + 16, ry + 12), 1)
            if t.patched:
                pygame.draw.rect(surf, (230, 170, 60), (rx + 9, ry + 8, 6, 8), 1)
        elif k == "CABLE":
            q = t.health / 100.0
            pygame.draw.line(surf, (245, int(205 * q), 40), (rx + 12, ry + 1), (rx + 12, ry + 23), 4)
            if t.patched:
                pygame.draw.rect(surf, (230, 170, 60), (rx + 8, ry + 9, 8, 6), 1)
        elif k == "RELAY":     # WiFi repeater
            alive = t.powered and t.health >= 40
            col = (90, 255, 170) if alive else ((255, 90, 80) if t.health < 40 else (120, 120, 130))
            pygame.draw.rect(surf, (50, 56, 70), (rx + 8, ry + 15, 8, 6))
            pygame.draw.line(surf, col, (rx + 12, ry + 15), (rx + 12, ry + 7), 2)
            pygame.draw.circle(surf, col, (rx + 12, ry + 6), 2)
            if alive and int(self.clock * 2) % 2 == 0:
                pygame.draw.arc(surf, col, (rx + 5, ry + 0, 14, 12), 0.7, 2.4, 1)
            elif alive:
                pygame.draw.arc(surf, col, (rx + 2, ry - 3, 20, 18), 0.8, 2.3, 1)

    def draw_world(self, fx):
        sim, surf, env = self.sim, self.world, self.sim.env
        surf.fill(BG_COLOR)
        for col in sim.grid:
            for t in col:
                self.draw_tile(surf, t)

        # floods and gas clouds
        haz = self.haz
        haz.fill((0, 0, 0, 0))
        for x in range(GRID_SIZE):
            wx, gx = env.water[x], env.gas[x]
            for y in range(GRID_SIZE):
                w, g = wx[y], gx[y]
                if w > 0.04:
                    haz.fill((60, 130, 255, int(35 + 110 * w)), (x * T, y * T, T, T))
                if g > 0.04:
                    haz.fill((170, 230, 60, int(25 + 105 * g)), (x * T, y * T, T, T))
        # darkness where the lights are out
        for (x, y), z in env.zone_of.items():
            if not env.zone_ok[z] and sim.grid[x][y].kind != "WALL":
                haz.fill((0, 0, 14, 150 + int(12 * ((x + y + int(self.clock * 3)) % 2))), (x * T, y * T, T, T))
        if self.overlay != "NONE":
            for x, y in sim.floor_tiles:
                if self.overlay == "WIFI":
                    haz.fill((60, 230, 200, 48) if env.cover[x][y] else (240, 70, 70, 56), (x * T, y * T, T, T))
                else:
                    haz.fill((80, 255, 120, 44) if env.lit(x, y) else (255, 80, 60, 70), (x * T, y * T, T, T))
        surf.blit(haz, (0, 0))

        for s in sim.scrap:
            sx, sy = s["x"] * T, s["y"] * T
            pygame.draw.rect(surf, (60, 62, 70), (sx + 3, sy + 14, 18, 7))
            pygame.draw.rect(surf, (95, 98, 108), (sx + 7, sy + 9, 10, 6))
            pygame.draw.rect(surf, CLASS_COLORS.get(s["rclass"], (200, 200, 200)), (sx + 10, sy + 11, 3, 3))
            pygame.draw.line(surf, (255, 150, 50), (sx + 5, sy + 13), (sx + 8, sy + 8), 1)
            pygame.draw.line(surf, (150, 150, 160), (sx + 16, sy + 8), (sx + 20, sy + 13), 1)

        for r in sorted(sim.robots, key=lambda r: r.vy):
            j = 2 if r.state == "OVERFLOW" else (1 if r.state != "OFFLINE" and max(r.cortisol, r.adrenaline) > 85 else 0)
            if r.state == "STUNNED":
                j = 1
            ox, oy = (self.rng.randint(-j, j), self.rng.randint(-j, j)) if j else (0, 0)
            px_x, px_y = int(r.vx * T) + ox, int(r.vy * T) + oy
            if r is sim.selected_robot:
                col = (120, 230, 255) if self.view.follow else (255, 255, 255)
                pygame.draw.circle(surf, col, (px_x + 12, px_y + 12), 13, 1)
            sprite = self.sprites[r.rclass].copy()
            if r.state == "OFFLINE":
                sprite.fill((110, 110, 120, 255), special_flags=pygame.BLEND_RGBA_MULT)
            elif r.condemned:
                sprite.fill((255, 150, 150, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(sprite, (px_x, px_y))
            pygame.draw.rect(surf, FACTION_COLORS.get(r.faction, (150, 150, 150)), (px_x + 1, px_y + 1, 4, 4))   # allegiance pip
            pygame.draw.rect(surf, (10, 12, 16), (px_x + 1, px_y + 1, 4, 4), 1)
            if self.show_mood and r.state != "OFFLINE":
                pygame.draw.rect(surf, (12, 14, 18), (px_x + 1, px_y + 21, 22, 3))
                for i, (val, col) in enumerate(((r.dopamine, (65, 175, 245)), (r.cortisol, (240, 195, 50)),
                                                (r.adrenaline, (240, 70, 70)))):
                    pygame.draw.rect(surf, col, (px_x + 2 + i * 7, px_y + 22, max(0, int(7 * val / 100)), 1))
            if r.battery < 22 and r.state != "OFFLINE" and int(self.clock * 3) % 2 == 0:
                pygame.draw.rect(surf, (255, 70, 70), (px_x + 18, px_y + 1, 5, 3))
            if r.rclass == "BUILDER" and r.carrying:
                pygame.draw.rect(surf, (120, 120, 130), (px_x + 8, px_y - 3, 8, 4))

        fx.draw_world(surf, sim)

    # ------------------------------------------------------------------ overlays (screen space)
    def robot_emote(self, r):
        if r.rogue_flag:
            return "!!!", (255, 55, 55)
        if r.state == "STRIKING":
            return "||", (255, 220, 90)
        if r.condemned:
            return "X", (255, 90, 90)
        if r.is_confused():
            return "?", (255, 130, 255)
        if r.state == "TRAINING":
            return "^^", (255, 235, 140)
        if r.state in ("OFFLINE", "STUNNED", "CHARGING"):
            return "zZ", (250, 215, 70)
        if r.state == "HEALING":
            return "++", (140, 255, 170)
        if r.state == "WORKING":
            return "+", (80, 245, 220)
        if r.dopamine > 72:
            return ":)", (110, 210, 255)
        return None

    def draw_label(self, screen, text, cx, y, fg, bg=(15, 18, 24), border=None, left=False):
        img = self.font_sm.render(text, True, fg)
        rect = img.get_rect(midleft=(int(cx), int(y))) if left else img.get_rect(center=(int(cx), int(y)))
        rect.clamp_ip(pygame.Rect(2, 2, MAP_PX - 4, MAP_PX - 4))
        box = rect.inflate(8, 4)
        pygame.draw.rect(screen, bg, box, border_radius=3)
        if border:
            pygame.draw.rect(screen, border, box, 1, border_radius=3)
        screen.blit(img, rect)

    def hovered(self):
        mx, my = self.mouse
        if mx >= MAP_PX:
            return None, None
        tx, ty = self.view.tile_at(mx, my)
        if not (0 <= tx < GRID_SIZE and 0 <= ty < GRID_SIZE):
            return None, None
        return self.sim.occupant(tx, ty), self.sim.get_tile(tx, ty)

    def draw_overlays(self, screen, fx):
        sim, v = self.sim, self.view
        fx.draw_popups(screen, v, self.font_sm)
        hover_robot, hover_tile = self.hovered()
        for r in sim.robots:
            sx, sy = v.world_to_screen(r.vx * T + T / 2, r.vy * T + T / 2)
            if not (-20 <= sx < MAP_PX + 20 and -20 <= sy < MAP_PX + 20):
                continue
            top = sy - (T / 2) * v.zoom
            emote = self.robot_emote(r)
            if emote:
                self.draw_label(screen, emote[0], sx, top - 6, emote[1])
            show = r is sim.selected_robot or r is hover_robot or self.all_bubbles
            if show and r is not self.drag:
                text = r.thought if len(r.thought) <= 42 else r.thought[:41] + "…"
                self.draw_label(screen, text, sx, top - (26 if emote else 14), (190, 245, 190),
                                border=CLASS_COLORS[r.rclass])

        if self.drag:
            mx, my = self.mouse
            if mx < MAP_PX:
                ghost = pygame.transform.scale(self.sprites[self.drag.rclass], (int(T * v.zoom), int(T * v.zoom)))
                ghost.set_alpha(150)
                screen.blit(ghost, (mx - ghost.get_width() // 2, my - ghost.get_height() // 2))
                tx, ty = v.tile_at(mx, my)
                ok = sim.is_walkable(tx, ty) and not sim.occupant(tx, ty, ignore=self.drag)
                bx, by = v.world_to_screen(tx * T, ty * T)
                pygame.draw.rect(screen, (90, 255, 140) if ok else (255, 80, 80), (bx, by, T * v.zoom, T * v.zoom), 2)
        elif self.mouse[0] < MAP_PX and hover_tile is not None:
            self.draw_tooltip(screen, hover_robot, hover_tile)

        # news ticker: the last few big moments
        fresh = [e for e in sim.story_feed[-14:] if e["imp"] >= 2 and sim.time - e["t"] < 14][-3:]
        for i, e in enumerate(fresh):
            age = sim.time - e["t"]
            msg = e["msg"] if len(e["msg"]) <= 74 else e["msg"][:73] + "…"
            self.draw_label(screen, msg, 8, 42 + i * 22, CAT_COLORS.get(e["cat"], TEXT_MAIN),
                            bg=(8, 10, 14), border=CAT_COLORS.get(e["cat"], None) if age < 3 else None, left=True)

        if self.tool != "SELECT":
            self.draw_label(screen, f"TOOL: {self.tool}  (ESC to cancel)", MAP_PX / 2, 14, (255, 220, 120))
        if self.overlay != "NONE":
            self.draw_label(screen, f"OVERLAY: {self.overlay}  (O to change)", MAP_PX - 110, 34, (160, 240, 255))
        if self.toast_t > 0:
            self.draw_label(screen, self.toast_text, MAP_PX / 2, MAP_PX - 18, (255, 255, 255), border=(110, 210, 255))
        if sim.paused and not sim.ended:
            self.draw_label(screen, "PAUSED", MAP_PX - 40, 14, (255, 200, 90))
        if self.show_help:
            self.draw_help(screen)
        if sim.ended:
            self.draw_end_screen(screen)

    def draw_tooltip(self, screen, robot, tile):
        sim, env = self.sim, self.sim.env
        scrap = next((s for s in sim.scrap if s["x"] == tile.x and s["y"] == tile.y), None)
        if robot:
            lines = [f"{robot.name} [{robot.rclass}]  {robot.state}",
                     f"{FACTION_NAMES[robot.faction]}  grievance {robot.grievance:.0f}",
                     f"{robot.uni_rules['movement']}/{robot.uni_rules['survival']}/{robot.uni_rules['overflow']}",
                     f"{robot.cls_rules['method']}/{robot.cls_rules['style']}"]
        elif scrap:
            lines = [f"SCRAP of {scrap['name']}", "A BUILDER can rebuild this"]
        elif tile.kind in ALL_FAULT_KINDS:
            nice = {"PIPE": "GAS PIPE", "WATER": "WATER PIPE", "CABLE": "CABLE", "RELAY": "WIFI RELAY"}[tile.kind]
            lines = [f"{nice} ({tile.x},{tile.y})  {tile.health:.0f}%" + ("  PATCHED" if tile.patched else "")]
        elif tile.kind in ("CHARGER", "TERMINAL"):
            who = f" ({FACTION_NAMES[tile.faction]})" if tile.faction in FACTION_NAMES else ""
            lines = [f"{tile.kind}{who} ({tile.x},{tile.y})  " + ("ON" if tile.powered else "OFF")]
        elif tile.kind == "BENCH":
            lines = ["REPAIR BENCH (heals HP, builds robots)"]
        elif tile.kind == "WALL":
            return
        else:
            lines = [f"Deck plating ({tile.x},{tile.y})"]
        if tile.kind != "WALL":
            w, g = env.water[tile.x][tile.y], env.gas[tile.x][tile.y]
            lines.append(f"{env.zone_name(tile.x, tile.y)} | {'lit' if env.lit(tile.x, tile.y) else 'DARK'} | "
                         f"{'WiFi' if env.signal(tile.x, tile.y) else 'no signal'}")
            if w > 0.05 or g > 0.05:
                lines.append(f"water {w:.0%}  gas {g:.0%}")
        w_ = max(self.font_sm.size(s)[0] for s in lines) + 10
        h = len(lines) * 15 + 6
        mx, my = self.mouse
        x, y = min(mx + 14, MAP_PX - w_ - 2), min(my + 14, MAP_PX - h - 2)
        pygame.draw.rect(screen, (10, 12, 16), (x, y, w_, h), border_radius=3)
        pygame.draw.rect(screen, (90, 100, 125), (x, y, w_, h), 1, border_radius=3)
        for i, s in enumerate(lines):
            screen.blit(self.font_sm.render(s, True, TEXT_MAIN), (x + 5, y + 3 + i * 15))

    def draw_help(self, screen):
        lines = [
            ("METALLIC VILLAGE - CONTROLS", (110, 210, 255)),
            ("SPACE pause   1/2/3 speed (1x 3x 6x)   TAB next robot", TEXT_MAIN),
            ("Click robot select | drag it to move it | right-click = follow", TEXT_MAIN),
            ("Click the name at the top of the panel for a list of robots", TEXT_MAIN),
            ("Wheel / Z / X zoom   Arrows pan   F follow cam", TEXT_MAIN),
            ("T cycle tool: SELECT / BREAK / FIX / ZAP", TEXT_MAIN),
            ("O overlay: WiFi coverage / power   C feed tab   D difficulty", TEXT_MAIN),
            ("R revive   S save   L load newest   E export chronicle", TEXT_MAIN),
            ("M mood bars   B all bubbles   N sound   ESC cancel", TEXT_MAIN),
            ("", TEXT_DIM),
            ("THE SHIP", (110, 210, 255)),
            ("Gas + coolant pipes run the generator -> power zones -> light,", TEXT_DIM),
            ("chargers, terminals, benches, WiFi relays. No WiFi = no tickets.", TEXT_DIM),
            ("Lime pipe = gas, blue pipe = water. Water shorts cables and", TEXT_DIM),
            ("shocks electricians; sparks ignite gas. PIPE robots are waterproof.", TEXT_DIM),
            ("Square pip on a robot: gold = Directorate, green = Commons.", TEXT_DIM),
            ("!!! rogue  || strike  ? confused  X condemned  zZ down  + working", TEXT_DIM),
            ("^^ retraining (helpless until the course ends)", TEXT_DIM),
        ]
        w, h = 470, len(lines) * 17 + 16
        x, y = (MAP_PX - w) // 2, 70
        panel = pygame.Surface((w, h), pygame.SRCALPHA)
        panel.fill((8, 10, 14, 236))
        screen.blit(panel, (x, y))
        pygame.draw.rect(screen, (90, 110, 150), (x, y, w, h), 1)
        for i, (s, col) in enumerate(lines):
            screen.blit(self.font_sm.render(s, True, col), (x + 10, y + 8 + i * 17))

    def draw_end_screen(self, screen):
        e = self.sim.ended
        shade = pygame.Surface((MAP_PX, MAP_PX), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 175))
        screen.blit(shade, (0, 0))
        mins, secs = int(e["time"] // 60), int(e["time"] % 60)
        title = self.font_lg.render("THE COLONY HAS FALLEN", True, (255, 90, 80))
        screen.blit(title, title.get_rect(center=(MAP_PX // 2, 190)))
        sub = self.font_md.render(f"It endured {mins} minutes {secs:02d} seconds  ({e['difficulty']})", True, TEXT_MAIN)
        screen.blit(sub, sub.get_rect(center=(MAP_PX // 2, 222)))
        for i, line in enumerate(wrap_text(self.font_sm, e["cause"], 460)):
            img = self.font_sm.render(line, True, (230, 200, 160))
            screen.blit(img, img.get_rect(center=(MAP_PX // 2, 256 + i * 17)))
        s = e["stats"]
        rows = [f"peak population {s['peak_pop']}   built {s['built']}   scrapped {s['scrapped']}",
                f"disasters {s['disasters']}   explosions {s['explosions']}   blackouts {s['blackouts']}",
                f"treaties {s['treaties']}   civil wars {s['civil_wars']}   defections {s['defections']}   strikes {s['strikes']}",
                f"overflows {s['overflows']}   mutations {s['mutations']}   rescues {s['rescues']}   arrests {s['arrests']}"]
        for i, line in enumerate(rows):
            img = self.font_sm.render(line, True, TEXT_DIM)
            screen.blit(img, img.get_rect(center=(MAP_PX // 2, 320 + i * 18)))
        tip = self.font_sm.render("NEW to start again  |  E exports the chronicle  |  L loads a save", True, (140, 200, 255))
        screen.blit(tip, tip.get_rect(center=(MAP_PX // 2, 430)))

    # ------------------------------------------------------------------ panel
    def btn(self, screen, x, y, w, h, label, cb, active=False, fg=TEXT_MAIN, center=True):
        rect = pygame.Rect(x, y, w, h)
        pygame.draw.rect(screen, (55, 85, 125) if active else (36, 40, 52), rect, border_radius=3)
        pygame.draw.rect(screen, (80, 90, 115), rect, 1, border_radius=3)
        img = self.font_sm.render(label, True, fg)
        pos = img.get_rect(center=rect.center) if center else (x + 6, y + (h - img.get_height()) // 2)
        screen.blit(img, pos)
        self.buttons.append((rect, cb))

    def row(self, screen, y, specs, x=None, total=None, h=24):
        x = MAP_PX + 12 if x is None else x
        total = PANEL_W - 24 if total is None else total
        gap = 5
        n = len(specs)
        w = (total - gap * (n - 1)) // n
        for i, (label, cb, active) in enumerate(specs):
            self.btn(screen, x + i * (w + gap), y, w, h, label, cb, active)

    def bar(self, screen, x, y, w, h, val, color, label, maxv=100.0):
        pygame.draw.rect(screen, (35, 38, 48), (x, y, w, h))
        pygame.draw.rect(screen, color, (x, y, int(w * max(0, min(maxv, val)) / maxv), h))
        pygame.draw.rect(screen, (70, 75, 90), (x, y, w, h), 1)
        screen.blit(self.font_sm.render(label, True, TEXT_MAIN), (x + 6, y + 1))

    def village_stats(self):
        sim, env = self.sim, self.sim.env
        n = len(sim.robots)
        live = [r for r in sim.robots if r.state != "OFFLINE"]
        avg = lambda a: sum(getattr(r, a) for r in live) / max(1, len(live))
        relays = sim.tiles_of("RELAY")
        st = {"online": len(live), "total": n, "rogue": sum(1 for r in sim.robots if r.rogue_flag),
              "dop": avg("dopamine"), "cor": avg("cortisol"), "adr": avg("adrenaline"),
              "tickets": len(sim.tickets), "scrap": len(sim.scrap),
              "bad": sum(1 for t in sim.grid_tiles() if t.kind in ALL_FAULT_KINDS and t.health < 65),
              "lit": sum(env.zone_ok.values()), "zones": len(env.zone_ok),
              "relays_ok": sum(1 for t in relays if t.powered and t.health >= 40), "relays": len(relays),
              "gas_cells": sum(1 for row in env.gas for v in row if v >= 0.3), "flood": len(env.shock_water)}
        stress = max(st["cor"], st["adr"])
        if st["rogue"] or st["online"] < n - 2 or stress >= 60 or not env.generator:
            st["status"], st["color"] = "CRISIS", (255, 90, 90)
        elif st["online"] < n or stress >= 40 or st["lit"] < st["zones"]:
            st["status"], st["color"] = "TENSE", (250, 200, 70)
        else:
            st["status"], st["color"] = "HARMONY", (90, 235, 140)
        return st

    def draw_graph(self, screen, x, y, w, h):
        sim = self.sim
        pygame.draw.rect(screen, (10, 12, 16), (x, y, w, h))
        pygame.draw.rect(screen, (50, 55, 70), (x, y, w, h), 1)
        for frac in (0.25, 0.5, 0.75):
            gy = y + int(h * (1 - frac))
            pygame.draw.line(screen, (28, 32, 42), (x + 1, gy), (x + w - 2, gy))
        hist = list(sim.history)
        if len(hist) >= 2:
            step = (w - 4) / 239.0
            x0 = x + w - 2 - step * (len(hist) - 1)
            for idx, col in ((1, (65, 175, 245)), (2, (240, 195, 50)), (3, (240, 70, 70)), (6, (190, 90, 255))):
                pts = [(x0 + i * step, y + h - 12 - (h - 16) * min(100, hs[idx]) / 100.0) for i, hs in enumerate(hist)]
                pygame.draw.lines(screen, col, False, pts, 1)
            for i, hs in enumerate(hist):
                px_ = int(x0 + i * step)
                if hs[4] > 0:
                    pygame.draw.rect(screen, (255, 60, 60), (px_, y + h - 5, 2, 4))
                elif hs[5] > 0:
                    pygame.draw.rect(screen, (120, 120, 130), (px_, y + h - 5, 2, 4))
        x_ = x + 4
        for label, col in (("DOP", (65, 175, 245)), ("COR", (240, 195, 50)), ("ADR", (240, 70, 70)), ("TENSION", (190, 90, 255))):
            img = self.font_sm.render(label, True, col)
            screen.blit(img, (x_, y + 1))
            x_ += img.get_width() + 8

    def draw_inspector(self, screen, x, y, w):
        sim = self.sim
        r = sim.selected_robot
        if not r:
            return y
        ccol = CLASS_COLORS[r.rclass]
        head = pygame.Rect(x - 3, y - 3, w + 3, 20)     # the name opens the robot list
        pygame.draw.rect(screen, (36, 40, 52), head, border_radius=3)
        pygame.draw.rect(screen, (80, 90, 115), head, 1, border_radius=3)
        screen.blit(self.font_md.render(f"{r.name} [{r.rclass}]", True, ccol), (x, y))
        pygame.draw.polygon(screen, TEXT_MAIN, [(head.right - 16, y + 4), (head.right - 6, y + 4), (head.right - 11, y + 10)])
        fc = FACTION_COLORS.get(r.faction, TEXT_DIM)
        screen.blit(self.font_sm.render(f"{FACTION_NAMES[r.faction]}  grv {r.grievance:.0f}", True, fc), (x, y + 18))
        y += 35
        screen.blit(self.font_sm.render(f"{r.state}  trauma {r.trauma}/3" + ("  CONDEMNED" if r.condemned else ""), True, TEXT_DIM), (x, y))
        y += 16
        for line in wrap_text(self.font_sm, "> " + r.thought, w)[:2]:
            screen.blit(self.font_sm.render(line, True, (180, 240, 180)), (x, y))
            y += 15
        y += 6
        for val, col, label in ((r.battery, (70, 200, 110), "BATTERY"), (r.hp, (210, 120, 90), "HP"),
                                (r.dopamine, (65, 175, 245), "DOPAMINE"), (r.cortisol, (240, 195, 50), "CORTISOL"),
                                (r.adrenaline, (240, 70, 70), "ADRENALINE")):
            if label == "HP" and sim.bodies:      # bar is relative to this body's maximum
                self.bar(screen, x, y, w, 15, val, col, f"HP: {val:.0f} / {r.hp_max:.0f}", maxv=r.hp_max)
            else:
                self.bar(screen, x, y, w, 15, val, col, f"{label}: {val:.0f}")
            y += 18
        if sim.bodies:
            y = self.draw_body(screen, r, x, y)
        y += 6

        def cycler(table, rules, slot):
            def cycle():
                opts = table[slot]
                rules[slot] = opts[(opts.index(rules[slot]) + 1) % len(opts)]
            return cycle
        items = [(f"{s.upper()}: {v}", cycler(UNIVERSAL_RULES, r.uni_rules, s), TEXT_MAIN) for s, v in r.uni_rules.items()]
        items += [(f"{s.upper()}: {v}", cycler(CLASS_RULES[r.rclass], r.cls_rules, s), ccol) for s, v in r.cls_rules.items()]
        for label, cb, fg in items:
            self.btn(screen, x, y, w, 22, label, cb, fg=fg, center=False)
            y += 25
        y += 3
        self.row(screen, y, [("+DOP", lambda: r.add_ccc(dop=25), False), ("+COR", lambda: r.add_ccc(cor=25), False),
                             ("+ADR", lambda: r.add_ccc(adr=25), False),
                             ("REVIVE", lambda: sim.revive_robot(r), r.state == "OFFLINE")], x=x, total=w)
        return y + 28

    def draw_body(self, screen, r, x, y):
        sim = self.sim
        n = lambda v: f"{round(v, 1):g}"
        lines = [(f"POWER {n(r.power)}  MIND {n(r.wisdom)}  SPEED {n(r.speed)}", TEXT_MAIN)]
        if r.rclass in ROLE.ROLES:
            lines.append((f"fit {sim.roles.fit(r, r.rclass):.1f}  skill {r.skill.get(r.rclass, 90.0):.0f}%"
                          f"  work x{sim.roles.efficiency(r):.2f}", TEXT_DIM))
        if r.pending_role:
            lines.append((f"RETRAINING: {r.pending_role}  {max(0.0, r.train_timer):.0f}s", (255, 235, 140)))
        for text, col in lines:
            screen.blit(self.font_sm.render(text, True, col), (x, y))
            y += 15
        return y

    def draw_census(self, screen, x, y):
        """Who holds which job in each government; red = seats standing empty."""
        sim = self.sim
        for fac, seats in sim.roles.seats.items():
            seats = sim.doctrine(fac, "seats", seats)
            cx = x
            items = [(FACTION_NAMES[fac][:3], FACTION_COLORS[fac])]
            for role in ROLE.PRIORITY:
                have = sum(1 for r in sim.robots if r.faction == fac and r.rclass == role and r.state != "OFFLINE")
                items.append((f"{role[0]}{have}", (255, 90, 80) if have < seats.get(role, 0) else CLASS_COLORS[role]))
            for text, col in items:
                img = self.font_sm.render(text, True, col)
                screen.blit(img, (cx, y))
                cx += img.get_width() + 8
            y += 15
        return y

    def draw_status_blocks(self, screen, x, y, w):
        sim, env, pol = self.sim, self.sim.env, self.sim.pol
        st = self.village_stats()
        mm, ss = int(sim.time // 60), int(sim.time % 60)
        screen.blit(self.font_sm.render("COLONY", True, TEXT_MAIN), (x, y))
        screen.blit(self.font_sm.render(st["status"], True, st["color"]), (x + 56, y))
        screen.blit(self.font_sm.render(f"T+{mm}:{ss:02d}", True, TEXT_DIM), (x + 130, y))
        y += 15
        gcol = (140, 225, 160) if env.generator else (255, 90, 80)
        screen.blit(self.font_sm.render(f"GEN {'ON' if env.generator else 'DOWN'}  gas {env.gas_frac:.0%} cool {env.cool_frac:.0%}", True, gcol), (x, y))
        y += 15
        zcol = TEXT_DIM if st["lit"] == st["zones"] else (255, 200, 90)
        screen.blit(self.font_sm.render(f"lit {st['lit']}/{st['zones']}  relays {st['relays_ok']}/{st['relays']}", True, zcol), (x, y))
        y += 15
        screen.blit(self.font_sm.render(f"robots {st['online']}/{st['total']} rogue {st['rogue']} scrap {st['scrap']}", True, TEXT_DIM), (x, y))
        y += 15
        screen.blit(self.font_sm.render(f"tix {st['tickets']} faults {st['bad']} gas {st['gas_cells']} flood {st['flood']}", True, TEXT_DIM), (x, y))
        y += 21

        sc = STAGE_COLORS[pol.stage]
        screen.blit(self.font_sm.render("POLITICS", True, TEXT_MAIN), (x, y))
        screen.blit(self.font_sm.render(pol.stage, True, sc), (x + 76, y))
        if pol.treaty > 0:
            screen.blit(self.font_sm.render(f"TREATY {int(pol.treaty // 60)}:{int(pol.treaty % 60):02d}", True, (140, 255, 190)), (x + 150, y))
        elif pol.summit is not None:
            screen.blit(self.font_sm.render("SUMMIT", True, (255, 220, 120)), (x + 150, y))
        y += 16
        self.bar(screen, x, y, w, 14, pol.tension, sc, f"TENSION {pol.tension:.0f}   contact {pol.familiarity:.0f}")
        y += 18
        counts = pol.counts()
        cx = x
        for f in ("DIR", "COM", "NEU"):
            on, tot = counts[f]
            label = f"{FACTION_NAMES[f][:3]} {on}/{tot}   "
            img = self.font_sm.render(label, True, FACTION_COLORS[f])
            screen.blit(img, (cx, y))
            cx += img.get_width()
        if sim.mobility:
            return self.draw_census(screen, x, y + 18) + 5
        return y + 20

    def draw_feed(self, screen, x, y, w, bottom):
        sim = self.sim
        self.story_hits = []
        tabs = []
        for i, name in enumerate(FEED_TABS):
            tabs.append((name, (lambda i=i: setattr(self, "feed_tab", i)), self.feed_tab == i))
        self.row(screen, y, tabs, x=x, total=330, h=20)
        screen.blit(self.font_sm.render("click a line to jump", True, (90, 98, 118)), (x + 342, y + 3))
        y += 26
        entries = []
        if FEED_TABS[self.feed_tab] == "LOG":
            entries = [({"t": 0, "msg": m, "cat": "INFO", "at": None}, False) for m in sim.logs[-16:]]
        else:
            need = 2 if self.feed_tab == 0 else 1
            for e in [e for e in sim.story_feed if e["imp"] >= need][-24:]:
                entries.append((e, True))
        lines = []
        for e, stamped in entries:
            prefix = f"{int(e['t'] // 60):02d}:{int(e['t'] % 60):02d} " if stamped else ""
            wrapped = wrap_text(self.font_sm, prefix + e["msg"], w)
            for k, line in enumerate(wrapped):
                lines.append((("   " + line) if k and stamped else line, CAT_COLORS.get(e["cat"], TEXT_DIM), e["at"]))
        room = max(1, (bottom - y) // 15)
        for text, col, at in lines[-room:]:
            screen.blit(self.font_sm.render(text, True, col), (x, y))
            if at:
                self.story_hits.append((pygame.Rect(x, y, w, 15), at))
            y += 15

    def draw_panel(self, screen):
        sim = self.sim
        self.buttons.clear()
        X, W = MAP_PX + 12, PANEL_W - 24
        pygame.draw.rect(screen, PANEL_BG, (MAP_PX, 0, PANEL_W, HEIGHT))
        pygame.draw.line(screen, (60, 65, 80), (MAP_PX, 0), (MAP_PX, HEIGHT), 2)
        screen.blit(self.font_lg.render("METALLIC VILLAGE // GOD-MODE", True, (110, 210, 255)), (X, 8))
        screen.blit(self.font_sm.render("H = help", True, (90, 98, 118)), (X + W - 56, 12))

        self.row(screen, 34, [
            ("PAUSE" if not sim.paused else "PLAY", self.toggle_pause, sim.paused),
            ("1X", lambda: self.set_speed(1), sim.sim_speed == 1), ("3X", lambda: self.set_speed(3), sim.sim_speed == 3),
            ("6X", lambda: self.set_speed(6), sim.sim_speed == 6), ("+CHAOS", sim.inject_chaos, False),
            ("+LEAK", sim.spawn_leak, False), ("+DISASTER", sim.env.disaster, False)])
        self.row(screen, 62, [(t, (lambda t=t: setattr(self, "tool", t)), self.tool == t) for t in TOOLS] + [
            ("FOLLOW", lambda: self.set_follow(not self.view.follow), self.view.follow),
            ({"NONE": "OVERLAY", "WIFI": "WIFI MAP", "POWER": "POWER MAP"}[self.overlay], self.cycle_overlay, self.overlay != "NONE")])
        self.row(screen, 90, [
            ("SAVE", self.game.save, False), ("LOAD", self.game.load, False), ("NEW", self.game.new, False),
            (f"DIFF: {sim.difficulty}", self.cycle_difficulty, False),
            ("SOUND", lambda: self.toast("Sound OFF" if self.game.audio.toggle() else "Sound ON"),
             not self.game.audio.muted and self.game.audio.enabled),
            ("CHRONICLE", self.game.export_chronicle, False)])
        pygame.draw.line(screen, (50, 55, 70), (X, 120), (X + W, 120), 1)

        c1x, c1w = X, 262
        c2x, c2w = X + 274, W - 274
        y_left = self.draw_inspector(screen, c1x, 128, c1w)
        y_right = self.draw_status_blocks(screen, c2x, 128, c2w)
        self.draw_graph(screen, c2x, y_right, c2w, 74)
        feed_y = max(y_left, y_right + 80) + 4
        pygame.draw.line(screen, (50, 55, 70), (X, feed_y - 2), (X + W, feed_y - 2), 1)
        self.draw_feed(screen, X, feed_y + 2, W, HEIGHT - 2)
        head = pygame.Rect(c1x - 3, 125, c1w + 3, 20)
        if sim.selected_robot:
            if self.show_roster:
                self.draw_roster(screen, head)
            self.buttons.append((head, self.toggle_roster))   # kept last: handle_event relies on it

    def draw_roster(self, screen, head):
        robots = sorted(self.sim.robots, key=lambda r: (r.faction, r.id))
        h = 22
        self.roster_rect = box = pygame.Rect(head.x, head.bottom + 1, PANEL_W - 24, h * len(robots) + 4)
        pygame.draw.rect(screen, (12, 14, 20), box)
        pygame.draw.rect(screen, (90, 110, 150), box, 1)
        entries = []
        for i, r in enumerate(robots):
            rect = pygame.Rect(box.x + 2, box.y + 2 + i * h, box.w - 4, h)
            if r is self.sim.selected_robot or rect.collidepoint(self.mouse):
                pygame.draw.rect(screen, (55, 85, 125), rect)
            for dx, text, col in ((6, r.name, CLASS_COLORS[r.rclass]), (110, r.rclass, CLASS_COLORS[r.rclass]),
                                  (200, FACTION_NAMES[r.faction][:3], FACTION_COLORS.get(r.faction, TEXT_DIM)),
                                  (250, r.state, TEXT_DIM)):
                screen.blit(self.font_sm.render(text, True, col), (rect.x + dx, rect.y + 4))
            entries.append((rect, lambda r=r: self.pick_robot(r)))
        # the list sits on top: its rows win, and its frame swallows clicks meant for whatever is underneath
        self.buttons[:0] = entries + [(box, lambda: None)]

    # ------------------------------------------------------------------ frame
    def draw(self, screen, fx):
        self.draw_world(fx)
        v = self.view
        screen.fill(BG_COLOR, (0, 0, MAP_PX, MAP_PX))
        ox = oy = 0
        if fx.shake > 0.3:
            ox, oy = int(self.rng.uniform(-fx.shake, fx.shake)), int(self.rng.uniform(-fx.shake, fx.shake))
        if v.zoom == 1.0:
            screen.blit(self.world, (ox, oy))
        else:
            screen.blit(pygame.transform.scale(self.world.subsurface(v.crop()), (MAP_PX, MAP_PX)), (ox, oy))
        self.draw_overlays(screen, fx)
        self.draw_panel(screen)
