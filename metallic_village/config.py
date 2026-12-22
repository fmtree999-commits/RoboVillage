"""Shared constants, palette and rule tables for Metallic Village."""

GRID_SIZE = 30
TILE_SIZE = 24
MAP_PX = GRID_SIZE * TILE_SIZE  # 720
PANEL_W = 560
WIDTH = MAP_PX + PANEL_W        # 1120
HEIGHT = MAP_PX                 # 720
FPS = 30

BG_COLOR = (18, 20, 26)
PANEL_BG = (14, 16, 20)
TEXT_MAIN = (220, 228, 240)
TEXT_DIM = (130, 140, 160)

CLASS_COLORS = {
    "PIPE": (65, 145, 255),      # Blue
    "ELECTRIC": (250, 210, 50),  # Yellow
    "SPY": (50, 230, 220),       # Cyan
    "GOVERNOR": (190, 90, 255),  # Purple
    "WAR": (245, 65, 65),        # Red (Hammerstein)
    "BUILDER": (255, 150, 40),   # Orange (Recycler / Fabricator)
}
CLASS_PREFIX = {"PIPE": "PIPE", "ELECTRIC": "ELEC", "SPY": "SPY",
                "GOVERNOR": "GOV", "WAR": "WAR", "BUILDER": "BLD"}
BUILDABLE_CLASSES = ["PIPE", "ELECTRIC", "SPY", "GOVERNOR", "WAR"]

UNIVERSAL_RULES = {
    "movement": ["ANCHOR", "PATROL", "ROAMER"],
    "survival": ["SELFISH", "CALCULATED", "MARTYR"],
    "overflow": ["SHUTDOWN", "SABOTAGE", "BERSERK"],
}

CLASS_RULES = {
    "PIPE": {
        "method": ["OBEDIENT", "OPPORTUNIST", "VIGILANTE"],
        "style": ["PATCHER", "PERFECTIONIST", "OVERWELDER"],
    },
    "ELECTRIC": {
        "method": ["GRID_FIRST", "MEDIC_FIRST", "SELF_FIRST"],
        "style": ["CONSERVATIVE", "STANDARD", "OVERCLOCK"],
    },
    "SPY": {
        "method": ["BROADCASTER", "BUREAUCRAT", "CREDIT_SEEKER"],
        "style": ["CAUTIOUS", "NOSY", "ALARMIST"],
    },
    "GOVERNOR": {
        "method": ["MENTOR", "MICROMANAGER", "TYRANT"],
        "style": ["DELEGATOR", "HANDS_ON", "PURGER"],
    },
    "WAR": {
        "method": ["STRICT", "PEACEKEEPER", "JUDGE_DREDD"],
        "style": ["NON_LETHAL", "DISMANTLER", "ANNIHILATOR"],
    },
    "BUILDER": {
        "method": ["SALVAGER", "RECYCLER", "HOARDER"],
        "style": ["CAREFUL", "RUSHED", "EXPERIMENTAL"],
    },
}

FAULT_KINDS = {"PIPE": ("PIPE", "WATER"), "ELECTRIC": ("CABLE", "RELAY")}   # what each repair class fixes
ALL_FAULT_KINDS = ("PIPE", "WATER", "CABLE", "RELAY")

# ---- politics ---------------------------------------------------------------------------------
FACTION_NAMES = {"DIR": "DIRECTORATE", "COM": "COMMONS", "NEU": "INDEPENDENT"}
FACTION_COLORS = {"DIR": (255, 190, 60), "COM": (80, 230, 140), "NEU": (150, 155, 170)}

DIFFICULTY = {   # age: extra decay per minute of colony age; disaster: seconds between disasters
    "EASY":   {"age": 0.0,  "disaster": 330.0},
    "NORMAL": {"age": 0.03, "disaster": 170.0},
    "HARD":   {"age": 0.07, "disaster": 100.0},
}

HEALED = 99.0  # a pipe/cable at or above this health counts as fixed


def adjacent(ax, ay, bx, by):
    """Orthogonally adjacent or the same tile (robots can't reach through wall corners)."""
    return abs(ax - bx) + abs(ay - by) <= 1
