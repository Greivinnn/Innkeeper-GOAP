"""innkeeper-goap: an innkeeper NPC that replans its day.

Usage (from the repo folder):
    python main.py              run everything: scenarios, stress test, write traces/
    python main.py scenario steal_flour      one scenario (see list below)
    python main.py stress --runs 500         just the stress test
    python main.py play                      you are the player: disrupt the innkeeper live
    python main.py demo occupy_stove         animated ASCII view (needs: pip install rich)
    python main.py actions                   print the action definitions

Scenario keys: steal_flour, occupy_stove, pantry_flood, flour_and_stove,
               steal_veg, steal_coin, spill_ale, break_well, gift_bread
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from goap import stress
from goap.disruptions import ALL_DISRUPTIONS, OCCUPY_STOVE, SPILL_ALE
from goap.domain import ACTIONS, GOAL, INITIAL_STATE, WORLD_FACTS, check_domain
from goap.executor import Executor
from goap.report_md import action_definitions_md, mid_run_md
from goap.scenario import run_scenario
from goap.term import paint, set_color
from goap.trace import to_console, to_markdown

ROOT = Path(__file__).resolve().parent
TRACES = ROOT / "traces"

# Trace file name for each scenario, in the order they are written.
SCENARIO_FILES = {
    "steal_flour": "01_steal_flour.md",
    "occupy_stove": "02_occupy_stove.md",
    "pantry_flood": "03_unseen_pantry_flood.md",
    "flour_and_stove": "04_unseen_flour_and_stove.md",
}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(paint(f"  wrote {path.relative_to(ROOT)}", "gray"))


def cmd_scenario(key: str, save: bool = False) -> bool:
    d = ALL_DISRUPTIONS[key]
    report = run_scenario(d, INITIAL_STATE, GOAL, ACTIONS)
    print(to_console(report))
    if save and key in SCENARIO_FILES:
        write(TRACES / SCENARIO_FILES[key], to_markdown(report))
    print()
    if report.replacement.plan is None:
        return report.replacement.exhausted and report.reference_cost is None  # "no plan" must be proved
    return report.replacement_valid and report.replacement_optimal


def cmd_stress(runs: int, seed: int, save: bool) -> bool:
    print(paint("=== Stress test ===", "bold", "cyan"))
    t0 = time.perf_counter()
    exhaustive = stress.run_exhaustive(INITIAL_STATE, GOAL, ACTIONS, list(WORLD_FACTS))
    midrun = stress.run_random_midrun(INITIAL_STATE, GOAL, ACTIONS, list(WORLD_FACTS), runs, seed)
    sections = [("A. Exhaustive, disruption before planning", stress.exhaustive_summary(exhaustive)),
                (f"B. Random, disruptions during execution ({runs} runs, seed {seed})", stress.midrun_summary(midrun))]
    errors = 0
    for title, rows in sections:
        print(paint(title, "bold"))
        for name, value in rows:
            line = f"  {name:<64} {value:>5}"
            if name == "ERRORS":
                errors += value
                print(paint(line, "red" if value else "green", "bold"))
            else:
                print(line)
    print(paint(f"  ({time.perf_counter() - t0:.1f} s)", "gray"))
    if save:
        write(TRACES / "05_stress_test.md", stress.to_markdown(exhaustive, midrun, runs, seed))
        stress.write_csv(exhaustive, midrun, TRACES / "stress_test.csv")
    print()
    return errors == 0


def cmd_mid_run(save: bool) -> bool:
    print(paint("=== Bonus: disruptions DURING execution ===", "bold", "cyan"))
    schedule = {2: [SPILL_ALE], 5: [OCCUPY_STOVE]}  # after the 2nd action, then after the 5th
    ex = Executor(INITIAL_STATE, GOAL, ACTIONS)
    events = ex.run(schedule)
    for e in events:
        colour = {"disrupt": "yellow", "invalidated": "red", "replan": "magenta", "done": "green"}.get(e.kind)
        line = f"  t={e.tick:<2} {e.kind:<12} {e.message}"
        print(paint(line, colour) if colour else line)
    if save:
        write(TRACES / "06_bonus_mid_run_replanning.md",
              mid_run_md("ale spilled after 2 actions, stove occupied after 5",
                         "`spill_ale` after the 2nd action, `occupy_stove` after the 5th "
                         "(the Tick column counts actions done so far)", events, ex.history, GOAL))
    print()
    return ex.state.satisfies(GOAL)


def cmd_all(runs: int, seed: int) -> int:
    problems = check_domain()
    if problems:
        print(paint("Domain problems: " + "; ".join(problems), "red"))
        return 1
    write(ROOT / "ACTIONS.md", action_definitions_md(ACTIONS))
    print()
    ok = True
    for key in SCENARIO_FILES:
        ok &= cmd_scenario(key, save=True)
    ok &= cmd_stress(runs, seed, save=True)
    ok &= cmd_mid_run(save=True)
    print(paint("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED", "green" if ok else "red", "bold"))
    return 0 if ok else 1


def cmd_play() -> int:
    """Interactive: you are the player. Disrupt the innkeeper between steps."""
    keys = list(ALL_DISRUPTIONS)
    ex = Executor(INITIAL_STATE, GOAL, ACTIONS)
    print(paint("You are the player. Between each of the innkeeper's actions you can mess with the inn.", "bold"))
    while not ex.finished:
        print()
        print(paint(f"Tick {ex.tick}. Plan:", "bold"))
        for i, a in enumerate(ex.plan):
            marker = "done" if i < ex.index else ("NEXT" if i == ex.index else "")
            text = f"   {marker:<5} {a.name}"
            print(paint(text, "gray") if i < ex.index else paint(text, "cyan", "bold") if i == ex.index else text)
        print("  [Enter] let the innkeeper act    [q] quit")
        for n, k in enumerate(keys, start=1):
            print(f"  [{n}] {ALL_DISRUPTIONS[k].title}  ({ALL_DISRUPTIONS[k].describe_changes()})")
        try:
            choice = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):  # Ctrl+C / Ctrl+Z quits cleanly
            print()
            return 0
        if choice == "q":
            return 0
        if choice.isdigit() and 1 <= int(choice) <= len(keys):
            events = ex.disrupt(ALL_DISRUPTIONS[keys[int(choice) - 1]])
        else:
            events = ex.step()
        for e in events:
            colour = {"disrupt": "yellow", "invalidated": "red", "replan": "magenta", "done": "green",
                      "no_plan": "red"}.get(e.kind)
            print(paint(f"  >> {e.message}", colour) if colour else f"  >> {e.message}")
    print(paint("Supper is served." if ex.state.satisfies(GOAL) else "The innkeeper could not serve supper.", "bold"))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Innkeeper GOAP planner with disruptions and replanning.")
    parser.add_argument("--no-color", action="store_true", help="plain text output")
    sub = parser.add_subparsers(dest="command")
    p_all = sub.add_parser("all", help="run everything and write traces/ (default)")
    parser.add_argument("--runs", type=int, default=200, help="random stress-test runs (default 200)")
    parser.add_argument("--seed", type=int, default=2026, help="random seed (default 2026)")
    # SUPPRESS: if not given after "all", keep the value given before it (or the default)
    p_all.add_argument("--runs", type=int, default=argparse.SUPPRESS)
    p_all.add_argument("--seed", type=int, default=argparse.SUPPRESS)
    p_sc = sub.add_parser("scenario", help="run one disruption scenario")
    p_sc.add_argument("key", choices=list(ALL_DISRUPTIONS))
    p_st = sub.add_parser("stress", help="run only the stress test")
    p_st.add_argument("--runs", type=int, default=argparse.SUPPRESS)
    p_st.add_argument("--seed", type=int, default=argparse.SUPPRESS)
    p_play = sub.add_parser("play", help="interactive: you disrupt the innkeeper")
    p_demo = sub.add_parser("demo", help="animated ASCII view (needs rich)")
    p_demo.add_argument("key", nargs="?", default="occupy_stove", help="a scenario key, or 'midrun'")
    p_demo.add_argument("--speed", type=float, default=1.0, help="animation speed multiplier")
    p_act = sub.add_parser("actions", help="print the action definitions")
    # --no-color works before or after the subcommand
    for p in (p_all, p_sc, p_st, p_play, p_demo, p_act):
        p.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS, help="plain text output")
    args = parser.parse_args(argv)

    if args.no_color:
        set_color(False)

    if args.command in (None, "all"):
        return cmd_all(args.runs, args.seed)
    if args.command == "scenario":
        return 0 if cmd_scenario(args.key) else 1
    if args.command == "stress":
        return 0 if cmd_stress(args.runs, args.seed, save=False) else 1
    if args.command == "play":
        return cmd_play()
    if args.command == "actions":
        for a in ACTIONS:
            print(a.summary())
        return 0
    if args.command == "demo":
        try:
            from goap.view import run_demo
        except ImportError:
            print("The demo needs the 'rich' package:  python -m pip install rich")
            return 1
        return run_demo(args.key, speed=args.speed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
