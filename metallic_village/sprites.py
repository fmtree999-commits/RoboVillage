import pygame

def make_pixel_sprite(grid_rows, palette, scale=1):
    h = len(grid_rows)
    w = len(grid_rows[0])
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for y, row in enumerate(grid_rows):
        for x, ch in enumerate(row):
            if ch in palette:
                surf.set_at((x, y), palette[ch])
    if scale != 1:
        surf = pygame.transform.scale(surf, (w * scale, h * scale))
    return surf

def build_sprite_library(tile_size=24):
    sprites = {}

    # --- SPACESHIP FLOOR & BULKHEAD TILES (12x12 scaled 2x -> 24x24) ---
    floor_art = [
        "............",
        ".r........r.",
        "............",
        "............",
        ".....++.....",
        "....+..+....",
        "....+..+....",
        ".....++.....",
        "............",
        "............",
        ".r........r.",
        "............",
    ]
    sprites["FLOOR"] = make_pixel_sprite(
        floor_art, {".": (28, 33, 42), "r": (45, 52, 66), "+": (34, 40, 50)}, 2
    )

    wall_art = [
        "bbbbbbbbbbbb",
        "bLLLLLLLLLLd",
        "bLrrrrrrrrLd",
        "bLrddddddLLd",
        "bLrdLLLLdLLd",
        "bLrdL..LdLLd",
        "bLrdL..LdLLd",
        "bLrdLLLLdLLd",
        "bLrddddddLLd",
        "bLrrrrrrrrLd",
        "bddddddddddd",
        "bbbbbbbbbbbb",
    ]
    sprites["WALL"] = make_pixel_sprite(
        wall_art,
        {"b": (20, 24, 30), "L": (95, 106, 126), "r": (72, 80, 98), "d": (50, 56, 70), ".": (38, 44, 56)},
        2,
    )

    # --- ROBOT SPRITES (12x12 scaled 2x -> 24x24) ---
    # 1. PIPE ROBOT (Chunky cylindrical Microtron-style droid with wrench claw)
    pipe_art = [
        "....bbbb....",
        "...bCCCCb...",
        "..bCWWWWCb..",
        "..bCbbbbCb..",
        ".bbCCCCCCbb.",
        "bCCbCCCCbCCb",
        "bCCbCCCCbCCb",
        ".bbCCCCCCbb.",
        "..bCbbbbCb..",
        "..bCb..bCb..",
        ".bbdb..bdbb.",
        "............",
    ]
    sprites["PIPE"] = make_pixel_sprite(
        pipe_art, {"b": (15, 20, 30), "C": (65, 145, 255), "W": (190, 230, 255), "d": (40, 90, 170)}, 2
    )

    # 2. ELECTRIC ROBOT (Antenna-topped multi-arm technician)
    elec_art = [
        ".....YY.....",
        ".....bb.....",
        "...bYYYYb...",
        "..bYWWWWYb..",
        ".bbYYYYYYbb.",
        "bYYbYYYYbYYb",
        "b..bYYYYb..b",
        "...bYYYYb...",
        "...bYbbYb...",
        "..bYb..bYb..",
        "..bbb..bbb..",
        "............",
    ]
    sprites["ELECTRIC"] = make_pixel_sprite(
        elec_art, {"b": (20, 20, 15), "Y": (250, 210, 50), "W": (255, 255, 210)}, 2
    )

    # 3. SPY DRONE (Domed Microtron scout on a single gyro-wheel)
    spy_art = [
        "............",
        "....bbbb....",
        "...bSSSSb...",
        "..bSRWWRSb..",
        "..bSSSSSSb..",
        "..bSSSSSSb..",
        "...bSSSSb...",
        "....bbbb....",
        "....bWWb....",
        "....bbbb....",
        "............",
        "............",
    ]
    sprites["SPY"] = make_pixel_sprite(
        spy_art, {"b": (15, 25, 28), "S": (50, 230, 220), "R": (255, 70, 90), "W": (220, 255, 255)}, 2
    )

    # 4. GOVERNOR (Tall sleek Biotron commander with twin crest fins)
    gov_art = [
        "..b......b..",
        "..bP....Pb..",
        "..bPPPPPPb..",
        "..bPWWWWPb..",
        "...bPPPPb...",
        ".bbbPPPPbbb.",
        "bPPbPPPPbPPb",
        "b..bPPPPb..b",
        "...bPPPPb...",
        "...bPbbPb...",
        "..bPb..bPb..",
        "............",
    ]
    sprites["GOVERNOR"] = make_pixel_sprite(
        gov_art, {"b": (20, 15, 28), "P": (190, 90, 255), "W": (245, 210, 255)}, 2
    )

    # 5. WAR ROBOT (Heavy armored Hammerstein / ABC Warrior unit)
    war_art = [
        "..bbbbbbbb..",
        ".bRRRRRRRRb.",
        ".bRbYYYYbRb.",
        "bbRRRRRRRRbb",
        "bRRbRRRRbRRb",
        "bRRbRRRRbRRb",
        "bRRbRRRRbRRb",
        "bbRRRRRRRRbb",
        ".bRRbbbbRRb.",
        "bRRRb..bRRRb",
        "bbbb....bbbb",
        "............",
    ]
    sprites["WAR"] = make_pixel_sprite(
        war_art, {"b": (25, 12, 12), "R": (235, 60, 60), "Y": (255, 230, 70)}, 2
    )

    # 6. BUILDER (Squat tracked fabricator with a welding crane arm)
    builder_art = [
        "..........bb",
        "....bbbb.bOb",
        "...bOOOObbOb",
        "..bOWWWWOOOb",
        "..bOOOOOObb.",
        ".bbOOOOOOb..",
        "bOObOOOObOOb",
        "bOObOOOObOOb",
        ".bbOOOOOObb.",
        "..bObbbbObb.",
        ".bbbb..bbbb.",
        "............",
    ]
    sprites["BUILDER"] = make_pixel_sprite(
        builder_art, {"b": (28, 18, 8), "O": (255, 150, 40), "W": (255, 240, 170)}, 2
    )

    return sprites
