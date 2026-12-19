"""Batch optimisation. Objective = sum over vehicles of walk_weight * walking distance
(space -> pedestrian exit).  With every weight = 1 this is the plain TOTAL WALKING DISTANCE.

Why weights? Swapping two vehicles never changes a plain sum (same two spaces stay used), so
swaps only matter when drivers differ in how much walking they can tolerate (walk_weight).
Moving a vehicle to a free, closer space always helps both ways.

Hill Climbing (swap / move), Genetic Algorithm (comparison), Hungarian (exact reference)."""
import random
from dataclasses import dataclass, field


@dataclass
class OptResult:
    name: str
    assignment: dict
    initial_cost: float
    final_cost: float
    history: list = field(default_factory=list)   # best cost per iteration / generation
    moves: list = field(default_factory=list)     # human-readable improvement steps
    iterations: int = 0


def cost_of(assign, vehicles, walk):
    w = {v.plate: v.walk_weight for v in vehicles}
    return round(sum(w[p] * walk[s] for p, s in assign.items()), 2)


def plain_walk(assign, walk):
    return round(sum(walk[s] for s in assign.values()), 2)


def domains(lot, vehicles):
    reach = lot.reachable_from_entrance()
    return {v.plate: set(lot.candidates(v, reach)[0]) for v in vehicles}


def hill_climb(lot, vehicles, start, allow_move=True, max_iter=500):
    """Steepest-descent hill climbing. Neighbours: SWAP two vehicles' spaces (both must stay
    legal); if allow_move, also MOVE one vehicle to an unused legal space.
    Stops at a local optimum (no neighbour is better)."""
    walk, dom = lot.walking_distances(), domains(lot, vehicles)
    W = {v.plate: v.walk_weight for v in vehicles}
    plates, cur = [v.plate for v in vehicles], dict(start)
    c0 = cost_of(cur, vehicles, walk)
    res = OptResult("Hill Climbing", dict(cur), c0, c0, [c0])
    for it in range(1, max_iter + 1):
        best, best_gain, desc = None, 1e-9, ""
        for i, p in enumerate(plates):
            for q in plates[i + 1:]:
                sp, sq = cur[p], cur[q]
                if sq in dom[p] and sp in dom[q]:
                    gain = W[p] * walk[sp] + W[q] * walk[sq] - W[p] * walk[sq] - W[q] * walk[sp]
                    if gain > best_gain:
                        best_gain, best = gain, ("swap", p, q)
                        desc = (f"swap {p} <-> {q}: {sp} <-> {sq}  (weighted cost -{gain:.1f})")
            if allow_move:
                used = set(cur.values())
                for s in dom[p] - used:
                    gain = W[p] * (walk[cur[p]] - walk[s])
                    if gain > best_gain:
                        best_gain, best = gain, ("move", p, s)
                        desc = f"move {p}: {cur[p]} -> {s}  (weighted cost -{gain:.1f})"
        if best is None: break
        if best[0] == "swap": cur[best[1]], cur[best[2]] = cur[best[2]], cur[best[1]]
        else: cur[best[1]] = best[2]
        res.history.append(cost_of(cur, vehicles, walk)); res.moves.append(desc); res.iterations = it
    res.assignment, res.final_cost = cur, cost_of(cur, vehicles, walk)
    return res


def genetic(lot, vehicles, start, pop_size=40, generations=30, seed=1):
    rnd = random.Random(seed)
    walk, dom = lot.walking_distances(), domains(lot, vehicles)
    plates = [v.plate for v in vehicles]
    fit = lambda a: cost_of(a, vehicles, walk)

    def random_individual():
        for _ in range(50):
            a, used = {}, set()
            for p in sorted(plates, key=lambda p: len(dom[p])):
                opts = list(dom[p] - used)
                if not opts: break
                a[p] = rnd.choice(opts); used.add(a[p])
            if len(a) == len(plates): return a
        return dict(start)

    def repair(child, fallback):
        seen, out = set(), {}
        for p in plates:
            if child[p] not in seen: out[p] = child[p]; seen.add(child[p])
        for p in plates:
            if p not in out:
                opts = list(dom[p] - seen)
                if not opts: return dict(fallback)
                out[p] = rnd.choice(opts); seen.add(out[p])
        return out

    def mutate(a):
        a = dict(a)
        p = rnd.choice(plates); used = set(a.values()); opts = list(dom[p] - used)
        if opts and rnd.random() < 0.6: a[p] = rnd.choice(opts)
        else:
            q = rnd.choice(plates)
            if a[q] in dom[p] and a[p] in dom[q]: a[p], a[q] = a[q], a[p]
        return a

    pop = [dict(start)] + [random_individual() for _ in range(pop_size - 1)]
    c0 = fit(start)
    res = OptResult("Genetic Algorithm", dict(start), c0, c0, [])
    for g in range(generations):
        pop.sort(key=fit); res.history.append(fit(pop[0]))
        nxt = pop[:2]
        while len(nxt) < pop_size:
            pa = min(rnd.sample(pop, 3), key=fit); pb = min(rnd.sample(pop, 3), key=fit)
            child = repair({p: (pa if rnd.random() < .5 else pb)[p] for p in plates}, pa)
            if rnd.random() < 0.3: child = mutate(child)
            nxt.append(child)
        pop = nxt
    pop.sort(key=fit)
    res.assignment, res.final_cost, res.iterations = pop[0], fit(pop[0]), generations
    return res


def optimal(lot, vehicles):
    """Exact optimum via the Hungarian algorithm (assignment problem). Reference only."""
    walk, dom = lot.walking_distances(), domains(lot, vehicles)
    free = sorted(set().union(*dom.values()))
    n, m, INF = len(vehicles), len(free), 1e6
    a = [[0] * (m + 1)] + [[0] + [v.walk_weight * walk[s] if s in dom[v.plate] else INF for s in free]
                           for v in vehicles]
    u, v_, p, way = [0] * (n + 1), [0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0, minv, used = i, 0, [float("inf")] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True; i0, delta, j1 = p[j0], float("inf"), 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = a[i0][j] - u[i0] - v_[j]
                    if cur < minv[j]: minv[j], way[j] = cur, j0
                    if minv[j] < delta: delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]: u[p[j]] += delta; v_[j] -= delta
                else: minv[j] -= delta
            j0 = j1
            if p[j0] == 0: break
        while j0:
            p[j0] = p[way[j0]]; j0 = way[j0]
    assign = {vehicles[p[j] - 1].plate: free[j - 1] for j in range(1, m + 1) if p[j]}
    if any(s not in dom[pl] for pl, s in assign.items()): return None
    return OptResult("Optimal (Hungarian)", assign, 0, cost_of(assign, vehicles, walk))
