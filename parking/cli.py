"""Command-line menu (alternative to the GUI): python main.py --cli"""
from .model import Lot, Vehicle, ParkingError, load_scenarios, vehicles_from
from .csp import solve
from .search import ALGOS
from .optimize import hill_climb, genetic, optimal, plain_walk
from .explain import explain_assignment, explain_failure
from .evaluate import benchmark, format_rows, save_csv
from .testcases import run_all

MENU = """
=== Smart Parking (CLI) ===
 1 Show lot status        6 Block / unblock an aisle
 2 Load scenario          7 Park / leave a vehicle manually
 3 Allocate (CSP)         8 Evaluate BFS vs UCS vs A*
 4 Navigate to a space    9 Run test cases
 5 Optimize (HC/GA)       0 Exit"""


def show(lot):
    print(f"\nFree {lot.free_count()}/{len(lot.spaces)}   blocked aisles: {lot.blocked_edges() or 'none'}")
    for s in lot.spaces:
        tag = f"{lot.size_of(s):5}" + (f" reserved:{lot.reserved_for(s)}" if lot.reserved_for(s) else "")
        print(f"  {s}  {tag:26} {'OCCUPIED by ' + lot.occupied[s] if s in lot.occupied else 'free'}")


def main():
    lot, scs = Lot.load(), load_scenarios()
    vehicles, last = [], None
    while True:
        print(MENU); c = input("> ").strip()
        try:
            if c == "1": show(lot)
            elif c == "2":
                for i, s in enumerate(scs, 1): print(f" {i}. {s['name']}\n    {s['description']}")
                sc = scs[int(input("scenario #: ")) - 1]; lot.apply_scenario(sc); vehicles = vehicles_from(sc)
                print("loaded; vehicles:", ", ".join(v.label() for v in vehicles))
            elif c == "3":
                if not vehicles: print("load a scenario first"); continue
                r = solve(lot, vehicles, input("value order [id/nearest]: ") or "id", input("MRV [y/N]: ").lower() == "y")
                if r.assignment is None:
                    print("NO SOLUTION"); [print(explain_failure(lot, v, r)) for v in vehicles if v.plate in r.failed_vehicles]
                    continue
                print(f"solved: {r.nodes} assignments tried, {r.backtracks} backtracks\n")
                for v in vehicles: print(explain_assignment(lot, v, r.assignment[v.plate], r)); print()
                last = r.assignment
                if input("park them all? [y/N]: ").lower() == "y":
                    for p, s in last.items(): lot.park(p, s)
            elif c == "4":
                goal = input("space id (e.g. P05): ").strip().upper()
                for fn in ALGOS.values():
                    r = fn(lot, lot.entrance, goal)
                    print(f"{r.algo:4} found={r.found} cost={r.cost:6.1f} m hops={r.hops} expanded={r.expanded:2} "
                          f"{r.runtime_ms:.3f} ms  {' > '.join(r.path)}")
            elif c == "5":
                if not vehicles: print("load a scenario first"); continue
                base = solve(lot, vehicles)
                if base.assignment is None: print("CSP has no solution"); continue
                walk = lot.walking_distances()
                print("CSP plan total walk:", plain_walk(base.assignment, walk), "m")
                runs = [("Hill Climbing (swap+move)", hill_climb(lot, vehicles, base.assignment, True)),
                        ("Hill Climbing (swap only)", hill_climb(lot, vehicles, base.assignment, False)),
                        ("Genetic Algorithm", genetic(lot, vehicles, base.assignment)),
                        ("Optimal (Hungarian)", optimal(lot, vehicles))]
                for label, res in runs:
                    print(f"{label:26} weighted cost {res.initial_cost or '-'} -> {res.final_cost}")
                    for m in res.moves: print("     ", m)
            elif c == "6":
                key = input("aisle (e.g. B1-B2): ").strip().upper(); e = lot.find_edge(key)
                lot.set_blocked(key, not e.blocked); print(key, "BLOCKED" if e.blocked else "open")
            elif c == "7":
                plate = input("plate: ").strip()
                if input("park or leave [p/l]: ").lower() == "p": lot.park(plate, input("space: ").upper())
                else: print("left", lot.leave(plate))
            elif c == "8":
                rows = benchmark(lot); print(format_rows(rows)); print("saved", save_csv(rows))
            elif c == "9":
                for n, ok, d in run_all(): print(("PASS " if ok else "FAIL ") + n + "\n       " + d)
            elif c == "0": return
        except (ParkingError, ValueError, IndexError, KeyError) as e:
            print("!!", e)
