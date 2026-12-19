"""Evaluation: UCS vs A* vs BFS (path cost, nodes expanded, runtime) and walking distance before/after."""
import csv, os, time
from .search import ALGOS
from .model import ROOT


def benchmark(lot, repeats=100):
    """Entrance -> every reachable space. Returns one row per algorithm."""
    reach = lot.reachable_from_entrance()
    goals = [s for s in lot.spaces if s in reach]
    opt = {g: ALGOS["UCS"](lot, lot.entrance, g).cost for g in goals}
    rows = []
    for name, fn in ALGOS.items():
        cost = exp = hit = 0
        t0 = time.perf_counter()
        for _ in range(repeats):
            for g in goals: fn(lot, lot.entrance, g)
        ms = (time.perf_counter() - t0) * 1e3 / (repeats * len(goals))
        for g in goals:
            r = fn(lot, lot.entrance, g)
            cost += r.cost; exp += r.expanded; hit += abs(r.cost - opt[g]) < 1e-6
        n = len(goals)
        rows.append(dict(algorithm=name, avg_path_cost_m=round(cost / n, 2), avg_nodes_expanded=round(exp / n, 2),
                         avg_runtime_ms=round(ms, 4), optimal_paths=f"{hit}/{n}"))
    return rows


def save_csv(rows, name="benchmark.csv"):
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    path = os.path.join(ROOT, "results", name)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    return path


def format_rows(rows):
    cols = list(rows[0])
    widths = [max(len(c), *(len(str(r[c])) for r in rows)) for c in cols]
    line = lambda vals: "  ".join(str(v).ljust(w) for v, w in zip(vals, widths))
    return "\n".join([line(cols), line(["-" * w for w in widths])] + [line([r[c] for c in cols]) for r in rows])
