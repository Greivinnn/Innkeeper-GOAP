"""innkeeper-goap: a Goal-Oriented Action Planning (GOAP) innkeeper.

Pipeline (each module is one stage, read them in this order):

    state.py       -> WorldState: the world as a set of true facts
    action.py      -> Action: preconditions, effects, cost
    domain.py      -> the innkeeper's facts, start state, goal and action list
    planner.py     -> A* search over imagined world states
    validator.py   -> replays a plan step by step and checks the goal
    disruptions.py -> player disruptions, as pure state changes
    scenario.py    -> plan -> disrupt -> find first invalidated action -> replan -> validate
    trace.py       -> writes the before/after plan traces
    oracles.py     -> independent BFS / Dijkstra used to double-check the planner
    stress.py      -> exhaustive + randomized disruption stress test
    executor.py    -> (bonus) runs a plan in a live world and replans mid-run
    view.py        -> (bonus) rich ASCII view of the inn, used for the GIFs
"""
