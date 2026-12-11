"""A* planner: finds the CHEAPEST sequence of actions that reaches the goal.

Think of it as pathfinding where
  * a "tile" is a whole WorldState (an imagined snapshot of the inn),
  * a "move" is an Action whose preconditions hold in that state,
  * moving costs action.cost,
  * the destination is any state that satisfies the goal.

A* always expands the state with the lowest  f = g + h  where
  g = cost of the actions taken so far (known exactly)
  h = heuristic: an optimistic guess of the cost still left

Our heuristic is "number of goal facts that are not true yet". It never
over-estimates (it is ADMISSIBLE) because every action costs at least 1
and no action in our domain makes two goal facts true at once. It is also
CONSISTENT (one action can lower h by at most its own cost), which is what
lets us close a state the first time we expand it and never reopen it.
Admissible + consistent = A* returns the cheapest plan. tests/ checks this
against an independent Dijkstra search (oracles.py).

Honest limitation: our goal is a single fact, so h is only ever 0 or 1 and
A* behaves almost like uniform-cost search (about 1100 states expanded
instead of 1500, out of ~5200 reachable). A stronger heuristic (e.g. a
"relaxed plan" estimate) would expand fewer states; the plans would be the
same. If you reuse plan() with a goal of several facts, check that no
action makes two goal facts true at once, or pass heuristic=zero_heuristic.

The planner knows NOTHING about flour, stoves or disruptions. It only sees
facts, preconditions, effects and costs. That is the whole point: when the
world changes, we just call plan() again from the new state.
"""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass, field
from typing import Callable, Mapping, Sequence

from .action import Action, plan_cost
from .state import WorldState

Heuristic = Callable[[WorldState, Mapping[str, bool]], int]


def unmet_goal_count(state: WorldState, goal: Mapping[str, bool]) -> int:
    """Default heuristic: how many goal facts are still wrong."""
    return len(state.unmet(goal))


def zero_heuristic(state: WorldState, goal: Mapping[str, bool]) -> int:
    """h = 0 turns A* into uniform-cost search (Dijkstra). Used as a reference."""
    return 0


@dataclass
class PlanResult:
    """What the planner returns."""

    plan: list[Action] | None          # None means "no plan exists"
    cost: int | None                   # total cost of the plan, None if no plan
    expanded: int                      # states taken off the open list and explored
    generated: int                     # successor states created
    exhausted: bool                    # True if the whole reachable space was searched
    notes: list[str] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return self.plan is not None


def plan(
    start: WorldState,
    goal: Mapping[str, bool],
    actions: Sequence[Action],
    heuristic: Heuristic = unmet_goal_count,
    max_expansions: int = 200_000,
) -> PlanResult:
    """Run A* from `start` until a state satisfies `goal`.

    Returns a PlanResult. If no plan exists, plan is None and exhausted is
    True, which PROVES no plan exists (every reachable state was explored).
    """
    counter = itertools.count()  # tie-breaker so the heap never compares states
    # Open list entries: (f, -g, tie_breaker, g, state)
    # heapq pops the SMALLEST tuple, comparing left to right:
    #   f first (cheapest estimate), then -g (on a tie, prefer the state that
    #   is further along, i.e. larger g), then insertion order. That keeps the
    #   search deterministic, so the same input always gives the same plan.
    # g is stored again un-negated just so we can read it back easily.
    open_heap: list[tuple[int, int, int, int, WorldState]] = []
    heapq.heappush(open_heap, (heuristic(start, goal), 0, next(counter), 0, start))

    best_g: dict[WorldState, int] = {start: 0}                       # cheapest cost found to each state
    came_from: dict[WorldState, tuple[WorldState, Action]] = {}      # how we got there
    closed: set[WorldState] = set()                                  # fully explored states
    expanded = generated = 0

    while open_heap:
        _f, _neg_g, _order, g, state = heapq.heappop(open_heap)
        if state in closed:
            continue  # stale entry: we already explored this state more cheaply
        closed.add(state)
        expanded += 1

        # Goal test happens when a state is EXPANDED (not when generated):
        # that is what makes the first goal we pop the cheapest one.
        if state.satisfies(goal):
            path = _reconstruct(came_from, state)
            return PlanResult(path, plan_cost(path), expanded, generated, exhausted=False)

        if expanded >= max_expansions:
            return PlanResult(None, None, expanded, generated, exhausted=False,
                              notes=[f"gave up after {max_expansions} expansions"])

        for action in actions:
            if not action.is_applicable(state):
                continue
            nxt = action.apply(state)
            if nxt == state:
                continue  # action changes nothing here (e.g. DrawWater while holding water)
            new_g = g + action.cost
            if new_g < best_g.get(nxt, float("inf")):
                best_g[nxt] = new_g
                came_from[nxt] = (state, action)
                heapq.heappush(open_heap, (new_g + heuristic(nxt, goal), -new_g, next(counter), new_g, nxt))
                generated += 1

    # Open list is empty: every reachable state was explored, none meets the goal.
    return PlanResult(None, None, expanded, generated, exhausted=True)


def _reconstruct(came_from: dict[WorldState, tuple[WorldState, Action]], end: WorldState) -> list[Action]:
    """Walk the came_from links back from the goal state to the start."""
    steps: list[Action] = []
    state = end
    while state in came_from:
        state, action = came_from[state]
        steps.append(action)
    steps.reverse()
    return steps


def uniform_cost_plan(start: WorldState, goal: Mapping[str, bool], actions: Sequence[Action]) -> PlanResult:
    """Same search with h = 0. Slower, but obviously optimal: used to double-check A*."""
    return plan(start, goal, actions, heuristic=zero_heuristic)
