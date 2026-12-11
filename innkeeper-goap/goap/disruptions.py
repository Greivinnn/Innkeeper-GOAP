"""Disruptions: things the player does to the inn.

A disruption is NOTHING more than a set of fact changes, for example
"steal the flour" = {"FlourInPantry": False}. It is applied to a
WorldState like any other effect.

There is deliberately no field like "backup_plan" or "response" here, and
the planner never sees a disruption's name. The planner just gets a new
starting state and has to work out what to do. That is how we show the
backup routes are DISCOVERED, not hand-scripted.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Mapping, Sequence

from .state import WorldState


@dataclass(frozen=True, eq=False)
class Disruption:
    key: str                     # short id used on the command line
    title: str                   # human-readable name
    story: str                   # what the player does, in words
    changes: Mapping[str, bool]  # the ONLY thing that affects the simulation
    # Just a label for the trace files: True = one of the two disruptions the
    # assignment brief asks for. NO disruption has a scripted response.
    in_brief: bool = False

    def apply(self, state: WorldState) -> WorldState:
        return state.apply(self.changes)

    def describe_changes(self) -> str:
        """{"FlourInPantry": False} -> "FlourInPantry=False"."""
        return ", ".join(f"{fact}={value}" for fact, value in self.changes.items())


# --- the two disruptions the assignment asks for ---------------------------
STEAL_FLOUR = Disruption(
    "steal_flour", "Player steals the flour",
    "The player sneaks into the pantry and walks off with the flour sack.",
    {"FlourInPantry": False}, in_brief=True,
)

OCCUPY_STOVE = Disruption(
    "occupy_stove", "Player occupies the stove",
    "The player puts their own cauldron on the stove and refuses to move it.",
    {"StoveOccupied": True}, in_brief=True,
)

# --- unseen compound disruptions: combinations we never planned for ------
PANTRY_FLOOD = Disruption(
    "pantry_flood", "Pantry floods (unseen compound)",
    "A pipe bursts: the flour AND the vegetables in the pantry are ruined at the same time.",
    {"FlourInPantry": False, "VegInPantry": False},
)

FLOUR_AND_STOVE = Disruption(
    "flour_and_stove", "Flour stolen AND stove occupied (unseen compound)",
    "The player steals the flour and then also occupies the stove.",
    {"FlourInPantry": False, "StoveOccupied": True},
)

# --- extra single disruptions the player can use in interactive mode -------
STEAL_VEG = Disruption("steal_veg", "Player steals the vegetables",
                       "The player empties the vegetable basket.", {"VegInPantry": False})
STEAL_COIN = Disruption("steal_coin", "Player pickpockets the innkeeper",
                        "The player lifts the innkeeper's coin purse.", {"HasCoin": False})
SPILL_ALE = Disruption("spill_ale", "Player spills ale on the tables",
                       "The player knocks a jug of ale across every table.", {"TablesClean": False})
BREAK_WELL = Disruption("break_well", "Player breaks the well rope",
                        "The player cuts the well rope: no water can be drawn.", {"WellWorks": False})
GIFT_BREAD = Disruption("gift_bread", "Player leaves bread in the breadbox (helpful)",
                        "The player kindly leaves a fresh loaf in the breadbox.", {"BreadInBreadbox": True})

REQUIRED = [STEAL_FLOUR, OCCUPY_STOVE]
UNSEEN = [PANTRY_FLOOD, FLOUR_AND_STOVE]
EXTRA = [STEAL_VEG, STEAL_COIN, SPILL_ALE, BREAK_WELL, GIFT_BREAD]
ALL_DISRUPTIONS: dict[str, Disruption] = {d.key: d for d in REQUIRED + UNSEEN + EXTRA}


def random_disruption(rng: random.Random, start: WorldState, world_facts: Sequence[str],
                      min_flips: int = 1, max_flips: int = 3) -> Disruption:
    """Flip 1-3 randomly chosen world facts (True->False or False->True).

    Used by the stress test. Nobody anticipated any of these combinations.
    """
    k = rng.randint(min_flips, max_flips)
    chosen = rng.sample(list(world_facts), k)
    changes = {fact: not start.get(fact) for fact in sorted(chosen)}
    label = ", ".join(f"{fact}={value}" for fact, value in changes.items())
    return Disruption("random", f"Random: {label}", "Randomly generated disruption.", changes)
