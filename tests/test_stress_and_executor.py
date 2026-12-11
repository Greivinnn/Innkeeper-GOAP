"""Stress test oracles and the (bonus) mid-run executor."""

import itertools
import unittest

from goap import stress
from goap.disruptions import BREAK_WELL, OCCUPY_STOVE, SPILL_ALE, STEAL_COIN, STEAL_FLOUR, Disruption
from goap.domain import ACTIONS, GOAL, INITIAL_STATE, WORLD_FACTS
from goap.executor import Executor
from goap.oracles import cheapest_cost_dijkstra, goal_reachable_bfs
from goap.planner import plan


class StressTests(unittest.TestCase):
    def test_small_random_midrun_has_no_errors(self):
        cases = stress.run_random_midrun(INITIAL_STATE, GOAL, ACTIONS, list(WORLD_FACTS), runs=40, seed=7)
        self.assertEqual(len(cases), 40)
        self.assertTrue(all(c.correct for c in cases))

    def test_every_single_and_double_fact_flip_is_handled(self):
        cases = stress.run_exhaustive(INITIAL_STATE, GOAL, ACTIONS, list(WORLD_FACTS), max_flips=2)
        self.assertEqual(len(cases), 11 + 55)
        self.assertTrue(all(c.correct for c in cases))

    def test_same_seed_same_results(self):
        a = stress.run_random_midrun(INITIAL_STATE, GOAL, ACTIONS, list(WORLD_FACTS), runs=10, seed=3)
        b = stress.run_random_midrun(INITIAL_STATE, GOAL, ACTIONS, list(WORLD_FACTS), runs=10, seed=3)
        self.assertEqual([c.performed for c in a], [c.performed for c in b])


class OracleTests(unittest.TestCase):
    def test_bfs(self):
        self.assertTrue(goal_reachable_bfs(INITIAL_STATE, GOAL, ACTIONS))
        dead = INITIAL_STATE.apply({"WellWorks": False, "CheeseInPantry": False})
        self.assertFalse(goal_reachable_bfs(dead, GOAL, ACTIONS))

    def test_dijkstra_matches_astar_on_all_single_and_double_flips(self):
        facts = sorted(WORLD_FACTS)
        starts = [INITIAL_STATE] + [INITIAL_STATE.apply({f: not INITIAL_STATE.get(f) for f in pair})
                                    for pair in itertools.combinations(facts, 2)]
        for s in starts:
            self.assertEqual(plan(s, GOAL, ACTIONS).cost, cheapest_cost_dijkstra(s, GOAL, ACTIONS), str(s))


class ExecutorTests(unittest.TestCase):
    def test_runs_to_goal_without_disruptions(self):
        ex = Executor(INITIAL_STATE, GOAL, ACTIONS)
        ex.run()
        self.assertTrue(ex.state.satisfies(GOAL))
        self.assertEqual(sum(a.cost for a in ex.history), 13)

    def test_spill_ale_and_stove_mid_run(self):
        ex = Executor(INITIAL_STATE, GOAL, ACTIONS)
        events = ex.run({2: [SPILL_ALE], 5: [OCCUPY_STOVE]})
        self.assertEqual([e.action.name for e in events if e.kind == "invalidated"], ["SetTable", "BakeBreadOnStove"])
        names = [a.name for a in ex.history]
        self.assertIn("CleanTables", names)
        self.assertTrue(ex.state.satisfies(GOAL))

    def test_mid_run_disruptions_trigger_replans(self):
        ex = Executor(INITIAL_STATE, GOAL, ACTIONS)
        events = ex.run({0: [STEAL_FLOUR], 4: [OCCUPY_STOVE]})
        invalidated = [e.action.name for e in events if e.kind == "invalidated"]
        self.assertEqual(invalidated, ["FetchFlour", "BakeBreadOnStove"])
        self.assertTrue(ex.state.satisfies(GOAL))
        self.assertIn("LightHearth", [a.name for a in ex.history])

    def test_harmless_disruption_does_not_replan(self):
        ex = Executor(INITIAL_STATE, GOAL, ACTIONS)
        events = ex.disrupt(STEAL_COIN)
        self.assertEqual([e.kind for e in events], ["disrupt", "check"])

    def test_impossible_world_gives_up_cleanly(self):
        ex = Executor(INITIAL_STATE, GOAL, ACTIONS)
        ex.disrupt(BREAK_WELL)
        events = ex.disrupt(Disruption("x", "no cheese", "", {"CheeseInPantry": False}))
        self.assertEqual(events[-1].kind, "no_plan")
        self.assertTrue(ex.finished)
        self.assertFalse(ex.state.satisfies(GOAL))


if __name__ == "__main__":
    unittest.main()
