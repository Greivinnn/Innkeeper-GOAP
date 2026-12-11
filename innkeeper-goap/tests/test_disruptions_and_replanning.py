"""Batches 4 and 5: disruptions, first invalidated action, replanning."""

import dataclasses
import unittest

from goap.action import plan_names
from goap.disruptions import (ALL_DISRUPTIONS, FLOUR_AND_STOVE, GIFT_BREAD, OCCUPY_STOVE, PANTRY_FLOOD,
                              STEAL_COIN, STEAL_FLOUR, Disruption)
from goap.domain import ACTIONS, GOAL, INITIAL_STATE
from goap.scenario import run_scenario


def scenario(d):
    return run_scenario(d, INITIAL_STATE, GOAL, ACTIONS)


class DisruptionModelTests(unittest.TestCase):
    def test_disruptions_are_only_state_changes(self):
        fields = {f.name for f in dataclasses.fields(Disruption)}
        self.assertEqual(fields, {"key", "title", "story", "changes", "in_brief"})
        for d in ALL_DISRUPTIONS.values():
            self.assertEqual(d.apply(INITIAL_STATE), INITIAL_STATE.apply(d.changes))

    def test_apply_does_not_mutate(self):
        before = INITIAL_STATE
        STEAL_FLOUR.apply(INITIAL_STATE)
        self.assertIs(INITIAL_STATE, before)
        self.assertTrue(INITIAL_STATE.get("FlourInPantry"))


class RequiredScenarioTests(unittest.TestCase):
    def test_steal_flour(self):
        r = scenario(STEAL_FLOUR)
        self.assertEqual(r.first_invalidated.action.name, "FetchFlour")
        self.assertEqual(r.first_invalidated.failed, {"FlourInPantry": True})
        self.assertIn("BuyFlour", plan_names(r.replacement.plan))
        self.assertTrue(r.replacement_valid)
        self.assertTrue(r.replacement_optimal)
        self.assertEqual(r.replacement.cost, 17)

    def test_occupy_stove(self):
        r = scenario(OCCUPY_STOVE)
        self.assertEqual(r.first_invalidated.action.name, "BakeBreadOnStove")
        names = plan_names(r.replacement.plan)
        self.assertIn("LightHearth", names)
        self.assertNotIn("BakeBreadOnStove", names)
        self.assertNotIn("CookStewOnStove", names)
        self.assertTrue(r.replacement_valid)
        self.assertEqual(r.replacement.cost, 18)

    def test_original_plan_was_valid_before_disruption(self):
        for d in (STEAL_FLOUR, OCCUPY_STOVE):
            self.assertTrue(scenario(d).original_check.valid)


class UnseenScenarioTests(unittest.TestCase):
    def test_pantry_flood_combines_two_backups(self):
        r = scenario(PANTRY_FLOOD)
        names = plan_names(r.replacement.plan)
        self.assertIn("BuyFlour", names)
        self.assertIn("PickVeg", names)
        self.assertTrue(r.replacement_valid)

    def test_flour_and_stove_switches_menu(self):
        # Buying flour AND using the hearth (22) is dearer than a cold supper (19).
        r = scenario(FLOUR_AND_STOVE)
        self.assertIn("ServeColdSupper", plan_names(r.replacement.plan))
        self.assertTrue(r.replacement_valid)
        self.assertTrue(r.replacement_optimal)

    def test_harmless_disruption_invalidates_nothing(self):
        r = scenario(STEAL_COIN)
        self.assertIsNone(r.first_invalidated)
        self.assertTrue(r.original_still_works)

    def test_helpful_disruption_gives_cheaper_plan(self):
        r = scenario(GIFT_BREAD)
        self.assertTrue(r.original_still_works)
        self.assertLess(r.replacement.cost, r.original.cost)
        self.assertIn("TakeBreadFromBox", plan_names(r.replacement.plan))

    def test_every_listed_disruption_ends_valid_or_proved_impossible(self):
        for d in ALL_DISRUPTIONS.values():
            r = scenario(d)
            if r.replacement.plan is None:
                self.assertTrue(r.replacement.exhausted, d.key)
            else:
                self.assertTrue(r.replacement_valid, d.key)
                self.assertTrue(r.replacement_optimal, d.key)


if __name__ == "__main__":
    unittest.main()
