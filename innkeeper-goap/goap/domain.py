"""The innkeeper's world: facts, starting state, goal and actions.

This file is pure DATA. There is no planning logic here and, importantly,
no "if the flour is stolen then buy flour" rule anywhere. Backup routes
exist only because the action list contains more than one way to reach
each intermediate fact (two ways to get flour, two heat sources, two
menus). The planner discovers which route to use from the facts alone.

Fact naming
-----------
World facts   describe the inn itself (what is in the pantry, is the
              stove occupied). Disruptions change these.
Progress facts describe what the innkeeper has done or is holding
              (HasFlour, BreadReady). They start False.
"""

from __future__ import annotations

from .action import Action
from .state import WorldState

# ---------------------------------------------------------------------------
# Facts
# ---------------------------------------------------------------------------
WORLD_FACTS: dict[str, str] = {
    # fact name          : meaning
    "FlourInPantry":   "a sack of flour is in the pantry",
    "VegInPantry":     "vegetables are in the pantry",
    "CheeseInPantry":  "a wheel of cheese is in the pantry",
    "VegInGarden":     "vegetables can be picked in the garden",
    "WoodInShed":      "firewood is stacked in the woodshed",
    "WellWorks":       "the well can be used to draw water",
    "HasCoin":         "the innkeeper has coin to spend",  # kept here so the player can steal it
    "MarketOpen":      "the market stall is open",
    "TablesClean":     "the dining tables are clean",
    "StoveOccupied":   "someone else is using the stove",       # starts False
    "BreadInBreadbox": "yesterday's bread is in the breadbox",  # starts False
}

PROGRESS_FACTS: dict[str, str] = {
    "HasFlour":       "innkeeper is holding flour",
    "HasVeg":         "innkeeper is holding vegetables",
    "HasCheese":      "innkeeper is holding cheese",
    "HasWater":       "innkeeper is holding a bucket of water",
    "HasWood":        "innkeeper is holding firewood",
    "DoughReady":     "bread dough is kneaded",
    "BreadReady":     "bread is ready to serve",
    "StewReady":      "stew is cooked",
    "HearthLit":      "the hearth fire is lit",
    "ColdPlateReady": "a cold plate (cheese and vegetables) is assembled",
    "TableSet":       "the table is set for supper",
    "SupperServed":   "supper is on the table (THE GOAL)",
}

ALL_FACTS: dict[str, str] = {**WORLD_FACTS, **PROGRESS_FACTS}

# Everything in WORLD_FACTS is True at the start except these two.
_STARTS_FALSE = {"StoveOccupied", "BreadInBreadbox"}
INITIAL_STATE = WorldState.from_iterable(f for f in WORLD_FACTS if f not in _STARTS_FALSE)

GOAL: dict[str, bool] = {"SupperServed": True}

# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
# Costs are a mix of time and "badness". The cheap, normal route costs 13.
# Backups cost more, so the innkeeper only uses them when the normal route
# is blocked. Serving a cold supper costs 15 on its own because the guests
# expect a hot meal: it is the last resort.
ACTIONS: list[Action] = [
    # --- getting ingredients ---------------------------------------------
    Action("FetchFlour", {"FlourInPantry": True},
           {"HasFlour": True, "FlourInPantry": False}, cost=1, station="pantry",
           description="take the flour sack from the pantry"),
    Action("BuyFlour", {"HasCoin": True, "MarketOpen": True},
           {"HasFlour": True, "HasCoin": False}, cost=5, station="market",
           description="walk to the market and spend the coin on flour"),
    Action("FetchVeg", {"VegInPantry": True},
           {"HasVeg": True, "VegInPantry": False}, cost=1, station="pantry",
           description="take vegetables from the pantry"),
    Action("PickVeg", {"VegInGarden": True},
           {"HasVeg": True, "VegInGarden": False}, cost=3, station="garden",
           description="pick vegetables in the garden (slower)"),
    Action("FetchCheese", {"CheeseInPantry": True},
           {"HasCheese": True, "CheeseInPantry": False}, cost=1, station="pantry",
           description="take the cheese from the pantry"),
    Action("DrawWater", {"WellWorks": True},
           {"HasWater": True}, cost=1, station="well",
           description="fill a bucket at the well"),
    Action("FetchWood", {"WoodInShed": True},
           {"HasWood": True}, cost=1, station="woodshed",
           description="carry firewood from the woodshed"),

    # --- bread -------------------------------------------------------------
    Action("MakeDough", {"HasFlour": True, "HasWater": True},
           {"DoughReady": True, "HasFlour": False, "HasWater": False}, cost=2, station="counter",
           description="knead flour and water into dough"),
    Action("BakeBreadOnStove", {"DoughReady": True, "StoveOccupied": False},
           {"BreadReady": True, "DoughReady": False}, cost=2, station="stove",
           description="bake the dough in the stove oven"),
    Action("BakeBreadInHearth", {"DoughReady": True, "HearthLit": True},
           {"BreadReady": True, "DoughReady": False}, cost=3, station="hearth",
           description="bake the dough in the hearth (slower, uneven heat)"),
    Action("TakeBreadFromBox", {"BreadInBreadbox": True},
           {"BreadReady": True, "BreadInBreadbox": False}, cost=1, station="breadbox",
           description="use yesterday's bread from the breadbox"),

    # --- stew --------------------------------------------------------------
    Action("CookStewOnStove", {"HasVeg": True, "HasWater": True, "StoveOccupied": False},
           {"StewReady": True, "HasVeg": False, "HasWater": False}, cost=3, station="stove",
           description="cook vegetable stew on the stove"),
    Action("CookStewOnHearth", {"HasVeg": True, "HasWater": True, "HearthLit": True},
           {"StewReady": True, "HasVeg": False, "HasWater": False}, cost=4, station="hearth",
           description="cook the stew in a pot over the hearth (slower)"),
    Action("LightHearth", {"HasWood": True},
           {"HearthLit": True, "HasWood": False}, cost=2, station="hearth",
           description="build and light a fire in the hearth"),

    # --- cold fallback -----------------------------------------------------
    Action("AssembleColdPlate", {"HasCheese": True, "HasVeg": True},
           {"ColdPlateReady": True, "HasCheese": False, "HasVeg": False}, cost=1, station="counter",
           description="slice cheese and raw vegetables onto a plate"),

    # --- dining hall -------------------------------------------------------
    Action("CleanTables", {"TablesClean": False},
           {"TablesClean": True}, cost=2, station="dining",
           description="wipe down dirty tables"),
    Action("SetTable", {"TablesClean": True},
           {"TableSet": True}, cost=1, station="dining",
           description="lay out bowls, cups and cutlery"),
    Action("ServeHotSupper", {"BreadReady": True, "StewReady": True, "TableSet": True},
           {"SupperServed": True}, cost=1, station="dining",
           description="serve hot stew with fresh bread"),
    Action("ServeColdSupper", {"ColdPlateReady": True, "TableSet": True},
           {"SupperServed": True}, cost=15, station="dining",
           description="serve a cold plate (guests are disappointed: high cost)"),
]

ACTIONS_BY_NAME: dict[str, Action] = {a.name: a for a in ACTIONS}


def check_domain() -> list[str]:
    """Sanity checks on the data above. Returns a list of problems (empty = OK)."""
    problems: list[str] = []
    names = [a.name for a in ACTIONS]
    if len(names) != len(set(names)):
        problems.append("duplicate action names")
    for action in ACTIONS:
        for fact in list(action.preconditions) + list(action.effects):
            if fact not in ALL_FACTS:
                problems.append(f"{action.name} uses unknown fact {fact!r}")
        if not action.effects:
            problems.append(f"{action.name} has no effects")
    for fact in GOAL:
        if fact not in ALL_FACTS:
            problems.append(f"goal uses unknown fact {fact!r}")
    return problems
