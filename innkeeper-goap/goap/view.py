"""(Bonus) ASCII view of the inn, drawn with the `rich` library.

This file only DRAWS things. It never decides anything: every plan, check
and replan it shows comes from scenario.py / executor.py. You can delete
this file and the planner still works (the tests do not need rich).

How it works:
  * frames_for_scenario() / frames_for_midrun() are generators that yield
    (Frame, seconds_to_show) pairs, one per moment of the story.
  * render(frame) turns a Frame into a rich renderable (map + panels).
  * run_demo() plays the frames in the terminal with rich.live.Live.
  * tools/make_gifs.py uses the same frames to write the GIFs in media/.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Iterator

from rich.console import Group
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.text import Text

from .action import Action
from .disruptions import ALL_DISRUPTIONS, OCCUPY_STOVE, SPILL_ALE
from .domain import ACTIONS, GOAL, INITIAL_STATE, PROGRESS_FACTS, WORLD_FACTS
from .executor import Executor
from .scenario import run_scenario
from .state import WorldState

WIDTH, HEIGHT = 104, 29      # terminal size the view is designed for
MAP_W, MAP_H = 56, 13        # inner size of the map

# Where each station is drawn on the map (column, row), and where the innkeeper stands.
STATIONS: dict[str, tuple[int, int]] = {
    "pantry": (1, 1), "breadbox": (1, 4), "counter": (17, 1), "stove": (31, 1), "hearth": (17, 4),
    "dining": (44, 1), "well": (1, 9), "woodshed": (13, 9), "garden": (26, 9), "market": (42, 9),
}
# Where the innkeeper stands to use each station.
STAND: dict[str, tuple[int, int]] = {
    "pantry": (12, 2), "breadbox": (12, 5), "counter": (19, 3), "stove": (32, 3), "hearth": (19, 5),
    "dining": (45, 3), "well": (2, 8), "woodshed": (14, 8), "garden": (27, 8), "market": (43, 8),
}
CORRIDOR_ROW = 7

# Bonus mid-run story: spill ale after 2 actions, occupy the stove after 5.
MIDRUN_SCHEDULE = {2: [SPILL_ALE], 5: [OCCUPY_STOVE]}
HOME = (30, CORRIDOR_ROW)


def stand_spot(station: str) -> tuple[int, int]:
    return STAND[station]


def walk(a: tuple[int, int], b: tuple[int, int]) -> list[tuple[int, int]]:
    """Positions from a to b: to the corridor, along it, then to the target."""
    path, (x, y) = [], a
    while y != CORRIDOR_ROW:
        y += 1 if CORRIDOR_ROW > y else -1
        path.append((x, y))
    while x != b[0]:
        step = 2 if abs(b[0] - x) > 1 else 1     # 2 columns per frame, 1 for the last column
        x += step if b[0] > x else -step
        path.append((x, y))
    while y != b[1]:
        y += 1 if b[1] > y else -1
        path.append((x, y))
    return path


# ---------------------------------------------------------------------------
# frame model
# ---------------------------------------------------------------------------
@dataclass
class Frame:
    title: str
    phase: str
    state: WorldState
    plan_title: str
    plan_rows: list[tuple[str, str]]      # (action name, status) status: todo/now/done/ok/bad/skip/new
    log: list[tuple[str, str]]            # (text, style)
    pos: tuple[int, int]
    changed: set[str] = field(default_factory=set)
    banner: tuple[str, str] | None = None  # (text, style)


# ---------------------------------------------------------------------------
# drawing
# ---------------------------------------------------------------------------
class Canvas:
    def __init__(self, w: int, h: int):
        self.cells = [[(" ", "")] * w for _ in range(h)]

    def put(self, x: int, y: int, text: str, style: str = "") -> int:
        for i, ch in enumerate(text):
            if 0 <= y < len(self.cells) and 0 <= x + i < len(self.cells[0]):
                self.cells[y][x + i] = (ch, style)
        return x + len(text)

    def to_text(self) -> Text:
        out = Text()
        for r, row in enumerate(self.cells):
            for ch, style in row:
                out.append(ch, style)
            if r < len(self.cells) - 1:
                out.append("\n")
        return out


def _item(c: Canvas, x: int, y: int, name: str, present: bool) -> int:
    if present:
        return c.put(x, y, name + " ", "green")
    return c.put(x, y, "~" + name + "~ ", "bold red")


def draw_map(f: Frame) -> Text:
    s, c = f.state, Canvas(MAP_W, MAP_H)
    # zones
    c.put(0, 0, "PANTRY", "bold"); c.put(16, 0, "KITCHEN", "bold"); c.put(43, 0, "DINING HALL", "bold")
    c.put(0, CORRIDOR_ROW, "." * MAP_W, "grey35")
    for y in range(0, CORRIDOR_ROW):
        c.put(14, y, "|", "grey50"); c.put(41, y, "|", "grey50")

    def station(key: str, glyph: str, label: str, style: str = "cyan") -> None:
        x, y = STATIONS[key]
        c.put(x, y, f"[{glyph}]", "bold " + style)
        c.put(x + 4, y, label, style)

    # pantry
    station("pantry", "P", "pantry")
    x, y = STATIONS["pantry"]
    _item(c, x, y + 1, "flour", s.get("FlourInPantry"))
    nx = _item(c, x, y + 2, "veg", s.get("VegInPantry"))
    _item(c, nx, y + 2, "cheese", s.get("CheeseInPantry"))
    station("breadbox", "B", "breadbox")
    c.put(STATIONS["breadbox"][0], STATIONS["breadbox"][1] + 1, "loaf" if s.get("BreadInBreadbox") else "empty",
          "green" if s.get("BreadInBreadbox") else "grey50")
    # kitchen
    station("counter", "C", "counter")
    cx, cy = STATIONS["counter"]
    if s.get("DoughReady"):
        c.put(cx, cy + 1, "dough", "yellow")
    if s.get("ColdPlateReady"):
        c.put(cx + 6, cy + 1, "plate", "yellow")
    occupied = s.get("StoveOccupied")
    station("stove", "S", "stove", "bold red" if occupied else "cyan")
    sx, sy = STATIONS["stove"]
    c.put(sx, sy + 1, "OCCUPIED!" if occupied else "free", "bold white on red" if occupied else "green")
    lit = s.get("HearthLit")
    station("hearth", "H", "hearth", "bold yellow" if lit else "cyan")
    hx, hy = STATIONS["hearth"]
    c.put(hx + 11, hy, "~fire~" if lit else "cold", "bold yellow" if lit else "grey50")
    if s.get("BreadReady"):
        c.put(cx, cy + 4 + 1, "bread", "green")
    if s.get("StewReady"):
        c.put(cx + 6, cy + 4 + 1, "stew", "green")
    # dining
    station("dining", "T", "tables")
    dx, dy = STATIONS["dining"]
    c.put(dx, dy + 1, "clean" if s.get("TablesClean") else "DIRTY", "green" if s.get("TablesClean") else "bold red")
    if s.get("TableSet"):
        c.put(dx + 6, dy + 1, "set", "green")
    if s.get("SupperServed"):
        c.put(dx, dy + 4, "SUPPER!", "bold black on green")
    # yard
    station("well", "W", "well")
    wx, wy = STATIONS["well"]
    c.put(wx, wy + 1, "ok" if s.get("WellWorks") else "BROKEN", "green" if s.get("WellWorks") else "bold red")
    station("woodshed", "D", "wood")
    station("garden", "G", "garden")
    gx, gy = STATIONS["garden"]
    _item(c, gx, gy + 1, "veg", s.get("VegInGarden"))
    station("market", "M", "market")
    mx, my = STATIONS["market"]
    c.put(mx, my + 1, "open" if s.get("MarketOpen") else "closed", "green" if s.get("MarketOpen") else "bold red")
    # what the innkeeper is carrying
    held = [f[3:].lower() for f in ("HasFlour", "HasVeg", "HasCheese", "HasWater", "HasWood") if s.get(f)]
    x = c.put(0, MAP_H - 1, "innkeeper @ holds: ", "bold")
    x = c.put(x, MAP_H - 1, ", ".join(held) or "nothing", "yellow")
    c.put(x, MAP_H - 1, "   coin: " + ("yes" if s.get("HasCoin") else "NO"), "yellow" if s.get("HasCoin") else "bold red")
    # innkeeper
    px, py = f.pos
    c.put(px, py, "@", "bold black on bright_yellow")
    return c.to_text()


STATUS_STYLE = {
    "todo": ("  ", ""), "now": ("> ", "bold black on bright_cyan"), "done": ("v ", "green"),
    "ok": ("v ", "green"), "bad": ("X ", "bold white on red"), "skip": ("  ", "grey50"),
    "new": ("+ ", "bold magenta"), "checking": ("? ", "bold yellow"),
}


def draw_plan(f: Frame) -> Text:
    t = Text()
    for i, (name, status) in enumerate(f.plan_rows, start=1):
        mark, style = STATUS_STYLE[status]
        t.append(f"{mark}{i:>2}. {name}", style)
        t.append("\n")
    return t


def draw_facts(f: Frame) -> Text:
    t = Text()
    for group in (WORLD_FACTS, PROGRESS_FACTS):
        for fact in group:
            on = f.state.get(fact)
            if group is PROGRESS_FACTS and not on and fact not in f.changed:
                continue
            style = ("bold black on yellow" if fact in f.changed else ("green" if on else "red"))
            t.append(("+" if on else "-") + fact, style)
            t.append("  ")
        t.append("\n")
    return t


def render(f: Frame):
    layout = Layout()
    layout.split_column(Layout(name="head", size=3), Layout(name="body", size=MAP_H + 3), Layout(name="foot"))
    layout["body"].split_row(Layout(name="map", size=MAP_W + 4), Layout(name="plan"))
    layout["foot"].split_row(Layout(name="facts", size=MAP_W + 4), Layout(name="log"))
    head = Text.assemble(("INNKEEPER GOAP  ", "bold bright_cyan"), (f.title, "bold"), ("   |   ", "grey50"),
                         (f.phase, "bold yellow"))
    layout["head"].update(Panel(head, border_style="bright_cyan"))
    map_body = draw_map(f)
    if f.banner:
        map_body = Group(map_body, Text(f.banner[0], f.banner[1], justify="center"))
    layout["map"].update(Panel(map_body, title="the inn", border_style="cyan"))
    layout["plan"].update(Panel(draw_plan(f), title=f.plan_title, border_style="magenta"))
    layout["facts"].update(Panel(draw_facts(f), title="world state (true +, false -)", border_style="green"))
    log = Text()
    for text, style in f.log[-8:]:
        log.append(text + "\n", style)
    layout["log"].update(Panel(log, title="log", border_style="yellow"))
    return layout


# ---------------------------------------------------------------------------
# stories
# ---------------------------------------------------------------------------
def _walk_and_do(frame_base: dict, state: WorldState, pos, action: Action, rows, log, step_delay):
    """Yield frames for walking to an action's station and doing it. Returns (new_state, new_pos)."""
    target = stand_spot(action.station)
    for p in walk(pos, target):
        yield Frame(pos=p, state=state, plan_rows=rows, log=log, **frame_base), step_delay
    new_state = action.apply(state)
    changed = set(state.diff(new_state))
    log.append((f"did {action.name} (cost {action.cost})", ""))
    yield Frame(pos=target, state=new_state, plan_rows=rows, log=log, changed=changed, **frame_base), 0.8
    return new_state, target


def frames_for_scenario(key: str, step_delay: float = 0.06) -> Iterator[tuple[Frame, float]]:
    """Plan -> player disrupts (before planning) -> find first invalidated -> replan -> execute."""
    d = ALL_DISRUPTIONS[key]
    r = run_scenario(d, INITIAL_STATE, GOAL, ACTIONS)
    orig, new = r.original.plan or [], r.replacement.plan or []
    title = d.title
    log: list[tuple[str, str]] = []

    def F(phase, state, plan_title, rows, pos=HOME, changed=None, banner=None):
        return Frame(title, phase, state, plan_title, list(rows), list(log), pos, changed or set(), banner)

    # 1. original plan
    log.append((f"A* plan from normal state: cost {r.original.cost}", "magenta"))
    rows = [(a.name, "todo") for a in orig]
    yield F("1. plan from the normal state", r.start, f"ORIGINAL plan (cost {r.original.cost})", rows), 2.5

    # 2. disruption
    log.append((f"PLAYER: {d.title.removeprefix('Player ')}", "bold yellow"))
    log.append((f"  facts: {d.describe_changes()}", "yellow"))
    yield F("2. the player disrupts the inn", r.disrupted, f"ORIGINAL plan (cost {r.original.cost})", rows,
            changed=set(d.changes)), 3.0

    # 3. replay original plan on the disrupted state
    fi = r.first_invalidated
    for step in r.original_on_disrupted.steps:
        rows[step.index - 1] = (step.action.name, "checking")
        yield F("3. re-check the old plan", r.disrupted, "checking ORIGINAL plan...", rows), 0.25
        rows[step.index - 1] = (step.action.name, "ok" if step.ok else "bad")
    if fi:
        for i in range(fi.index, len(rows)):
            rows[i] = (rows[i][0], "skip")
        needs = ", ".join(f"{k}={v}" for k, v in fi.failed.items())
        log.append((f"FIRST INVALIDATED: {fi.action.name}", "bold red"))
        log.append((f"  needs {needs}", "red"))
        yield F("3. first invalidated action found", r.disrupted, "ORIGINAL plan is broken", rows,
                banner=(f" X step {fi.index} {fi.action.name} needs {needs} ", "bold white on red")), 3.5
    else:
        log.append(("No action invalidated: the old plan still works", "green"))
        yield F("3. old plan still works", r.disrupted, "ORIGINAL plan still valid", rows), 2.5

    # 4. replan
    if not new:
        log.append(("NO PLAN EXISTS: every reachable state was searched", "bold red"))
        yield F("4. replan", r.disrupted, "no plan", [], banner=(" NO PLAN EXISTS ", "bold white on red")), 4.0
        return
    log.append((f"A* replan from new state: cost {r.replacement.cost}", "magenta"))
    orig_names = {a.name for a in orig}
    rows = [(a.name, "new" if a.name not in orig_names else "todo") for a in new]
    yield F("4. replan from the disrupted state", r.disrupted, f"REPLACEMENT plan (cost {r.replacement.cost})",
            rows), 3.5

    # 5. execute replacement plan (each step's preconditions are checked by the validator data)
    state, pos = r.disrupted, HOME
    base = dict(title=title, phase="5. innkeeper follows the replacement plan",
                plan_title=f"REPLACEMENT plan (cost {r.replacement.cost})")
    for i, action in enumerate(new):
        rows[i] = (action.name, "now")
        state, pos = yield from _walk_and_do(base, state, pos, action, rows, log, step_delay)
        rows[i] = (action.name, "done")
    ok = r.replacement_valid
    log.append((f"Validator: plan {'VALID' if ok else 'INVALID'}, goal reached: {state.satisfies(GOAL)}",
                "bold green" if ok else "bold red"))
    banner = ((" SUPPER SERVED - replacement plan validated ", "bold black on green") if ok
              else (" REPLACEMENT PLAN FAILED VALIDATION ", "bold white on red"))
    yield F("done" if ok else "failed", state, f"REPLACEMENT plan (cost {r.replacement.cost})", rows, pos=pos,
            banner=banner), 5.0


def frames_for_midrun(step_delay: float = 0.06) -> Iterator[tuple[Frame, float]]:
    """Bonus: the player disrupts WHILE the innkeeper works (executor.py)."""
    schedule = MIDRUN_SCHEDULE
    ex = Executor(INITIAL_STATE, GOAL, ACTIONS)
    title = "Bonus: disruptions during execution"
    log: list[tuple[str, str]] = [(f"A* plan: cost {sum(a.cost for a in ex.plan)}", "magenta")]
    pos = HOME

    def rows_now(status_override=None):
        rows = [(a.name, "done" if i < ex.index else "todo") for i, a in enumerate(ex.plan)]
        if status_override:
            for i, st in status_override.items():
                rows[i] = (rows[i][0], st)
        return rows

    def F(phase, rows, changed=None, banner=None, plan_title=None):
        return Frame(title, phase, ex.state, plan_title or f"current plan (tick {ex.tick})", rows, list(log), pos,
                     changed or set(), banner)

    yield F("plan", rows_now()), 2.5
    while not ex.finished:
        for d in schedule.get(ex.tick, []):
            events = ex.disrupt(d)
            for e in events:
                style = {"disrupt": "bold yellow", "invalidated": "bold red", "replan": "magenta",
                         "check": "green", "no_plan": "bold red"}.get(e.kind, "")
                text = {"disrupt": f"PLAYER: {e.message.removeprefix('Player ')}",
                        "invalidated": f"FIRST INVALIDATED: {e.action.name if e.action else '?'}",
                        "replan": f"replanned: cost {sum(a.cost for a in e.plan)} from here"}.get(e.kind, e.message)
                log.append((text, style))
                if e.kind == "disrupt":
                    yield F("player disrupts mid-run", rows_now(), changed=set(e.changed)), 2.5
                elif e.kind == "invalidated" and e.old_plan is not None and e.invalid_index is not None:
                    rows = [(a.name, "done" if i < e.next_index else "todo") for i, a in enumerate(e.old_plan)]
                    rows[e.invalid_index] = (rows[e.invalid_index][0], "bad")
                    yield Frame(title, "first invalidated action", ex.state, "OLD plan is broken", rows, list(log),
                                pos, set(), (f" X {e.action.name} would fail ", "bold white on red")), 3.0
                elif e.kind == "replan":
                    yield F("replanned from the current state", rows_now(), plan_title="NEW plan"), 3.0
        if ex.finished:
            break
        action = ex.plan[ex.index]
        rows = rows_now({ex.index: "now"})
        target = stand_spot(action.station)
        for p in walk(pos, target):
            pos = p
            yield F("executing", rows), step_delay
        before = ex.state
        for e in ex.step():
            text = f"did {e.action.name}" if e.kind == "step" else e.message
            log.append((text, "bold green" if e.kind == "done" else ""))
        pos = target
        yield F("executing", rows_now(), changed=set(before.diff(ex.state))), 0.8
    served = ex.state.satisfies(GOAL)
    banner = ((" SUPPER SERVED despite two mid-run disruptions ", "bold black on green") if served
              else (" NO PLAN: the innkeeper gave up ", "bold white on red"))
    yield F("done" if served else "gave up", rows_now(), banner=banner), 5.0


def frames_for(key: str, step_delay: float = 0.06) -> Iterator[tuple[Frame, float]]:
    return frames_for_midrun(step_delay) if key == "midrun" else frames_for_scenario(key, step_delay)


# ---------------------------------------------------------------------------
# terminal playback
# ---------------------------------------------------------------------------
def run_demo(key: str, speed: float = 1.0) -> int:
    from rich.console import Console

    if key != "midrun" and key not in ALL_DISRUPTIONS:
        print(f"unknown scenario {key!r}; choose one of: midrun, " + ", ".join(ALL_DISRUPTIONS))
        return 1
    console = Console(width=WIDTH, height=HEIGHT)
    with Live(console=console, screen=False, auto_refresh=False, transient=False) as live:
        for frame, seconds in frames_for(key):
            live.update(render(frame), refresh=True)
            time.sleep(seconds / max(speed, 0.01))
    return 0
