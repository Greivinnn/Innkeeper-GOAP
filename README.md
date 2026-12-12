# Innkeeper GOAP: an NPC that replans its day

VGP338 final project #22, "Build an NPC That Can Replan Its Day".

An innkeeper has one goal, **serve supper**. Its actions are defined only by preconditions, effects and a cost. An A* planner searches for the cheapest sequence of actions that reaches the goal. The player can disrupt the world (steal the flour, occupy the stove, and more), and the innkeeper finds another route. **No backup route is scripted anywhere.** The planner only sees the action list, so every replacement plan in this repo was discovered by search.

![Stove occupied: the innkeeper switches to the hearth](media/demo_occupy_stove.gif)

**Why it matters for games:** this is Goal-Oriented Action Planning (GOAP), the technique F.E.A.R. made famous for enemy AI. Designers add actions instead of scripting every situation, and the NPC works out new behaviour on its own when the player changes the world.

## Quick start

Needs Python 3.10 or newer (written for 3.14 on Windows). The core uses only the standard library.

```
python main.py
```

That runs everything, prints the results in color and rewrites every file in `traces/` plus `ACTIONS.md`. It ends with `ALL CHECKS PASSED`.

Optional extras, for the animated view and for re-rendering the GIFs:

```
python -m pip install -r requirements.txt
```

| Command | What it does |
|---------|--------------|
| `python main.py` | Run everything and write the traces (same as `python main.py all`) |
| `python main.py scenario steal_flour` | Run one disruption (`occupy_stove`, `pantry_flood`, `flour_and_stove`, `steal_veg`, `steal_coin`, `spill_ale`, `break_well`, `gift_bread`) |
| `python main.py stress --runs 500 --seed 7` | Run only the stress test |
| `python main.py play` | Interactive: you pick the disruptions, the innkeeper replans |
| `python main.py demo occupy_stove` | Animated ASCII view (needs `rich`, terminal at least 104x29). `demo midrun` shows disruptions during execution |
| `python main.py actions` | Print the action definitions |
| `python -m unittest` | Run the 43 unit tests (from the repo folder) |

Add `--no-color` to any command for plain text.

## How this maps to the rubric

### 1. Action and state model (40)

* **World state** (`goap/state.py`): an immutable set of the facts that are true. Anything not in the set is false. Conditions and effects are written as `{fact: True/False}`, so an action can require a fact to be false (for example `BakeBreadOnStove` needs `StoveOccupied=False`).
* **Actions** (`goap/domain.py`, `goap/action.py`): 19 actions, each with preconditions, effects and a cost. All of them, with their meaning, are listed in **[ACTIONS.md](ACTIONS.md)**, which is generated from the code.
* **23 facts**: 11 describe the world (what is in the pantry, whether the stove is free, whether the market is open) and 12 describe the innkeeper's progress (holding flour, dough ready, stew ready, and so on).
* Costs model effort: fetching from the pantry costs 1, buying flour at the market costs 5, the hearth is slower than the stove, and serving a cold supper costs 15 so it is only chosen when hot food is impossible.
* With nothing disrupted the planner finds a 9-step hot supper that costs 13.

### 2. The planner's response to disruptions (35)

* **Planner** (`goap/planner.py`): A* over world states. The heuristic is the number of goal facts not yet true, which is admissible and consistent, so A* returns the cheapest plan. Ties are broken the same way every time, so the same input always gives the same plan. If the search runs out of states it reports that no plan exists, and this is proven, not guessed.
* **Disruptions** (`goap/disruptions.py`) are nothing but fact changes. `steal_flour` is just `FlourInPantry=False`. The planner never sees a disruption's name, so it cannot have a special case for it. A unit test even reads the planner's source code to check that no domain word appears in it.
* **Validator** (`goap/validator.py`): replays a plan one action at a time from a given state. It reports the **first action whose preconditions fail**, which facts were missing, and whether the goal is reached at the end. The same validator is used to find what a disruption breaks and to prove the replacement plan works.

The two disruptions from the brief, plus two compound disruptions the domain was never tuned for:

| Disruption | Fact changes | First action invalidated | Replacement | Cost before > after |
|------------|-------------|--------------------------|-------------|------|
| Player steals the flour | `FlourInPantry=False` | step 1 `FetchFlour` | buys flour at the market | 13 > 17 |
| Player occupies the stove | `StoveOccupied=True` | step 7 `BakeBreadOnStove` (step 8 `CookStewOnStove` too) | fetches wood, lights the hearth, bakes and cooks there | 13 > 18 |
| Unseen: pipe floods the pantry | `FlourInPantry=False`, `VegInPantry=False` | step 1 `FetchFlour` | buys flour and picks vegetables from the garden | 13 > 19 |
| Unseen: flour stolen and stove occupied | `FlourInPantry=False`, `StoveOccupied=True` | step 1 `FetchFlour` | gives up on hot food and serves a cold plate | 13 > 19 |

![Flour stolen: the innkeeper buys flour at the market](media/demo_steal_flour.gif)

![Unseen compound disruption: flour and vegetables both lost](media/demo_unseen_pantry_flood.gif)

![Unseen compound disruption: no flour and no stove, so a cold supper](media/demo_unseen_flour_and_stove.gif)

### 3. Validity of the recorded replacement plans (25)

Every trace in `traces/` is written by `python main.py`; none of it is typed by hand. Each one has a summary table, the plan before, the disruption, a step-by-step replay of the old plan on the disrupted world (showing exactly where it breaks), the plan after, a step-by-step replay of the new plan with the world state after each step, and a before-versus-after comparison.

| Trace | Contents |
|-------|----------|
| [01_steal_flour.md](traces/01_steal_flour.md) | Required disruption 1 |
| [02_occupy_stove.md](traces/02_occupy_stove.md) | Required disruption 2 |
| [03_unseen_pantry_flood.md](traces/03_unseen_pantry_flood.md) | Unseen compound disruption |
| [04_unseen_flour_and_stove.md](traces/04_unseen_flour_and_stove.md) | Second unseen compound disruption |
| [05_stress_test.md](traces/05_stress_test.md) and [stress_test.csv](traces/stress_test.csv) | Stress test results, one row per case |
| [06_bonus_mid_run_replanning.md](traces/06_bonus_mid_run_replanning.md) | Bonus: disruptions while the innkeeper is working |

![Both required disruptions in the terminal](media/cli_required_scenarios.gif)

To make sure the results are not just the planner agreeing with itself, every plan is also checked by code that shares nothing with the planner: `goap/oracles.py` has a plain breadth-first search (can the goal be reached at all?) and a plain Dijkstra search (what is the cheapest possible cost?). Every replacement plan in the traces is confirmed both valid and the cheapest possible.

## Stress test

`python main.py stress` runs two suites (results in [traces/05_stress_test.md](traces/05_stress_test.md)):

* **A. Exhaustive, disruption before planning**: every combination of 1, 2 or 3 flipped world facts, 231 cases. Each one is planned, validated, and compared with the independent Dijkstra cost. When no plan is found, Dijkstra must agree that none exists.
* **B. Random, disruptions during execution**: 200 seeded runs where 1 or 2 random disruptions hit at random moments while the innkeeper is working. Every run's actions are re-simulated independently to prove each one was legal when it was taken.

| Suite | Cases | Result |
|-------|------:|--------|
| A. Exhaustive | 231 | 208 plans, all valid and all cheapest; 23 impossible cases, all confirmed impossible; **0 errors** |
| B. Random mid-run | 200 | 293 disruptions hit, 103 replans, 194 suppers served, 6 proven impossible; **0 errors** |

![Stress test output](media/cli_stress_test.gif)

The cases with no plan are real dead ends, for example a broken well with no cheese (no water for bread or stew, and nothing for a cold plate).

## Bonus: replanning while working

The brief only needs disruptions applied before planning. `goap/executor.py` goes further: the innkeeper carries out its plan one action at a time, the player can change the world between actions, and after each change the rest of the plan is checked against the live world. If it breaks, the innkeeper replans from where it stands. Like game GOAP, it keeps a plan that still works, so a harmless disruption does not cause a replan.

In the demo, ale is spilled on the tables after the second action and the stove is taken after the fifth. The innkeeper adds `CleanTables`, then moves to the hearth, and still serves supper.

![Two disruptions during execution](media/demo_mid_run.gif)

## Project layout

```
innkeeper-goap/
  main.py              command line: all, scenario, stress, play, demo, actions
  ACTIONS.md           generated list of every fact and action
  goap/
    state.py           WorldState: the set of true facts
    action.py          Action: preconditions, effects, cost
    domain.py          the innkeeper's facts, start state, goal and 19 actions
    planner.py         A* search (knows nothing about inns)
    validator.py       replays a plan and finds the first failing action
    disruptions.py     player disruptions as fact changes
    scenario.py        plan, disrupt, find what broke, replan, validate
    oracles.py         independent BFS and Dijkstra used as a second opinion
    stress.py          exhaustive and randomized stress tests
    executor.py        bonus: executes a plan and replans mid-run
    trace.py           writes the before/after traces
    report_md.py       writes ACTIONS.md and the mid-run trace
    view.py            animated ASCII view (rich)
    term.py            terminal colors
  tests/               43 unit tests
  tools/make_gifs.py   renders the GIFs in media/ from the real program output
  traces/              generated traces and stress results
  media/               GIFs
```

## Where the data, models and assets came from

* **No trained model and no dataset.** The planner is classic search (A*), not machine learning, so there are no weights to include.
* **The world, facts and actions** were written for this project in `goap/domain.py`. Nothing was copied from another game or source.
* **Traces** in `traces/` are generated by `python main.py` from the program's own output.
* **GIFs** in `media/` are rendered from the program's real output by `tools/make_gifs.py` (Pillow), not screen-recorded.
* **Libraries:** the core uses only the Python standard library. Optional: `rich` for the animated view, `pillow` for the GIFs.

## Notes and limits

* The heuristic is honest but weak. The goal is one fact, so the estimate is only ever 0 or 1 and A* explores about 1,100 states per plan (out of about 5,200 reachable). That still takes a fraction of a second. A stronger heuristic would explore fewer states and find the same plans.
* `HasCoin` is spent by `BuyFlour`, so the innkeeper can buy flour once.
* The GIFs were rendered from the program's real output with `tools/make_gifs.py`, not screen-recorded. To make them again: `python -m pip install -r requirements.txt`, then `python tools/make_gifs.py` (takes about a minute).
* Scenario mode always replans after a disruption, so it can spot a cheaper plan (for example when the player leaves bread in the breadbox). The mid-run executor only replans when its plan breaks.
