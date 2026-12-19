"""Test cases for the proposal's testing plan. Used by tests/ (unittest), the CLI and the GUI."""
from .model import Lot, Vehicle, ParkingError, load_scenarios, vehicles_from
from .csp import solve
from .search import astar, ucs, bfs
from .optimize import hill_climb, cost_of


def _fresh(idx=None):
    lot = Lot.load(); sc = load_scenarios()
    if idx is not None: lot.apply_scenario(sc[idx])
    return lot, sc


def t_no_compatible():
    lot, sc = _fresh(5); r = solve(lot, vehicles_from(sc[5]))
    return r.assignment is None and "VAN-601" in r.failed_vehicles, "van has an empty domain -> failure reported"

def t_reserved():
    lot, sc = _fresh(1); vs = vehicles_from(sc[1]); r = solve(lot, vs)
    ok = r.assignment["VIP-777"] == "P08" and r.assignment["DOC-100"] == "P17" and \
         all(s not in ("P08", "P17") for p, s in r.assignment.items() if p not in ("VIP-777", "DOC-100"))
    return ok, f"holders got P08/P17, others avoided them: {r.assignment}"

def t_sizes():
    lot, sc = _fresh(2); vs = vehicles_from(sc[2]); r = solve(lot, vs)
    big = [v.plate for v in vs if v.size == "large"]
    ok = r.assignment and all(lot.size_of(r.assignment[p]) == "large" for p in big) and r.backtracks > 0
    return bool(ok), f"vans in large spaces after {r.backtracks} backtracks"

def t_blocked():
    lot, _ = _fresh(); before = ucs(lot, "E", "P05")
    lot.set_blocked("A2-A3"); after = ucs(lot, "E", "P05")
    ok = after.found and "A2-A3" not in {f"{a}-{b}" for a, b in zip(after.path, after.path[1:])} \
         and after.cost >= before.cost and after.path != before.path
    return ok, f"cost {before.cost} -> {after.cost}, path rerouted: {' > '.join(after.path)}"

def t_unreachable():
    lot, _ = _fresh(); lot.set_blocked("E-B1")
    r = astar(lot, "E", "P05"); s = solve(lot, [Vehicle("X-1")])
    return (not r.found) and s.assignment is None, "entrance blocked -> no route, CSP finds no reachable space"

def t_batch():
    lot, sc = _fresh(4); vs = vehicles_from(sc[4]); r = solve(lot, vs)
    h = hill_climb(lot, vs, r.assignment)
    distinct = len(set(h.assignment.values())) == len(vs)
    legal = all(lot.check(v, h.assignment[v.plate], ignore_occupancy=False)[0] for v in vs)
    return distinct and legal and h.final_cost < h.initial_cost, f"cost {h.initial_cost} -> {h.final_cost}"

def t_invalid_leave():
    lot, _ = _fresh()
    try: lot.leave("GHOST-1")
    except ParkingError as e: return True, f"rejected: {e}"
    return False, "no error raised"

def t_double_park():
    lot, _ = _fresh(); lot.park("A-1", "P02")
    try: lot.park("B-1", "P02")
    except ParkingError as e: return True, f"rejected: {e}"
    return False, "no error raised"

def t_astar_optimal():
    lot, _ = _fresh()
    ok = all(abs(astar(lot, "E", s).cost - ucs(lot, "E", s).cost) < 1e-6 for s in lot.spaces)
    return ok, "A* cost equals UCS cost for every space (heuristic is admissible)"

def t_bfs_not_cheapest():
    lot, _ = _fresh(); b, u = bfs(lot, "E", "P05"), ucs(lot, "E", "P05")
    return b.cost > u.cost, f"BFS {b.cost} m vs UCS {u.cost} m (BFS minimises hops, not metres)"

TESTS = [("No compatible space available", t_no_compatible), ("Reserved space handling", t_reserved),
         ("Different vehicle sizes (+backtracking)", t_sizes), ("Blocked aisle with reroute", t_blocked),
         ("Unreachable lot (entrance blocked)", t_unreachable), ("Multiple vehicles arriving together", t_batch),
         ("Invalid input: vehicle not parked tries to leave", t_invalid_leave),
         ("Invalid input: parking in an occupied space", t_double_park),
         ("A* is optimal (= UCS)", t_astar_optimal), ("BFS is not cost-optimal", t_bfs_not_cheapest)]


def run_all():
    out = []
    for name, fn in TESTS:
        try: ok, detail = fn()
        except Exception as e: ok, detail = False, f"exception: {e!r}"
        out.append((name, bool(ok), detail))
    return out
