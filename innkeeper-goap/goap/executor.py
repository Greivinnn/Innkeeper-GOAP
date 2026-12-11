"""(Bonus) Executor: runs a plan in a live world, one action per tick.

The assignment only requires disruptions BEFORE planning (scenario.py).
The executor goes one step further and lets the player disrupt the world
WHILE the innkeeper is working, like a real game NPC:

    plan -> do step 1 -> do step 2 -> [player steals flour] ->
    check the REST of the plan against the new world ->
    first step that would fail = first invalidated action ->
    replan from the CURRENT world state -> keep going

It reuses the exact same planner and validator. Disruptions are still only
state changes.

Design choice: like classic game GOAP, the executor only replans when the
rest of the plan BREAKS. If a disruption is harmless (or even helpful, like
leaving bread in the breadbox) it keeps its plan. The before-planning
scenarios in scenario.py always replan, so they would spot the cheaper plan. The interactive mode (python main.py play) and the ASCII
view (python main.py demo) are both built on this class.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

from .action import Action
from .disruptions import Disruption
from .planner import plan as make_plan
from .state import WorldState
from .validator import replay


@dataclass
class Event:
    kind: str  # "plan", "step", "disrupt", "check", "invalidated", "replan", "no_plan", "done"
    message: str
    tick: int
    state: WorldState
    plan: list[Action]              # the plan in force AFTER this event
    next_index: int                 # index in `plan` of the next action to run
    action: Action | None = None    # the action involved, if any
    changed: dict[str, tuple[bool, bool]] = field(default_factory=dict)
    invalid_index: int | None = None  # index in the OLD plan of the first invalidated action
    old_plan: list[Action] | None = None


class Executor:
    def __init__(self, start: WorldState, goal: Mapping[str, bool], actions: Sequence[Action]):
        self.goal = goal
        self.actions = actions
        self.state = start
        self.tick = 0
        self.history: list[Action] = []     # actions actually performed
        self.plan: list[Action] = []
        self.index = 0                      # next action to run in self.plan
        self.failed = False
        self.events: list[Event] = []
        self._replan("plan", "Innkeeper makes a plan for supper")

    # ------------------------------------------------------------------
    @property
    def finished(self) -> bool:
        return self.failed or self.state.satisfies(self.goal)

    @property
    def remaining(self) -> list[Action]:
        return self.plan[self.index:]

    def _emit(self, kind: str, message: str, **extra) -> Event:
        ev = Event(kind, message, self.tick, self.state, list(self.plan), self.index, **extra)
        self.events.append(ev)
        return ev

    def _replan(self, kind: str, message: str, **extra) -> list[Event]:
        result = make_plan(self.state, self.goal, self.actions)
        if result.plan is None:
            self.plan, self.index, self.failed = [], 0, True
            return [self._emit("no_plan", "No plan can reach the goal from here. The innkeeper gives up.", **extra)]
        self.plan, self.index = result.plan, 0
        return [self._emit(kind, f"{message} (cost from here {result.cost}, {len(result.plan)} steps)", **extra)]

    # ------------------------------------------------------------------
    def disrupt(self, disruption: Disruption) -> list[Event]:
        """The player changes the world. Check the rest of the plan; replan if it breaks."""
        before = self.state
        self.state = disruption.apply(self.state)
        events = [self._emit("disrupt", disruption.title, changed=before.diff(self.state))]
        if self.finished:
            return events
        check = replay(self.remaining, self.state, self.goal)
        if check.valid:
            events.append(self._emit("check", "Rest of the plan still works. No replanning needed."))
            return events
        old_plan, old_index = list(self.plan), self.index
        bad = check.first_invalid
        if bad is not None:
            invalid_at = old_index + bad.index - 1
            needs = ", ".join(f"{f}={v}" for f, v in bad.failed.items())
            events.append(self._emit("invalidated", f"First invalidated action: {bad.action.name} (needs {needs})",
                                     action=bad.action, invalid_index=invalid_at, old_plan=old_plan))
        else:
            invalid_at = None
            events.append(self._emit("invalidated", "The plan would finish without reaching the goal",
                                     old_plan=old_plan))
        events += self._replan("replan", "Replanned from the current state",
                               invalid_index=invalid_at, old_plan=old_plan)
        return events

    def step(self) -> list[Event]:
        """Run the next action. Its preconditions are checked against the live world first."""
        if self.finished:
            return []
        action = self.plan[self.index]
        if not action.is_applicable(self.state):  # safety net: should not happen after disrupt()
            return self._replan("replan", f"{action.name} cannot run any more; replanned", action=action)
        before = self.state
        self.state = action.apply(self.state)
        self.history.append(action)
        self.index += 1
        self.tick += 1
        events = [self._emit("step", f"{action.name}: {action.description}", action=action,
                             changed=before.diff(self.state))]
        if self.state.satisfies(self.goal):
            events.append(self._emit("done", "Supper is served!"))
        return events

    def run(self, schedule: Mapping[int, Sequence[Disruption]] | None = None, max_ticks: int = 100) -> list[Event]:
        """Run to the end. schedule = {tick: [disruptions applied before that tick's action]}."""
        schedule = schedule or {}
        while not self.finished and self.tick < max_ticks:
            for d in schedule.get(self.tick, []):
                self.disrupt(d)
            if self.finished:
                break
            self.step()
        return self.events
