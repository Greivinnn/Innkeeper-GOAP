"""Independent checkers ("oracles") used to double-check the planner.

These share NO code with planner.py. They use only WorldState.satisfies()
and WorldState.apply() (the plain dictionary versions, not the fast set
versions inside Action), and they are written as simply as possible.
If the planner had a bug, these would disagree with it.

  * goal_reachable_bfs: can the goal be reached at all? (ignores cost)
  * cheapest_cost_dijkstra: the true cheapest plan cost, or None.
"""

from __future__ import annotations

import heapq
from collections import deque
from typing import Mapping, Sequence

from .action import Action
from .state import WorldState


def _successors(state: WorldState, actions: Sequence[Action]):
    for action in actions:
        if state.satisfies(action.preconditions):
            yield action, state.apply(action.effects)


def goal_reachable_bfs(start: WorldState, goal: Mapping[str, bool], actions: Sequence[Action]) -> bool:
    """Breadth-first search over every reachable state."""
    seen = {start}
    queue = deque([start])
    while queue:
        state = queue.popleft()
        if state.satisfies(goal):
            return True
        for _, nxt in _successors(state, actions):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return False


def cheapest_cost_dijkstra(start: WorldState, goal: Mapping[str, bool], actions: Sequence[Action]) -> int | None:
    """Textbook Dijkstra: pop the cheapest state, relax its neighbours."""
    dist = {start: 0}
    heap = [(0, sorted(start.facts))]          # store sorted fact lists so the heap can compare entries
    while heap:
        cost, facts = heapq.heappop(heap)
        state = WorldState(frozenset(facts))
        if cost > dist[state]:
            continue
        if state.satisfies(goal):
            return cost
        for action, nxt in _successors(state, actions):
            new_cost = cost + action.cost
            if new_cost < dist.get(nxt, float("inf")):
                dist[nxt] = new_cost
                heapq.heappush(heap, (new_cost, sorted(nxt.facts)))
    return None
