"""One disruption scenario, end to end (this is what the assignment grades).

    1. plan from the normal start state            -> ORIGINAL plan ("before")
    2. apply the player's disruption to the state  -> DISRUPTED state
    3. replay the original plan on the disrupted state
         -> the first step that fails is the FIRST INVALIDATED ACTION
    4. plan again from the disrupted state         -> REPLACEMENT plan ("after")
    5. replay the replacement plan                 -> does it really reach the goal?
    6. cross-check with an independent Dijkstra    -> is it really the cheapest?

Notice that nothing here looks at WHICH disruption happened. The same six
steps run for every disruption, the two from the brief or any other.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from .action import Action
from .disruptions import Disruption
from .oracles import cheapest_cost_dijkstra
from .planner import PlanResult, plan
from .state import WorldState
from .validator import ReplayResult, StepRecord, replay


@dataclass
class ScenarioReport:
    disruption: Disruption
    goal: Mapping[str, bool]
    start: WorldState
    original: PlanResult
    original_check: ReplayResult          # original plan replayed on the normal start
    disrupted: WorldState
    original_on_disrupted: ReplayResult   # original plan replayed on the disrupted state
    replacement: PlanResult
    replacement_check: ReplayResult | None
    reference_cost: int | None            # independent Dijkstra's cheapest cost (None = unreachable)

    @property
    def first_invalidated(self) -> StepRecord | None:
        return self.original_on_disrupted.first_invalid

    @property
    def also_affected(self) -> list[tuple[int, str]]:
        """Later steps of the original plan that ALSO depend on a changed fact.

        The replay stops at the first broken step, so this lists the other
        steps (1-based index, name) whose preconditions mention a fact the
        disruption changed. Useful when a disruption hits two things at once.
        """
        changed = set(self.start.diff(self.disrupted))
        fi = self.first_invalidated
        first = fi.index if fi else 0
        return [(i, a.name) for i, a in enumerate(self.original.plan or [], start=1)
                if i > first and changed & set(a.preconditions)]

    @property
    def original_still_works(self) -> bool:
        return self.original_on_disrupted.valid

    @property
    def replacement_valid(self) -> bool:
        return self.replacement_check is not None and self.replacement_check.valid

    @property
    def replacement_optimal(self) -> bool:
        return self.replacement.cost == self.reference_cost


def run_scenario(
    disruption: Disruption,
    start: WorldState,
    goal: Mapping[str, bool],
    actions: Sequence[Action],
) -> ScenarioReport:
    # 1. the "before" plan
    original = plan(start, goal, actions)
    if original.plan is None:
        raise RuntimeError("no plan from the normal start state: the domain itself is broken")
    original_check = replay(original.plan, start, goal)

    # 2. the player acts (pure state change)
    disrupted = disruption.apply(start)

    # 3. which step of the old plan breaks first?
    original_on_disrupted = replay(original.plan, disrupted, goal)

    # 4. the "after" plan, found from scratch by the same planner
    replacement = plan(disrupted, goal, actions)

    # 5. prove it works by replaying it
    replacement_check = replay(replacement.plan, disrupted, goal) if replacement.plan is not None else None

    # 6. independent optimality reference (shares no code with the planner)
    reference_cost = cheapest_cost_dijkstra(disrupted, goal, actions)

    return ScenarioReport(disruption, goal, start, original, original_check, disrupted,
                          original_on_disrupted, replacement, replacement_check, reference_cost)
