"""Navigation: BFS (hops), UCS (cheapest), A* (cheapest + straight-line heuristic)."""
import heapq, itertools, time
from collections import deque
from dataclasses import dataclass, field


@dataclass
class SearchResult:
    algo: str
    found: bool
    path: list = field(default_factory=list)
    cost: float = 0.0                 # true weighted cost of the returned path (metres)
    expanded: int = 0
    runtime_ms: float = 0.0
    order: list = field(default_factory=list)   # expansion order: dict(node,g,h,f)

    @property
    def hops(self): return max(len(self.path) - 1, 0)


def path_cost(lot, path):
    return round(sum(next(w for m, w in lot.neighbors(a) if m == b) for a, b in zip(path, path[1:])), 2)


def _rebuild(parent, goal):
    p = [goal]
    while parent[p[-1]] is not None: p.append(parent[p[-1]])
    return p[::-1]


def bfs(lot, start, goal):
    t0 = time.perf_counter()
    parent, q, order, seen = {start: None}, deque([start]), [], {start}
    while q:
        u = q.popleft()
        order.append(dict(node=u, g=len(_rebuild(parent, u)) - 1, h=0, f=0))
        if u == goal:
            p = _rebuild(parent, u)
            return SearchResult("BFS", True, p, path_cost(lot, p), len(order), (time.perf_counter() - t0) * 1e3, order)
        for v, _ in lot.neighbors(u):
            if v not in seen:
                seen.add(v); parent[v] = u; q.append(v)
    return SearchResult("BFS", False, [], 0, len(order), (time.perf_counter() - t0) * 1e3, order)


def _best_first(lot, start, goal, use_h, name):
    t0 = time.perf_counter()
    tie = itertools.count()
    h = (lambda n: lot.heuristic(n, goal)) if use_h else (lambda n: 0.0)
    g, parent, order, closed = {start: 0.0}, {start: None}, [], set()
    pq = [(h(start), next(tie), start)]
    while pq:
        f, _, u = heapq.heappop(pq)
        if u in closed: continue
        closed.add(u)
        order.append(dict(node=u, g=round(g[u], 1), h=round(h(u), 1), f=round(g[u] + h(u), 1)))
        if u == goal:
            p = _rebuild(parent, u)
            return SearchResult(name, True, p, round(g[u], 2), len(order), (time.perf_counter() - t0) * 1e3, order)
        for v, w in lot.neighbors(u):
            if g[u] + w < g.get(v, 1e18):
                g[v] = g[u] + w; parent[v] = u
                heapq.heappush(pq, (g[v] + h(v), next(tie), v))
    return SearchResult(name, False, [], 0, len(order), (time.perf_counter() - t0) * 1e3, order)


def ucs(lot, start, goal): return _best_first(lot, start, goal, False, "UCS")
def astar(lot, start, goal): return _best_first(lot, start, goal, True, "A*")

ALGOS = {"BFS": bfs, "UCS": ucs, "A*": astar}
