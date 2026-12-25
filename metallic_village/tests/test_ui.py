import os, sys, random, shutil
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pygame, main, persistence
from config import *
from blueprints import MAP_ALPHA as _M
ZONES = _M["zones"]

random.seed(9)
g = main.Game(sound=True, difficulty="EASY"); ui = g.ui; sim = g.sim
results = []
def ok(name, cond, extra=""):
    results.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))
def frame(n=1):
    for _ in range(n): g.step(1 / 30); g.draw()
def pos(tx, ty):
    sx, sy = ui.view.world_to_screen(tx * TILE_SIZE + 12, ty * TILE_SIZE + 12); return int(sx), int(sy)
def click(tx, ty, button=1): ui.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos(tx, ty), button=button))
def up(tx, ty): ui.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos(tx, ty), button=1))
def key(k, mod=0): ui.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod))
frame(5)

ok("window is wide enough for the new panel", g.screen.get_width() == WIDTH == 1280)
# tools
ui.tool = "BREAK"; click(22, 3); ok("BREAK ruptures a gas pipe", sim.grid[22][3].health <= 10)
click(3, 22); ok("BREAK ruptures a water pipe", sim.grid[3][22].health <= 10)
click(24, 12); ok("BREAK ruptures a WiFi relay", sim.grid[24][12].health <= 10)
click(27, 13); ok("BREAK knocks out the Commons terminal", sim.grid[27][13].disabled > 0)
ui.tool = "FIX"
for p in ((22, 3), (3, 22), (24, 12), (27, 13)): click(*p)
ok("FIX restores them", sim.grid[22][3].health == 100 and sim.grid[3][22].health == 100 and sim.grid[27][13].disabled == 0)
ui.tool = "ZAP"; r = sim.robots[3]; click(r.x, r.y); ok("ZAP stuns a robot", r.state == "STUNNED"); ui.tool = "SELECT"

# select + drag
r = [x for x in sim.robots if x.name == "ELEC-01"][0]; frame(2)
click(r.x, r.y); ok("click selects a robot", sim.selected_robot is r and ui.drag is r)
up(9, 4); ok("drag-and-drop moves it", (r.x, r.y) == (9, 4))
click(r.x, r.y); up(0, 0); ok("dropping into a wall is refused", (r.x, r.y) == (9, 4))
key(pygame.K_TAB); ok("TAB cycles", sim.selected_robot is not r)

# camera
sim.place_robot(r, 15, 14); r.state = "OFFLINE"; r.battery = 0; frame(1)
click(r.x, r.y, 3); ok("right-click follows", ui.view.follow and ui.view.zoom > 1)
frame(60); sx, sy = ui.view.world_to_screen(r.vx * 24 + 12, r.vy * 24 + 12)
ok("follow cam keeps the robot near the centre", abs(sx - 360) < 130 and abs(sy - 360) < 130, f"{sx:.0f},{sy:.0f}")
key(pygame.K_ESCAPE); ok("ESC stops following", not ui.view.follow)
for _ in range(3): ui.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-1, x=0))
ok("wheel zooms out", ui.view.zoom == 1.0)

# hotkeys
key(pygame.K_SPACE); ok("SPACE pauses", sim.paused); key(pygame.K_SPACE)
key(pygame.K_3); ok("3 = 6x", sim.sim_speed == 6); frame(40); key(pygame.K_1)
key(pygame.K_o); ok("O cycles overlay to WIFI", ui.overlay == "WIFI"); frame(2)
key(pygame.K_o); ok("...and POWER", ui.overlay == "POWER"); frame(2); key(pygame.K_o); ok("...and off", ui.overlay == "NONE")
key(pygame.K_c); ok("C cycles the feed tab", ui.feed_tab == 1); key(pygame.K_c); key(pygame.K_c); ok("...wraps round", ui.feed_tab == 0)
key(pygame.K_d); ok("D changes difficulty", sim.difficulty == "NORMAL"); key(pygame.K_d); key(pygame.K_d); ok("...cycles back to EASY", sim.difficulty == "EASY")

# robot list
def press(p): ui.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=p, button=1))
frame(1); name_btn = ui.buttons[-1][0]
press(name_btn.center); frame(1); ok("name button opens the robot list", ui.show_roster)
ok("list has a row per robot", ui.roster_rect.h >= 22 * len(sim.robots))
want = sorted(sim.robots, key=lambda o: (o.faction, o.id))[-1]
press(ui.buttons[len(sim.robots) - 1][0].center); ok("picking a row selects and closes", sim.selected_robot is want and not ui.show_roster)
frame(1); press(name_btn.center); frame(1); press(name_btn.center); ok("name button closes it again", not ui.show_roster)
press(name_btn.center); frame(1); key(pygame.K_ESCAPE); ok("ESC closes the list", not ui.show_roster)

# panel buttons (find by label geometry: the 5 rule buttons are 262 wide)
frame(1); rr = sim.selected_robot; before = dict(rr.uni_rules)
rect = next(rc for rc, cb in ui.buttons if rc.width == 262 and rc.y > 150)
ui.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=rect.center, button=1)); ok("panel rule button hot-swaps a rule", rr.uni_rules != before)
n_btn = len(ui.buttons); ok("panel has plenty of controls", n_btn >= 28, f"{n_btn} buttons")

# story feed + jump
sim.log("TEST: something notable happened", 3, "DISASTER", (22, 3)); frame(2)
ok("story hit-boxes exist for located entries", any(at == [22, 3] for _, at in ui.story_hits))
rect, at = next((rc, a) for rc, a in ui.story_hits if a == [22, 3])
ui.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=rect.center, button=1))
ok("clicking a story line jumps the camera there", ui.view.zoom > 1 and abs(ui.view.cx - (22 * 24 + 12)) < 1)

# rendering in awkward states shouldn't crash
sim.env.disaster(); sim.env.water[14][15] = 1.0; sim.env.gas[15][15] = 0.9; sim.pol.stage = "WAR"; sim.pol.tension = 90
frame(10); ok("renders a disaster / flood / gas / war scene", True)
for z in ZONES: sim.env.zone_ok[z] = False
frame(3); ok("renders a total blackout", True)

# save / load
shutil.rmtree(persistence.SAVE_DIR, ignore_errors=True)
t0, n0 = sim.time, len(sim.robots); key(pygame.K_s); ok("S saves", persistence.latest_save() is not None)
frame(60); key(pygame.K_l); ok("L restores the moment", abs(g.sim.time - t0) < 1e-6 and len(g.sim.robots) == n0)
key(pygame.K_e); ok("E exports a chronicle", any(f.startswith("chronicle_") for f in os.listdir(persistence.SAVE_DIR)))
shutil.rmtree(persistence.SAVE_DIR, ignore_errors=True)

# colony lost screen
sim = g.sim
for r in sim.robots: r.state = "OFFLINE"; r.battery = 0
for _ in range(60 * 8): g.step(1 / 30)
ok("colony-lost state reached", g.sim.ended is not None); g.draw(); pygame.image.save(g.screen, "end_screen.png"); ok("end screen renders", True)
g.new(); ok("NEW starts a fresh colony on the same difficulty", g.sim.ended is None and g.sim.difficulty == "EASY" and g.sim.time == 0)

# roles on screen
import main as M
import pygame
g2 = M.Game(seed=3, scenario="classic_mobile", sound=False)
rb = next(o for o in g2.sim.robots if o.rclass == "SPY")
g2.sim.selected_robot = rb
g2.sim.roles.begin_training(rb, "GOVERNOR", "promoted")
for _ in range(10):
    g2.step(1 / 30)
g2.ui.draw(g2.screen, g2.fx)
ok("trainee shows the training emote", g2.ui.robot_emote(rb)[0] == "^^")
ok("promote event has a sound", "promote" in __import__("audio").SOUND_FOR_EVENT)
pygame.image.save(g2.screen, "/tmp/roles.png")

print(f"\n{sum(results)}/{len(results)} passed"); sys.exit(0 if all(results) else 1)
