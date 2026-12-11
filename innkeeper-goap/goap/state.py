"""World state: the world described as a set of facts.

A *fact* is a short name like "HasFlour" or "StoveOccupied".
The world state is simply the set of facts that are TRUE right now.
Any fact that is not in the set is FALSE (this is called the
"closed-world assumption").

Why a frozenset?
  * It is immutable, so the planner can never accidentally change a state
    it has already explored. Every action makes a NEW state.
  * It is hashable, so a state can be a dictionary key. A* uses that to
    remember the cheapest known cost to reach each state.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

# A condition or effect is written as {fact_name: required_or_new_value}.
# Example: {"HasFlour": True, "StoveOccupied": False}
Conditions = Mapping[str, bool]


@dataclass(frozen=True)
class WorldState:
    """An immutable snapshot of which facts are true."""

    facts: frozenset[str]

    # ----- construction ---------------------------------------------------
    @staticmethod
    def of(*true_facts: str) -> "WorldState":
        """WorldState.of("HasFlour", "HasCoin") -> state where only those are true."""
        return WorldState(frozenset(true_facts))

    @staticmethod
    def from_iterable(true_facts: Iterable[str]) -> "WorldState":
        return WorldState(frozenset(true_facts))

    # ----- reading --------------------------------------------------------
    def get(self, fact: str) -> bool:
        """True if the fact is in the set (closed-world: missing means False)."""
        return fact in self.facts

    def satisfies(self, conditions: Conditions) -> bool:
        """True if every condition matches, e.g. {"HasFlour": True, "StoveOccupied": False}."""
        return all(self.get(fact) == wanted for fact, wanted in conditions.items())

    def unmet(self, conditions: Conditions) -> dict[str, bool]:
        """The conditions that do NOT hold, as {fact: value_that_was_wanted}."""
        return {fact: wanted for fact, wanted in conditions.items() if self.get(fact) != wanted}

    # ----- writing (always returns a NEW state) ---------------------------
    def apply(self, effects: Conditions) -> "WorldState":
        """Return a new state with the effects applied. The old state is untouched."""
        add = {fact for fact, value in effects.items() if value}
        remove = {fact for fact, value in effects.items() if not value}
        return WorldState((self.facts - remove) | add)

    # ----- comparing / printing --------------------------------------------
    def diff(self, other: "WorldState") -> dict[str, tuple[bool, bool]]:
        """Facts whose value differs: {fact: (value_in_self, value_in_other)}."""
        changed = self.facts ^ other.facts  # symmetric difference
        return {fact: (self.get(fact), other.get(fact)) for fact in sorted(changed)}

    def sorted_facts(self) -> list[str]:
        return sorted(self.facts)

    def __str__(self) -> str:
        return "{" + ", ".join(self.sorted_facts()) + "}"


def format_conditions(conditions: Conditions) -> str:
    """{"HasFlour": True, "StoveOccupied": False} -> "HasFlour, !StoveOccupied"."""
    if not conditions:
        return "(none)"
    return ", ".join(fact if value else f"!{fact}" for fact, value in conditions.items())
