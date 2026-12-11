"""Stress test: does the planner cope with disruptions NOBODY anticipated?

Suite A, EXHAUSTIVE (disruption before planning, like the assignment):
    every combination of 1, 2 or 3 flipped world facts (11 + 55 + 165 = 231
    cases) goes through the same pipeline as the hand-picked scenarios.
    Checks for every case:
      * if A* finds a plan, the validator must confirm it reaches the goal,
      * its cost must equal the cheapest cost found by an independent
        Dijkstra search (oracles.py), so it is the CHEAPEST plan,
      * if A* says "no plan", the independent Dijkstra must also find none.

Suite B, RANDOM MID-RUN (default 200 runs, fixed seed):
    1 or 2 random disruptions (each flips 1 to 3 world facts) hit the
    innkeeper at random moments WHILE it executes (executor.py). Checks:
      * an independent re-simulation of everything that happened (every
        action the innkeeper actually performed, with the disruptions at the
        same moments) must show each action's preconditions held,
      * the run must end with supper served, OR the executor said "no plan"
        and the independent BFS oracle agrees the goal is unreachable.

Nothing in here knows which facts matter or what the backups are.
"""

from __future__ import annotations

import csv
import itertools
import random
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

from .action import Action, plan_names
from .disruptions import Disruption
from .executor import Executor
from .oracles import cheapest_cost_dijkstra, goal_reachable_bfs
from .scenario import run_scenario
from .state import WorldState


def _label(changes: Mapping[str, bool]) -> str:
    return ", ".join(f"{fact}={value}" for fact, value in changes.items())


# ---------------------------------------------------------------------------
# Suite A: exhaustive, disruption before planning
# ---------------------------------------------------------------------------
@dataclass
class BeforeCase:
    run: int
    changes: dict[str, bool]
    outcome: str                    # "replanned", "original_ok" or "no_plan"
    first_invalidated: str          # action name or "-"
    original_plan: list[str]
    original_cost: int
    plan: list[str]                 # replacement plan ([] if none)
    new_cost: int | None
    valid: bool | None              # validator agrees (None = no plan to check)
    cheapest: bool | None           # independent Dijkstra agrees on cost (None = no plan)
    no_plan_confirmed: bool | None  # independent Dijkstra also finds no plan (None = a plan exists)

    @property
    def correct(self) -> bool:
        if self.outcome == "no_plan":
            return bool(self.no_plan_confirmed)
        return bool(self.valid and self.cheapest)


def run_exhaustive(start: WorldState, goal: Mapping[str, bool], actions: Sequence[Action],
                   world_facts: Sequence[str], max_flips: int = 3) -> list[BeforeCase]:
    cases: list[BeforeCase] = []
    run = 0
    for k in range(1, max_flips + 1):
        for combo in itertools.combinations(sorted(world_facts), k):
            run += 1
            changes = {fact: not start.get(fact) for fact in combo}
            r = run_scenario(Disruption("combo", _label(changes), "", changes), start, goal, actions)
            found = r.replacement.plan is not None
            fi = r.first_invalidated
            cases.append(BeforeCase(
                run=run, changes=changes,
                outcome="no_plan" if not found else ("original_ok" if r.original_still_works else "replanned"),
                first_invalidated=fi.action.name if fi else "-",
                original_plan=plan_names(r.original.plan or []), original_cost=r.original.cost or 0,
                plan=plan_names(r.replacement.plan) if found else [], new_cost=r.replacement.cost,
                valid=r.replacement_valid if found else None,
                cheapest=r.replacement_optimal if found else None,
                no_plan_confirmed=None if found else (r.reference_cost is None and r.replacement.exhausted),
            ))
    return cases


# ---------------------------------------------------------------------------
# Suite B: random disruptions during execution
# ---------------------------------------------------------------------------
@dataclass
class MidRunCase:
    run: int
    schedule: dict[int, list[dict[str, bool]]]   # after how many actions -> fact changes
    fired: int                                   # disruptions that happened before the run ended
    replans: int
    invalidated: list[str]                       # first invalidated action of each replan
    performed: list[str]                         # actions the innkeeper actually did
    outcome: str                                 # "served" or "no_plan"
    replay_ok: bool                              # independent re-simulation agrees
    no_plan_confirmed: bool | None               # BFS oracle agrees (None = supper was served)

    @property
    def correct(self) -> bool:
        if self.outcome == "no_plan":
            return self.replay_ok and bool(self.no_plan_confirmed)
        return self.replay_ok


def _independent_replay(ex: Executor, start: WorldState, goal: Mapping[str, bool]) -> bool:
    """Re-run what happened using only WorldState: every action must have been legal."""
    state = start
    for ev in ex.events:
        if ev.kind == "disrupt":
            state = state.apply({fact: new for fact, (_, new) in ev.changed.items()})
        elif ev.kind == "step":
            if not state.satisfies(ev.action.preconditions):
                return False
            state = state.apply(ev.action.effects)
    if state != ex.state:
        return False
    return state.satisfies(goal) or ex.failed


def run_random_midrun(start: WorldState, goal: Mapping[str, bool], actions: Sequence[Action],
                      world_facts: Sequence[str], runs: int = 200, seed: int = 2026) -> list[MidRunCase]:
    rng = random.Random(seed)  # fixed seed: the same "random" runs every time, so results are reproducible
    cases: list[MidRunCase] = []
    facts = sorted(world_facts)
    for run in range(1, runs + 1):
        schedule: dict[int, list[Disruption]] = {}
        raw: dict[int, list[dict[str, bool]]] = {}
        for _ in range(rng.randint(1, 2)):
            tick = rng.randint(0, 8)
            chosen = rng.sample(facts, rng.randint(1, 3))
            changes = {f: not start.get(f) for f in sorted(chosen)}
            schedule.setdefault(tick, []).append(Disruption("random", _label(changes), "", changes))
            raw.setdefault(tick, []).append(changes)
        ex = Executor(start, goal, actions)
        events = ex.run(schedule)
        served = ex.state.satisfies(goal)
        cases.append(MidRunCase(
            run=run, schedule=dict(sorted(raw.items())),
            fired=sum(1 for e in events if e.kind == "disrupt"),
            replans=sum(1 for e in events if e.kind in ("replan", "no_plan")),
            invalidated=[e.action.name for e in events if e.kind == "invalidated" and e.action],
            performed=[a.name for a in ex.history],
            outcome="served" if served else "no_plan",
            replay_ok=_independent_replay(ex, start, goal),
            no_plan_confirmed=None if served else not goal_reachable_bfs(ex.state, goal, actions),
        ))
    return cases


# ---------------------------------------------------------------------------
# summaries
# ---------------------------------------------------------------------------
def exhaustive_summary(cases: Sequence[BeforeCase]) -> list[tuple[str, int]]:
    planned = [c for c in cases if c.outcome != "no_plan"]
    nop = [c for c in cases if c.outcome == "no_plan"]
    return [
        ("Cases (every combination of 1-3 flipped world facts)", len(cases)),
        ("Plan found", len(planned)),
        ("  original plan broke, replacement found", sum(c.outcome == "replanned" for c in cases)),
        ("  original plan still worked", sum(c.outcome == "original_ok" for c in cases)),
        ("Plans confirmed valid by the validator", sum(bool(c.valid) for c in planned)),
        ("Plans confirmed cheapest by independent Dijkstra", sum(bool(c.cheapest) for c in planned)),
        ("No plan possible", len(nop)),
        ("'No plan' confirmed by independent Dijkstra", sum(bool(c.no_plan_confirmed) for c in nop)),
        ("Replacement plans that switched to the cold-supper menu", sum("ServeColdSupper" in c.plan for c in planned)),
        ("ERRORS", sum(not c.correct for c in cases)),
    ]


def midrun_summary(cases: Sequence[MidRunCase]) -> list[tuple[str, int]]:
    nop = [c for c in cases if c.outcome == "no_plan"]
    return [
        ("Runs", len(cases)),
        ("Disruptions that hit during the run", sum(c.fired for c in cases)),
        ("Replans triggered", sum(c.replans for c in cases)),
        ("Supper served", sum(c.outcome == "served" for c in cases)),
        ("Gave up (no plan from the new state)", len(nop)),
        ("'No plan' confirmed by independent BFS", sum(bool(c.no_plan_confirmed) for c in nop)),
        ("Runs whose every action was legal (independent re-simulation)", sum(c.replay_ok for c in cases)),
        ("ERRORS", sum(not c.correct for c in cases)),
    ]


def _table(rows: list[tuple[str, int]]) -> list[str]:
    out = ["| Check | Count |", "|-------|------:|"]
    for name, value in rows:
        label = ("&nbsp;&nbsp;&nbsp;" + name.strip()) if name.startswith("  ") else name
        out.append(f"| {label} | {value} |")
    return out


def _ranked(counter: Counter) -> list[tuple[str, int]]:
    """Most common first; ties in name order so the file is the same every run."""
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))


def to_markdown(exhaustive: Sequence[BeforeCase], midrun: Sequence[MidRunCase], runs: int, seed: int) -> str:
    out = ["# Trace: disruption stress test", "",
           "> Generated by `python main.py`. None of these disruptions was anticipated: they are generated "
           "by flipping **world facts** (the 11 facts that describe the inn, e.g. `FlourInPantry`, "
           "`StoveOccupied`, `WellWorks`). Every answer is checked by code that shares nothing with the planner "
           "(`goap/oracles.py`).", ""]

    # --- A -------------------------------------------------------------------
    out += ["## A. Exhaustive: every 1, 2 and 3 fact disruption, applied before planning", ""]
    out += _table(exhaustive_summary(exhaustive)) + [""]
    first = Counter(c.first_invalidated for c in exhaustive if c.first_invalidated != "-")
    out += ["**First invalidated action** (how often each action was the first to break):", "",
            "| Action | Times |", "|--------|------:|"]
    out += [f"| `{name}` | {n} |" for name, n in _ranked(first)] + [""]
    used = Counter()
    for c in exhaustive:
        for name in set(c.plan) - set(c.original_plan):
            used[name] += 1
    out += ["**Actions the planner brought in that were not in the original plan** "
            "(number of replacement plans using each, found by the planner on its own):", "",
            "| Action | Plans |", "|--------|------:|"]
    out += [f"| `{name}` | {n} |" for name, n in _ranked(used)] + [""]
    nop = [c for c in exhaustive if c.outcome == "no_plan"]
    if nop:
        out += ["<details><summary>Cases where no plan is possible (click to expand)</summary>", "",
                "| Case | Fact changes |", "|-----:|--------------|"]
        out += [f"| {c.run} | `{_label(c.changes)}` |" for c in nop] + ["", "</details>", ""]
    out += ["<details><summary>Sample of 25 cases (all of them are in stress_test.csv)</summary>", "",
            "| Case | Fact changes | First invalidated | Cost before -> after | Replacement plan |",
            "|-----:|--------------|-------------------|---------------------|------------------|"]
    for c in exhaustive[::9][:25]:
        cost = f"{c.original_cost} -> {c.new_cost if c.new_cost is not None else 'no plan'}"
        out.append(f"| {c.run} | `{_label(c.changes)}` | `{c.first_invalidated}` | {cost} | "
                   f"{' > '.join(c.plan) or '-'} |")
    out += ["", "</details>", ""]

    # --- B -------------------------------------------------------------------
    out += [f"## B. Random: {runs} runs with disruptions DURING execution (seed {seed})", "",
            "Each run schedules 1 or 2 disruptions (each flips 1 to 3 world facts) at random moments "
            "(after 0 to 8 actions). The innkeeper notices when the rest of its plan breaks and replans "
            "from wherever it is.", ""]
    out += _table(midrun_summary(midrun)) + [""]
    inval = Counter(n for c in midrun for n in c.invalidated)
    out += ["**First invalidated action at each replan:**", "", "| Action | Times |", "|--------|------:|"]
    out += [f"| `{name}` | {n} |" for name, n in _ranked(inval)] + [""]
    out += ["<details><summary>First 20 runs</summary>", "",
            "| Run | Disruptions (after N actions: changes) | Replans | Outcome | Actions performed |",
            "|----:|----------------------------------------|--------:|---------|-------------------|"]
    for c in midrun[:20]:
        sched = "; ".join(f"after {t}: `{_label(ch)}`" for t, chs in c.schedule.items() for ch in chs)
        out.append(f"| {c.run} | {sched} | {c.replans} | {c.outcome} | {' > '.join(c.performed)} |")
    out += ["", "</details>", ""]
    return "\n".join(out)


def write_csv(exhaustive: Sequence[BeforeCase], midrun: Sequence[MidRunCase], path: Path) -> None:
    na = lambda v: "n/a" if v is None else v  # noqa: E731
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["suite", "case", "fact_changes", "outcome", "first_invalidated", "original_cost", "new_cost",
                    "valid", "cheapest", "no_plan_confirmed", "plan_or_actions_performed"])
        for c in exhaustive:
            w.writerow(["exhaustive_before", c.run, _label(c.changes), c.outcome, c.first_invalidated,
                        c.original_cost, na(c.new_cost), na(c.valid), na(c.cheapest), na(c.no_plan_confirmed),
                        " > ".join(c.plan)])
        for c in midrun:
            sched = "; ".join(f"after {t}: {_label(ch)}" for t, chs in c.schedule.items() for ch in chs)
            w.writerow(["random_midrun", c.run, sched, c.outcome, " / ".join(c.invalidated) or "-", "n/a", "n/a",
                        c.replay_ok, "n/a", na(c.no_plan_confirmed), " > ".join(c.performed)])
