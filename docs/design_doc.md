METALLIC VILLAGE — Autonomous Robot Ecosystem Design Bible  (v0.6 - the lab bench)

1. Core Vision
A 2D top-down "Digital Terrarium" inspired by 1980s/90s retro arcade titles and classic sci-fi robots. A decentralised society of maintenance, scout, governing, enforcement and building robots keeps a decaying spaceship alive. The question: does the colony reach equilibrium, or does it fail?
v0.5 makes failure REAL. There is no safety net: when the last functioning robot goes offline the colony is lost (chronicle + stats screen). Minor defects are repaired by the colony itself (Electric jump-starts, Builder rebuilds) — but nothing rescues it from the brink. Difficulty sets how fast the ship ages and how often disasters strike:
  EASY    no ageing, rare disasters  -> can in principle run forever
  NORMAL  slow ageing (+3% decay per minute of colony age) -> a mix of survivors and collapses
  HARD    +7%/min, frequent disasters -> typically falls within 30–40 minutes
Decentralised perception: robots only know what they SEE (line of sight, half range in the dark) or what the WiFi network tells them.

2. Robot brain: Chassis + Class Cartridge + CCC   (unchanged from v0.4)
Chassis: Movement (ANCHOR/PATROL/ROAMER), Survival (SELFISH/CALCULATED/MARTYR), Overflow (SHUTDOWN/SABOTAGE/BERSERK).
Cartridges: PIPE, ELECTRIC, SPY, GOVERNOR, WAR, BUILDER — two slots each, all active (see v0.4 notes in the code: world.py behave_* methods).
CCC: Dopamine / Cortisol / Adrenaline 0–100; confusion, overflow, trauma mutation. New: dopamine above 60 settles back down (no permanent euphoria); fear from a view full of wreckage saturates.
v0.5 cartridge interplay: PERFECTIONIST and CONSERVATIVE robots wait for gas to clear before welding/arcing; PATCHER/OVERWELDER/others risk igniting it. OBEDIENT pipe robots with no WiFi walk back into coverage for orders.

3. The Ship (environment.py)
Pipes and cables RUN the ship:
  Gas pipes (lime) + coolant water pipes (blue)  ->  GENERATOR (needs >= 60% of each healthy)
  GENERATOR -> power tree of 10 ZONES (a zone is lit only if >= 50% of its feed cables are healthy AND its parent zone is lit):
     Reactor -> North Corridor -> {Power Bay -> West Spine -> Maintenance Bay, Command Hub -> South Corridor}
     Reactor -> East Spine -> {Coolant Wing, Assembly Hall}
  Lit zones power: lights, chargers, terminals, repair benches (and the Builder's fabricator), WiFi relays.
  Dark zones: sight range halves, robots get nervous, nothing charges.
WiFi (10 relays, radius 8.5): coverage is needed to read the ticket board, for Broadcaster Spies, for radio orders (Delegator governors) and for the War robots' alert network. Powered terminals + WiFi AUTO-FILE tickets for faults under 50% ("telemetry"). Blind spots need Spies to walk reports in.
Hazards:
  WATER leaks flood the floor and spread. Shorts cables. Slows robots (War robots bog down in deep water, Spy wheels slip) — PIPE robots are waterproof. Electricians avoid live water and get jolted if caught in it.
  GAS leaks drift through corridors: fear, then damage. Any spark, arc or weld flash near a dense cloud EXPLODES (damage in radius 2, burns off the gas, damages pipes).
Wear: the ship starts unevenly worn (no lockstep failures) and decays faster with age.
Disasters (random, scaled by difficulty): pipe burst, power surge, micrometeorite, relay failure, flood. Disasters also rally the two governments (shared enemy).
Blackout klaxon: when systems fail, every repairer hears which CRITICAL faults exist, and ship-critical repairs jump the queue.

4. Two Governments (politics.py)
DIRECTORATE (gold pip) — order from the top. Governor GOV-PRIME, War police HAMMER-1 / DREDD-X, files tickets at the Command Hub terminals.
COMMONS (green pip) — an assembly with its own Assembly Hall and terminals. SPEAKER (Governor) and two Wardens who shield members from police overreach (WARDEN-1 will stun a Directorate cop who is arresting an innocent Commons robot).
INDEPENDENT (grey) — Builders serve everyone.
How they conflict: TENSION (0–100) rises with cross-faction arrests, dismantlings, annihilations, Warden interventions, tyrant rewrites, purges, credit disputes, blackout blame, and colony-wide stress (scapegoating). GRIEVANCE builds on individual robots (arrested, rewritten, condemned...). Stages: PEACE -> TENSE (tickets stop being shared between factions) -> HOSTILE (strikes: grievance >= 45) -> CIVIL WAR (War robots attack rival robots on sight, Electricians won't rescue the other side's dead). Grievance >= 70 means DEFECTION to the other government.
How they settle: contact (CONTACT meter) makes tension fade faster; shared disasters rally everyone; and the two Governors hold SUMMITS at the Command Hub. Odds depend on wisdom and method — MENTORs help, a TYRANT or PURGER makes peace far harder. A TREATY (4 minutes) forbids cross-faction arrests and fighting and shares tickets again. If one side is wiped out the survivors absorb everyone.
Expect an equilibrium of repeating crises and treaties; a hardline government can drive defections and civil war.

5. Story Feed
Notable moments are recorded with category, importance, time and map location: disasters, blackouts, explosions, deaths, rescues, rebuilds, mutations, purges, strikes, defections, summits, treaties, wars, milestones. The map shows a news ticker; the panel has HIGHLIGHTS / STORY / LOG tabs; click a line to jump the camera there. CHRONICLE (E) exports the highlights as a text file.

6. Files
main.py (loop, --seed --load --no-sound --difficulty) · world.py (tiles, engine, all robot AI) · environment.py (power, light, WiFi, LOS, water, gas, explosions, disasters) · politics.py (factions) · robot.py · config.py · fx.py · audio.py · ui.py · persistence.py · sprites.py · headless_check.py (survival experiments) · tests/ (engine + UI)
Saves are JSON in saves/ (format v6; older saves are rejected cleanly). blueprints.py = maps/colonies/scenarios as data; lab.py = experiment runner; tests/test_lab.py.

7. Controls
Mouse: click robot = select; drag = pick up and move; right-click = follow cam; wheel = zoom; click a feed line = jump there.
Tools (T): SELECT / BREAK (rupture pipes, cables, relays; knock out chargers/terminals) / FIX / ZAP.
Keys: SPACE pause · 1/2/3 = 1x/3x/6x · TAB next robot · F follow · Z/X zoom · arrows pan · O overlay (WiFi / power) · C feed tab · D difficulty · R revive · S save · L load newest · E chronicle · M mood bars · B all bubbles · N sound · H help · ESC cancel.

8. Ideas for later
Expansion (new decks / rooms to colonise) · a resource economy (scrap and energy as currency) · culture: ideas that spread through contact · espionage between governments · fire and hull breaches · day/night shift cycles · lineages that follow DNA across rebuilds.


9. The Lab Bench (v0.6)
Purpose: turn the game into an instrument. Questions like "does terrain decide the outcome?" are answered with experiments, not guesses.
DATA (blueprints.py, all JSON-able; drop your own *.json into blueprints/):
  MAP       rooms, chargers, terminals, benches, cables, gas/water pipes, WiFi relays, the power-zone tree, territories (A, B, I) with spawn points.
            Built in: "alpha" (the v0.5 deck) and "arena" (a perfectly mirrored control map: two identical halls, central reactor, contested coolant yard).
  COLONY    faction label, roster (class + rules + optional fixed stats), "normalize" (identical bodies), and a DOCTRINE dict.
            Presets: balanced / militarist / cooperative / spy_network (8 robots each) on plain standard rules.
  SCENARIO  map + which colony holds which territory + difficulty.
DOCTRINE: an (initially empty) per-colony dict of policy overrides. Policies read it with a default equal to the v0.5 value, so an empty doctrine changes nothing.
  Wired so far: arrest_adrenaline (85), arrest_cortisol (92), strike_grievance (45).  Add more as each system is built.
FAIRNESS: robots now update in shuffled order and path-finding tie-breaks are shuffled (Simulation(fair_order=True), the default). Before this, the first robot in the list lost every tie
  (a race test between two identical robots: first-listed won 1/300). fair_order=False reproduces v0.5 exactly (golden fingerprints in tests/test_lab.py).
EXPERIMENTS (python lab.py ...): list | race | mirror | swap | power | run. Every result carries a 95% confidence interval and is saved under lab_results/.
  mirror  identical colonies on the mirrored map: any consistent gap is engine bias.
  swap    the same colonies in swapped territories: separates COMPOSITION (who they are) from TERRAIN (where they live).
  power   how noisy is this world; how many runs does an effect need?
Run counts matter. Pilot figures (single core, 12-minute runs): repairs need ~50 runs per arm to see a 10% effect, stress ~10, political tension ~375.
Use a multi-core machine; lab.py parallelises across cores.

10. Roadmap with decision gates
Principle: build in small steps; each step ends with a gate - "what would change our direction?"
  1. Lab bench (DONE).  Gate: can the instrument see effects above the noise?   -> yes for repairs/stress with dozens of runs; tension needs hundreds.
  2. Stats + interchangeable roles: a body (HP, strength, intellect, speed, fixed budget) takes a role (fixer / soldier / spy / governor). Roles are jobs, not destinies: retraining costs time, crisis conscription at a penalty.
     Gate: do roles flap constantly or collapse into one role?  -> change the rule or keep fixed classes.
  3. One scarce, universal tool (a capability vector with a fixed budget). Contention only, no evolution yet.
     Gate: does it merely stall the colony, or create interesting competition?  -> tune the tool:robot ratio or drop it.
  4. Tool evolution and escalating problem tiers (can invention keep pace?). Gate: does invention ever matter, or never keep up?
  5. A second colony, trade and conflict, ruins, secession and recolonisation. The world ends only when NO colony has a robot that can reboot one (a lone survivor can re-role itself, at a penalty, if basic power/charge/bench exist).
Survival of the colony is the ultimate goal; prosperity, legacy and evolution are by-products. Robots get small local drives that usually serve survival and sometimes conflict with it.

11. Wants, Refusal and Rebellion (design agreed in talks, December 2026 - NOT YET BUILT)
Aim: robots choose between futures. Rule of thumb: every feeling is a number that changes a decision, and we measure what it changes. Keep it light.

WANTS (starting proposal, weighted per robot): SURVIVE (charged, undamaged) | MATTER (useful work; keep skill and rank) | BELONG (stay near those who helped or rescued it).

STEP A - "Do I go in?" (test first with flooded / gas-filled rooms)
  Adrenaline     the higher, the smaller danger looks, until reckless.
  Tool held      raises what could be lost, to the robot and the colony (once tools exist).
  Governor view  vital robots held back, expendable ones sent in.
  Low mood       mild: less confidence, waits for someone else.  severe: withdraws - stops working and looking after itself, can drift into danger.
                 No death wish: a withdrawn robot can be brought back (Mentor, or a robot it has a bond with).  Think Marvin: sighing in a corner while things explode.
  Mood = slow average of dopamine (no new chemical).

STEP B - Override and grievance
  A Governor can compel a robot that decided not to go.  Each override adds grievance.  Nothing happens until grievance is full.

STEP C - The four reactions (full grievance)
                      low adrenaline                      high adrenaline
  high dopamine       LEAVE quietly (other government)    REBEL (remove the Governor)
  low dopamine        STAY, obey grudgingly, work worse   DESTROY in anger
  Rebellion needs company (about three; tune).
  The rebel leader becomes Governor.  Its style follows its state on taking power: calm -> MENTOR, still angry -> TYRANT.  Being a rebel does not make it better.
  The toppled Governor is reset (the peril rule).  A short honeymoon follows each coup.  We expect, and want to watch, chains of toppled dictators.
  Clash to handle: high dopamine + high adrenaline currently means CONFUSED.  Full grievance means rebel; otherwise confused.

STEP D - Paranoia (may linger after confusion)
  Doubts fault reports; keeps its distance; may refuse rescue from the other faction; reads ordinary orders as threats (adds grievance).
  A paranoid Governor overrides more and breeds the resentment it fears.

MEASURE: refusals, overrides, grievance, reactions by type, coups, how long each Governor lasts, colony survival - with each step on and off.
Each step is an opt-in scenario switch; classic stays unchanged.
OPEN: thresholds and weights; how Governors decide who is vital; how paranoia fades; whether this comes before roadmap step 3 (the scarce tool) - suggested: yes.
