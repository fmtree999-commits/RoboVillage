"""Save / load whole robot societies as JSON."""
import glob
import json
import os
import time

from world import Simulation

SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "saves")


def save_game(sim, directory=SAVE_DIR, name=None):
    os.makedirs(directory, exist_ok=True)
    name = name or time.strftime("village_%Y%m%d_%H%M%S.json")
    path = os.path.join(directory, name)
    with open(path, "w") as f:
        json.dump(sim.to_dict(), f, separators=(",", ":"))
    return path


def load_game(path):
    with open(path) as f:
        return Simulation.from_dict(json.load(f))


def latest_save(directory=SAVE_DIR):
    files = glob.glob(os.path.join(directory, "*.json"))
    return max(files, key=os.path.getmtime) if files else None
