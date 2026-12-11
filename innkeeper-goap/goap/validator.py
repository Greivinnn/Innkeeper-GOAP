"""Validator: replays a plan one step at a time and checks it really works.

The planner says "this plan reaches the goal". The validator does not take
its word for it. It starts from a given state and, for every step:

  1. checks the action's preconditions against the CURRENT simulated state,
  2. if they hold, applies the effects and moves on,
  3. if any fails, records WHICH action broke and WHICH facts were wrong,
     and stops (later steps cannot be trusted any more).

At the end it checks the goal. A plan is valid only if every step's
preconditions held AND the final state satisfies the goal.

The same replay answers the rubric question "which is the first action a
disruption invalidates?": replay the ORIGINAL plan from the DISRUPTED state
and see which step fails first.

The validator shares no code with the planner (apart from WorldState and
Action), so a bug in the planner cannot hide itself here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from .action import Action
from .state import WorldState


@dataclass
class StepRecord:
    index: int                      # 1-based step number
    action: Action
    state_before: WorldState
    ok: bool                        # did all preconditions hold?
    failed: dict[str, bool]         # broken preconditions: {fact: value_that_was_needed}
    state_after: WorldState | None  # None if the step could not run


@dataclass
class ReplayResult:
    start: WorldState
    steps: list[StepRecord]
    final_state: WorldState
    all_steps_ok: bool
    goal_reached: bool
    goal_unmet: dict[str, bool]

    @property
    def valid(self) -> bool:
        return self.all_steps_ok and self.goal_reached

    @property
    def first_invalid(self) -> StepRecord | None:
        """The first step whose preconditions failed, or None if all ran."""
        for step in self.steps:
            if not step.ok:
                return step
        return None


def replay(plan: Sequence[Action], start: WorldState, goal: Mapping[str, bool]) -> ReplayResult:
    """Simulate `plan` from `start`, stopping at the first broken step."""
    state = start
    records: list[StepRecord] = []
    all_ok = True
    for i, action in enumerate(plan, start=1):
        failed = action.failed_preconditions(state)
        if failed:
            records.append(StepRecord(i, action, state, ok=False, failed=failed, state_after=None))
            all_ok = False
            break
        after = action.apply(state)
        records.append(StepRecord(i, action, state, ok=True, failed={}, state_after=after))
        state = after
    unmet = state.unmet(goal)
    return ReplayResult(start, records, state, all_ok, goal_reached=not unmet, goal_unmet=unmet)


def is_valid(plan: Sequence[Action], start: WorldState, goal: Mapping[str, bool]) -> bool:
    return replay(plan, start, goal).valid
