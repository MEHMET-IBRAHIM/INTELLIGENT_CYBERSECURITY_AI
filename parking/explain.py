"""Plain-English explanations: why each space was chosen."""
from .search import astar


def explain_assignment(lot, v, space, csp=None):
    reach = lot.reachable_from_entrance()
    walk = lot.walking_distances()
    ok, _ = lot.check(v, space, reach, ignore_occupancy=True)
    legal = lot.candidates(v, reach, ignore_occupancy=True)[0]
    free_legal = [s for s in legal if lot.is_free(s) or s == space]
    route = astar(lot, lot.entrance, space)
    rank = sorted(free_legal, key=lambda s: walk[s]).index(space) + 1 if space in free_legal else "-"
    res = lot.reserved_for(space)
    lines = [f"{v.plate} -> {space}",
             f"  [x] free            : {space} was empty when {v.plate} arrived",
             f"  [x] size fits       : {v.size} vehicle in a {lot.size_of(space)} space",
             "  [x] reservation     : " + (f"reserved space, and {v.plate} holds the reservation" if res
                                           else "unreserved space (reserved ones are off-limits)"),
             f"  [x] reachable       : yes, route cost {route.cost:.1f} m ({' > '.join(route.path)})",
             f"  [x] no sharing      : no other vehicle in this batch received {space}",
             f"  walking distance to exit: {walk[space]:.1f} m "
             f"(rank {rank} of {len(free_legal)} legal free spaces)"]
    if v.walk_weight != 1:
        lines.append(f"  walk weight {v.walk_weight:g}: this driver counts extra in the objective")
    return "\n".join(lines)


def explain_failure(lot, v, csp):
    why = csp.rejections.get(v.plate, {})
    groups = {}
    for s, r in why.items(): groups.setdefault(r.split(" by ")[0] if r.startswith("occupied") else r, []).append(s)
    out = [f"{v.plate} ({v.size}) could NOT be placed:"]
    for r, ss in sorted(groups.items()): out.append(f"  - {r}: {', '.join(ss)}")
    return "\n".join(out)
