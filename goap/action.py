"""Action: something the innkeeper can do.

Every action has
  * preconditions: facts that must hold BEFORE it can run
  * effects:       facts it sets to True or False AFTER it runs
  * cost:          how "expensive" it is (time, effort, money, guest mood)
  * station:       where in the inn it happens (only used by the ASCII view)

An action never mutates a state. apply() returns a brand-new WorldState,
which is what lets the planner explore "what if" futures safely.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .state import WorldState, format_conditions


# eq=False: we write our own __eq__/__hash__ below, because the default ones
# would try to hash the precondition/effect dicts (dicts are not hashable).
@dataclass(frozen=True, eq=False)
class Action:
    name: str
    preconditions: Mapping[str, bool]
    effects: Mapping[str, bool]
    cost: int
    station: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        if self.cost < 1:
            # A* relies on every step costing at least 1 (see planner.py).
            raise ValueError(f"{self.name}: cost must be >= 1, got {self.cost}")
        # These four attributes (_need_true, _need_false, _add, _remove) are not
        # dataclass fields; they are hidden helpers created here.
        # Speed-up: turn the dicts into four sets once, so checking and applying
        # an action is just a couple of set operations. (The planner calls these
        # thousands of times per search.) object.__setattr__ is needed because
        # the dataclass is frozen.
        object.__setattr__(self, "_need_true", frozenset(f for f, v in self.preconditions.items() if v))
        object.__setattr__(self, "_need_false", frozenset(f for f, v in self.preconditions.items() if not v))
        object.__setattr__(self, "_add", frozenset(f for f, v in self.effects.items() if v))
        object.__setattr__(self, "_remove", frozenset(f for f, v in self.effects.items() if not v))

    # Actions are identified by their (unique) name.
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Action) and other.name == self.name

    def __hash__(self) -> int:
        return hash(self.name)

    def is_applicable(self, state: WorldState) -> bool:
        """Can this action run in this state?

        Same answer as state.satisfies(self.preconditions), just faster:
        every "must be True" fact is in the set, and no "must be False" fact is.
        """
        return self._need_true <= state.facts and not (self._need_false & state.facts)

    def failed_preconditions(self, state: WorldState) -> dict[str, bool]:
        """Which preconditions are broken in this state: {fact: value_needed}."""
        return state.unmet(self.preconditions)

    def apply(self, state: WorldState) -> WorldState:
        """The state AFTER running this action (caller must check is_applicable first).

        Same as state.apply(self.effects): remove the False facts, add the True ones.
        """
        return WorldState((state.facts - self._remove) | self._add)

    def summary(self) -> str:
        return (
            f"{self.name:<18} cost {self.cost:>2} | pre: {format_conditions(self.preconditions)}"
            f" | effects: {format_conditions(self.effects)}"
        )


def plan_cost(plan: list[Action]) -> int:
    return sum(action.cost for action in plan)


def plan_names(plan: list[Action]) -> list[str]:
    return [action.name for action in plan]
