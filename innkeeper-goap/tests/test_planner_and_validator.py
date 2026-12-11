"""Batches 2 and 3: the A* planner and the validator."""

import ast
import inspect
import unittest

from goap import planner
from goap.action import plan_names
from goap.domain import ACTIONS, ACTIONS_BY_NAME, GOAL, INITIAL_STATE
from goap.planner import plan, uniform_cost_plan
from goap.state import WorldState
from goap.validator import replay

A = ACTIONS_BY_NAME


class PlannerTests(unittest.TestCase):
    def test_normal_plan_is_hot_supper_costing_13(self):
        r = plan(INITIAL_STATE, GOAL, ACTIONS)
        self.assertTrue(r.found)
        self.assertEqual(r.cost, 13)
        self.assertEqual(plan_names(r.plan)[-1], "ServeHotSupper")
        self.assertTrue(replay(r.plan, INITIAL_STATE, GOAL).valid)

    def test_astar_matches_uniform_cost_search(self):
        starts = [INITIAL_STATE,
                  INITIAL_STATE.apply({"FlourInPantry": False}),
                  INITIAL_STATE.apply({"StoveOccupied": True}),
                  INITIAL_STATE.apply({"WellWorks": False}),
                  INITIAL_STATE.apply({"BreadInBreadbox": True, "TablesClean": False})]
        for s in starts:
            self.assertEqual(plan(s, GOAL, ACTIONS).cost, uniform_cost_plan(s, GOAL, ACTIONS).cost, str(s))

    def test_astar_expands_fewer_states_than_uniform_cost(self):
        self.assertLess(plan(INITIAL_STATE, GOAL, ACTIONS).expanded,
                        uniform_cost_plan(INITIAL_STATE, GOAL, ACTIONS).expanded)

    def test_already_at_goal_gives_empty_plan(self):
        r = plan(WorldState.of("SupperServed"), GOAL, ACTIONS)
        self.assertEqual(r.plan, [])
        self.assertEqual(r.cost, 0)

    def test_impossible_goal_returns_none_after_full_search(self):
        # No water and no cheese: neither stew nor a cold plate can ever be made.
        s = INITIAL_STATE.apply({"WellWorks": False, "CheeseInPantry": False})
        r = plan(s, GOAL, ACTIONS)
        self.assertIsNone(r.plan)
        self.assertTrue(r.exhausted)

    def test_deterministic(self):
        a = plan_names(plan(INITIAL_STATE, GOAL, ACTIONS).plan)
        b = plan_names(plan(INITIAL_STATE, GOAL, ACTIONS).plan)
        self.assertEqual(a, b)

    def test_planner_has_no_domain_or_disruption_specific_code(self):
        # The planner's CODE (comments and docstrings aside) must only know about
        # facts, preconditions, effects and costs: no names or strings from the inn.
        tree = ast.parse(inspect.getsource(planner))
        docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                      if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef))
                      and node.body and isinstance(node.body[0], ast.Expr)}
        words = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                words.append(node.id)
            elif isinstance(node, ast.Attribute):
                words.append(node.attr)
            elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                words.append(node.name)
            elif isinstance(node, ast.arg):
                words.append(node.arg)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                words.append(node.value)
        code = " ".join(words).lower()
        for word in ("flour", "stove", "hearth", "steal", "occupy", "disrupt", "market", "supper", "innkeeper"):
            self.assertNotIn(word, code, f"planner.py code mentions {word!r}")


class ValidatorTests(unittest.TestCase):
    def test_valid_plan(self):
        p = plan(INITIAL_STATE, GOAL, ACTIONS).plan
        r = replay(p, INITIAL_STATE, GOAL)
        self.assertTrue(r.valid)
        self.assertEqual(len(r.steps), len(p))
        self.assertIsNone(r.first_invalid)

    def test_reports_first_broken_step_and_fact(self):
        p = [A["FetchFlour"], A["DrawWater"], A["MakeDough"], A["BakeBreadOnStove"]]
        s = INITIAL_STATE.apply({"StoveOccupied": True})
        r = replay(p, s, GOAL)
        self.assertFalse(r.valid)
        self.assertEqual(r.first_invalid.index, 4)
        self.assertEqual(r.first_invalid.action.name, "BakeBreadOnStove")
        self.assertEqual(r.first_invalid.failed, {"StoveOccupied": False})
        self.assertEqual(len(r.steps), 4)  # stops at the broken step

    def test_plan_that_runs_but_misses_goal_is_invalid(self):
        r = replay([A["FetchFlour"]], INITIAL_STATE, GOAL)
        self.assertTrue(r.all_steps_ok)
        self.assertFalse(r.goal_reached)
        self.assertFalse(r.valid)

    def test_validator_rejects_a_hand_made_bad_plan(self):
        # Serving without cooking must fail on its preconditions.
        r = replay([A["SetTable"], A["ServeHotSupper"]], INITIAL_STATE, GOAL)
        self.assertEqual(r.first_invalid.action.name, "ServeHotSupper")
        self.assertEqual(set(r.first_invalid.failed), {"BreadReady", "StewReady"})


if __name__ == "__main__":
    unittest.main()
