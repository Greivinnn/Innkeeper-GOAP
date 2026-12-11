# Action and state model

> Generated from `goap/domain.py` by `python main.py`. This is the full model the planner sees.

## World state

The world state is the **set of facts that are true**. Anything not in the set is false.

### World facts (describe the inn; disruptions change these)

| Fact | True at start? | Meaning |
|------|:--------------:|---------|
| `FlourInPantry` | yes | a sack of flour is in the pantry |
| `VegInPantry` | yes | vegetables are in the pantry |
| `CheeseInPantry` | yes | a wheel of cheese is in the pantry |
| `VegInGarden` | yes | vegetables can be picked in the garden |
| `WoodInShed` | yes | firewood is stacked in the woodshed |
| `WellWorks` | yes | the well can be used to draw water |
| `HasCoin` | yes | the innkeeper has coin to spend |
| `MarketOpen` | yes | the market stall is open |
| `TablesClean` | yes | the dining tables are clean |
| `StoveOccupied` | no | someone else is using the stove |
| `BreadInBreadbox` | no | yesterday's bread is in the breadbox |

### Progress facts (what the innkeeper has done or holds; all start false)

| Fact | Meaning |
|------|---------|
| `HasFlour` | innkeeper is holding flour |
| `HasVeg` | innkeeper is holding vegetables |
| `HasCheese` | innkeeper is holding cheese |
| `HasWater` | innkeeper is holding a bucket of water |
| `HasWood` | innkeeper is holding firewood |
| `DoughReady` | bread dough is kneaded |
| `BreadReady` | bread is ready to serve |
| `StewReady` | stew is cooked |
| `HearthLit` | the hearth fire is lit |
| `ColdPlateReady` | a cold plate (cheese and vegetables) is assembled |
| `TableSet` | the table is set for supper |
| `SupperServed` | supper is on the table (THE GOAL) |

**Goal:** `SupperServed`

## Actions

`!Fact` means the fact must be (or becomes) **false**.

| Action | Preconditions | Effects | Cost | Where | What it means |
|--------|---------------|---------|-----:|-------|---------------|
| `FetchFlour` | FlourInPantry | HasFlour, !FlourInPantry | 1 | pantry | take the flour sack from the pantry |
| `BuyFlour` | HasCoin, MarketOpen | HasFlour, !HasCoin | 5 | market | walk to the market and spend the coin on flour |
| `FetchVeg` | VegInPantry | HasVeg, !VegInPantry | 1 | pantry | take vegetables from the pantry |
| `PickVeg` | VegInGarden | HasVeg, !VegInGarden | 3 | garden | pick vegetables in the garden (slower) |
| `FetchCheese` | CheeseInPantry | HasCheese, !CheeseInPantry | 1 | pantry | take the cheese from the pantry |
| `DrawWater` | WellWorks | HasWater | 1 | well | fill a bucket at the well |
| `FetchWood` | WoodInShed | HasWood | 1 | woodshed | carry firewood from the woodshed |
| `MakeDough` | HasFlour, HasWater | DoughReady, !HasFlour, !HasWater | 2 | counter | knead flour and water into dough |
| `BakeBreadOnStove` | DoughReady, !StoveOccupied | BreadReady, !DoughReady | 2 | stove | bake the dough in the stove oven |
| `BakeBreadInHearth` | DoughReady, HearthLit | BreadReady, !DoughReady | 3 | hearth | bake the dough in the hearth (slower, uneven heat) |
| `TakeBreadFromBox` | BreadInBreadbox | BreadReady, !BreadInBreadbox | 1 | breadbox | use yesterday's bread from the breadbox |
| `CookStewOnStove` | HasVeg, HasWater, !StoveOccupied | StewReady, !HasVeg, !HasWater | 3 | stove | cook vegetable stew on the stove |
| `CookStewOnHearth` | HasVeg, HasWater, HearthLit | StewReady, !HasVeg, !HasWater | 4 | hearth | cook the stew in a pot over the hearth (slower) |
| `LightHearth` | HasWood | HearthLit, !HasWood | 2 | hearth | build and light a fire in the hearth |
| `AssembleColdPlate` | HasCheese, HasVeg | ColdPlateReady, !HasCheese, !HasVeg | 1 | counter | slice cheese and raw vegetables onto a plate |
| `CleanTables` | !TablesClean | TablesClean | 2 | dining | wipe down dirty tables |
| `SetTable` | TablesClean | TableSet | 1 | dining | lay out bowls, cups and cutlery |
| `ServeHotSupper` | BreadReady, StewReady, TableSet | SupperServed | 1 | dining | serve hot stew with fresh bread |
| `ServeColdSupper` | ColdPlateReady, TableSet | SupperServed | 15 | dining | serve a cold plate (guests are disappointed: high cost) |

## Facts with more than one way to make them true

Computed from the action list above. These are the only reason backup routes exist: nothing tells the planner when to use which.

| Fact | Actions that make it true (cost) |
|------|-----------------------------------|
| `HasFlour` | `FetchFlour` (1), `BuyFlour` (5) |
| `HasVeg` | `FetchVeg` (1), `PickVeg` (3) |
| `BreadReady` | `BakeBreadOnStove` (2), `BakeBreadInHearth` (3), `TakeBreadFromBox` (1) |
| `StewReady` | `CookStewOnStove` (3), `CookStewOnHearth` (4) |
| `SupperServed` | `ServeHotSupper` (1), `ServeColdSupper` (15) |
