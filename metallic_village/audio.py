"""Procedural 8-bit sound effects (no asset files). Fails silently on machines without audio."""
import math
import random
from array import array

import pygame

RATE = 22050

SOUND_FOR_EVENT = {"weld": "weld", "spark": "weld", "stun": "zap", "rescue": "rescue", "hit": "hit",
                   "overflow": "alarm", "mutation": "mutate", "scrap": "boom", "built": "built",
                   "fixed": "fixed", "blown": "blown", "promote": "promote", "mentor": "mentor", "audit": "mentor",
                   "explosion": "boom", "disaster": "alarm", "blackout": "down", "treaty": "built",
                   "stage": "alarm", "colony_lost": "down"}
VOLUME = {"weld": 0.12, "zap": 0.35, "rescue": 0.4, "hit": 0.35, "alarm": 0.35, "mutate": 0.35,
          "boom": 0.5, "down": 0.45, "built": 0.4, "fixed": 0.3, "blown": 0.35, "mentor": 0.18, "click": 0.3, "promote": 0.4}


def _wave(shape, phase):
    if shape == "square":
        return 1.0 if (phase % 1.0) < 0.5 else -1.0
    if shape == "tri":
        return 4 * abs((phase % 1.0) - 0.5) - 1
    return 0.0


def _tones(notes, shape="square", noise=0.0):
    """notes: [(freq_start, freq_end, seconds)] -> pygame Sound."""
    rng = random.Random(1234)
    samples = array("h")
    for f0, f1, dur in notes:
        n = int(RATE * dur)
        phase = 0.0
        for i in range(n):
            k = i / max(1, n - 1)
            f = f0 + (f1 - f0) * k
            phase += f / RATE
            v = _wave(shape, phase) * (1 - noise) + rng.uniform(-1, 1) * noise
            env = min(1.0, i / 120) * (1 - k) ** 0.7
            samples.append(int(v * env * 9000))
    return pygame.mixer.Sound(buffer=samples.tobytes())


class Audio:
    def __init__(self, enabled=True):
        self.enabled = False
        self.muted = not enabled
        self.sounds = {}
        self.last = {}
        try:
            pygame.mixer.init(frequency=RATE, size=-16, channels=1, buffer=512)
            self.sounds = {
                "weld": _tones([(1800, 900, 0.03)], noise=0.7),
                "zap": _tones([(1400, 200, 0.22)]),
                "rescue": _tones([(440, 440, 0.07), (554, 554, 0.07), (659, 659, 0.07), (880, 880, 0.16)]),
                "hit": _tones([(160, 50, 0.12)], noise=0.5),
                "alarm": _tones([(880, 880, 0.1), (660, 660, 0.1), (880, 880, 0.1), (660, 660, 0.1)]),
                "mutate": _tones([(330, 330, 0.06), (415, 415, 0.06), (523, 523, 0.06), (659, 659, 0.06), (831, 831, 0.1)], "tri"),
                "boom": _tones([(120, 30, 0.45)], noise=0.8),
                "built": _tones([(523, 523, 0.09), (659, 659, 0.09), (784, 784, 0.09), (1047, 1047, 0.2)], "tri"),
                "fixed": _tones([(784, 784, 0.07), (1047, 1047, 0.12)], "tri"),
                "blown": _tones([(900, 100, 0.2)], noise=0.6),
                "mentor": _tones([(660, 880, 0.12)], "tri"),
                "promote": _tones([(392, 392, 0.08), (523, 523, 0.08), (784, 784, 0.18)], "tri"),
                "down": _tones([(440, 110, 0.7)], "tri"),
                "click": _tones([(1200, 1200, 0.02)]),
            }
            self.enabled = True
        except Exception:
            self.enabled = False

    def play(self, name, now):
        if not self.enabled or self.muted:
            return
        snd = self.sounds.get(name)
        if snd and now - self.last.get(name, -9) > 0.12:
            self.last[name] = now
            snd.set_volume(VOLUME.get(name, 0.3))
            snd.play()

    def on_event(self, ev, now):
        name = SOUND_FOR_EVENT.get(ev["kind"])
        if name:
            self.play(name, now)

    def toggle(self):
        self.muted = not self.muted
        return self.muted
