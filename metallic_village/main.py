"""Metallic Village - Autonomous Robot Ecosystem.   Run:  python main.py  [--seed N] [--load [file]] [--no-sound]"""
import argparse
import math
import time

import pygame

import persistence
from audio import Audio
from config import FPS, HEIGHT, WIDTH
from fx import FX
from ui import UI
from world import Simulation

MAX_STEP = 0.05   # the sim is advanced in slices no longer than this, so 6x speed stays accurate


class Game:
    def __init__(self, seed=None, load_path=None, sound=True, difficulty=None, scenario="classic"):
        pygame.init()
        pygame.display.set_caption("Metallic Village - Autonomous Robot Ecosystem")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        mono = "consolas,dejavusansmono,couriernew,monospace"
        fonts = (pygame.font.SysFont(mono, 13), pygame.font.SysFont(mono, 15, bold=True),
                 pygame.font.SysFont(mono, 18, bold=True))
        self.audio = Audio(sound)
        self.fx = FX()
        self.now = time.time()
        self.sim = Simulation(seed=seed, difficulty=difficulty, scenario=scenario)
        self.ui = UI(self, fonts)
        if load_path:
            self.load(load_path)
        self.running = True

    # ---- game-level actions (called by the UI) -----------------------------------
    def new(self):
        self.sim = Simulation(difficulty=self.sim.difficulty, scenario=self.sim.scenario)
        self.fx = FX()
        self.ui.drag = None
        self.ui.toast(f"New colony ({self.sim.difficulty})")

    def export_chronicle(self):
        import os, time
        os.makedirs(persistence.SAVE_DIR, exist_ok=True)
        path = os.path.join(persistence.SAVE_DIR, time.strftime("chronicle_%Y%m%d_%H%M%S.txt"))
        with open(path, "w") as f:
            f.write(self.sim.chronicle_text())
        self.ui.toast("Chronicle: " + path.split("/")[-1].split(chr(92))[-1])

    def save(self):
        path = persistence.save_game(self.sim)
        self.ui.toast(f"Saved: {path.split('/')[-1].split(chr(92))[-1]}")

    def load(self, path=None):
        path = path or persistence.latest_save()
        if not path:
            self.ui.toast("No saves yet - press S to save")
            return
        try:
            self.sim = persistence.load_game(path)
        except Exception as exc:  # corrupt / incompatible file
            self.ui.toast(f"Load failed: {exc}")
            return
        self.fx = FX()
        self.ui.drag = None
        self.ui.toast(f"Loaded {path.split('/')[-1].split(chr(92))[-1]}")

    # ---- frame --------------------------------------------------------------------
    def step(self, raw_dt):
        """Advance simulation + effects by one frame (no input, no drawing)."""
        self.now = time.time()
        sim = self.sim
        remaining = raw_dt * sim.sim_speed
        while remaining > 1e-9:
            slice_dt = min(MAX_STEP, remaining)
            sim.update(slice_dt)
            remaining -= slice_dt
        self.fx.update(raw_dt, sim)
        for ev in sim.events:
            self.fx.on_event(ev)
            self.audio.on_event(ev, self.now)
        sim.events.clear()
        self.ui.update(raw_dt)

    def draw(self):
        self.ui.draw(self.screen, self.fx)

    def run(self):
        while self.running:
            raw_dt = min(0.1, self.clock.tick(FPS) / 1000.0)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                else:
                    self.ui.handle_event(event)
            self.step(raw_dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()


def main():
    ap = argparse.ArgumentParser(description="Metallic Village robot ecosystem")
    ap.add_argument("--seed", type=int, help="seed the random generator for a repeatable village")
    ap.add_argument("--load", nargs="?", const="latest", help="load a save file (or the newest one)")
    ap.add_argument("--no-sound", action="store_true")
    ap.add_argument("--difficulty", choices=["EASY", "NORMAL", "HARD"], default=None)
    ap.add_argument("--scenario", default="classic", help="classic, arena_mirror, ... or a path to a scenario JSON (see lab.py list)")
    a = ap.parse_args()
    path = None
    if a.load:
        path = persistence.latest_save() if a.load == "latest" else a.load
    Game(seed=a.seed, load_path=path, sound=not a.no_sound, difficulty=a.difficulty, scenario=a.scenario).run()


if __name__ == "__main__":
    main()
