"""Space allocation as a CSP solved by backtracking (with a full step trace for explanation).

Variables : arriving vehicles
Domains   : spaces that are free, fit the size, respect reservations and are reachable
Constraint: all-different (no two vehicles share a space)
"""
from dataclasses import dataclass, field

MAX_TRACE = 4000


@dataclass
class CSPResult:
    assignment: dict = None                 # plate -> space (None if no solution)
    trace: list = field(default_factory=list)
    nodes: int = 0                          # assignments tried
    backtracks: int = 0
    domains: dict = field(default_factory=dict)      # plate -> candidate list
    rejections: dict = field(default_factory=dict)   # plate -> {space: reason}
    failed_vehicles: list = field(default_factory=list)


def solve(lot, vehicles, value_order="id", mrv=False):
    """value_order: 'id' (P01, P02...) or 'nearest' (closest to pedestrian exit first).
    mrv: pick the vehicle with the fewest remaining legal spaces first."""
    reach = lot.reachable_from_entrance()
    walk = lot.walking_distances()
    res = CSPResult()
    for v in vehicles:
        dom, why = lot.candidates(v, reach)
        if value_order == "nearest":
            dom = sorted(dom, key=lambda s: walk.get(s, 1e9))
        res.domains[v.plate], res.rejections[v.plate] = dom, why
        if not dom:
            res.failed_vehicles.append(v.plate)

    def log(kind, v, s=None, note="", depth=0):
        if len(res.trace) < MAX_TRACE:
            res.trace.append(dict(kind=kind, vehicle=v, space=s, note=note, depth=depth))

    if res.failed_vehicles:                      # empty domain -> immediate failure
        for p in res.failed_vehicles:
            log("fail", p, None, "no compatible space: " + "; ".join(
                sorted({r for r in res.rejections[p].values()})[:4]))
        return res

    assign, taken = {}, {}

    def pick(remaining):
        if not mrv: return remaining[0]
        return min(remaining, key=lambda v: sum(1 for s in res.domains[v.plate] if s not in taken))

    def bt(remaining, depth):
        if not remaining:
            return True
        v = pick(remaining)
        rest = [x for x in remaining if x is not v]
        for s in res.domains[v.plate]:
            res.nodes += 1
            if s in taken:
                log("reject", v.plate, s, f"already taken by {taken[s]}", depth); continue
            log("try", v.plate, s, "", depth)
            assign[v.plate] = s; taken[s] = v.plate
            log("assign", v.plate, s, "constraints satisfied", depth)
            if bt(rest, depth + 1):
                return True
            del assign[v.plate]; del taken[s]
            res.backtracks += 1
            log("backtrack", v.plate, s, "dead end deeper in the tree - undo", depth)
        return False

    if bt(list(vehicles), 0):
        res.assignment = dict(assign)
        log("solution", "-", None, f"{len(assign)} vehicles placed", 0)
    else:
        log("fail", "-", None, "no assignment satisfies all constraints together", 0)
    return res
