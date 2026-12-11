"""Batch 1: world state and actions."""

import unittest

from goap.action import Action
from goap.domain import ACTIONS, ACTIONS_BY_NAME, ALL_FACTS, GOAL, INITIAL_STATE, WORLD_FACTS, check_domain
from goap.state import WorldState


class WorldStateTests(unittest.TestCase):
    def test_closed_world(self):
        s = WorldState.of("HasFlour")
        self.assertTrue(s.get("HasFlour"))
        self.assertFalse(s.get("HasWater"))  # not in the set -> False

    def test_satisfies_positive_and_negative_conditions(self):
        s = WorldState.of("HasFlour")
        self.assertTrue(s.satisfies({"HasFlour": True, "StoveOccupied": False}))
        self.assertFalse(s.satisfies({"HasFlour": True, "HasWater": True}))
        self.assertEqual(s.unmet({"HasFlour": False, "HasWater": True}), {"HasFlour": False, "HasWater": True})

    def test_apply_returns_new_state_and_keeps_old(self):
        s = WorldState.of("FlourInPantry")
        t = s.apply({"FlourInPantry": False, "HasFlour": True})
        self.assertEqual(s, WorldState.of("FlourInPantry"))  # original unchanged
        self.assertEqual(t, WorldState.of("HasFlour"))

    def test_states_are_hashable_and_order_free(self):
        self.assertEqual(hash(WorldState.of("A", "B")), hash(WorldState.of("B", "A")))
        self.assertEqual(len({WorldState.of("A", "B"), WorldState.of("B", "A")}), 1)

    def test_diff(self):
        a, b = WorldState.of("A", "B"), WorldState.of("B", "C")
        self.assertEqual(a.diff(b), {"A": (True, False), "C": (False, True)})


class ActionTests(unittest.TestCase):
    def test_fast_checks_match_the_plain_definition(self):
        # is_applicable/apply use precomputed sets; they must agree with the dict-based definition.
        states = [INITIAL_STATE, WorldState.of(), WorldState.from_iterable(ALL_FACTS),
                  INITIAL_STATE.apply({"StoveOccupied": True, "HasWater": True, "DoughReady": True})]
        for s in states:
            for a in ACTIONS:
                self.assertEqual(a.is_applicable(s), s.satisfies(a.preconditions), a.name)
                self.assertEqual(a.apply(s), s.apply(a.effects), a.name)

    def test_failed_preconditions(self):
        bake = ACTIONS_BY_NAME["BakeBreadOnStove"]
        s = WorldState.of("DoughReady", "StoveOccupied")
        self.assertEqual(bake.failed_preconditions(s), {"StoveOccupied": False})

    def test_cost_must_be_positive(self):
        with self.assertRaises(ValueError):
            Action("Free", {}, {"X": True}, cost=0)


class DomainTests(unittest.TestCase):
    def test_domain_is_consistent(self):
        self.assertEqual(check_domain(), [])

    def test_at_least_ten_actions_with_backups(self):
        self.assertGreaterEqual(len(ACTIONS), 10)
        flour_sources = [a.name for a in ACTIONS if a.effects.get("HasFlour")]
        self.assertGreaterEqual(len(flour_sources), 2)

    def test_start_state(self):
        self.assertFalse(INITIAL_STATE.satisfies(GOAL))
        self.assertTrue(INITIAL_STATE.get("FlourInPantry"))
        self.assertFalse(INITIAL_STATE.get("StoveOccupied"))
        self.assertTrue(set(INITIAL_STATE.facts) <= set(WORLD_FACTS))

    def test_heuristic_is_admissible_for_this_domain(self):
        # h = number of unmet goal facts is admissible if every action costs >= 1
        # and no single action makes more than one goal fact true.
        for a in ACTIONS:
            self.assertGreaterEqual(a.cost, 1)
            self.assertLessEqual(sum(1 for f in GOAL if a.effects.get(f) == GOAL[f]), 1)


if __name__ == "__main__":
    unittest.main()
