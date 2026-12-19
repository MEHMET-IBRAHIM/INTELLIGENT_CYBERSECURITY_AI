"""Lot model: graph (nodes, weighted aisles) + space attributes + occupancy updates."""
import heapq, json, math, os
from dataclasses import dataclass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")


class ParkingError(Exception):
    """Raised for invalid operations (bad park/leave requests, unknown ids...)."""


@dataclass
class Vehicle:
    plate: str
    size: str = "small"            # "small" | "large"
    reservation: str = None        # id of a reserved space this driver holds
    walk_weight: float = 1.0       # >1 = should walk less (elderly, luggage...). Objective = sum(weight*walk)

    def label(self):
        r = f", reserved {self.reservation}" if self.reservation else ""
        return f"{self.plate} ({self.size}{r})"


@dataclass
class Edge:
    a: str
    b: str
    weight: float
    factor: float = 1.0
    kind: str = "aisle"            # "aisle" | "stall" (stall links cannot be blocked)
    blocked: bool = False

    @property
    def key(self):
        return f"{self.a}-{self.b}"


class Lot:
    def __init__(self, data):
        self.mpu = data["meters_per_unit"]
        self.small_may_use_large = data.get("small_may_use_large", True)
        self.nodes = data["nodes"]                       # name -> dict(kind,x,y,...)
        self.edges = {}
        self._adj = {n: [] for n in self.nodes}
        for e in data["edges"]:
            ed = Edge(e["a"], e["b"], e["weight"], e.get("factor", 1.0), e.get("kind", "aisle"))
            self.edges[ed.key] = ed
            self._adj[ed.a].append((ed.b, ed))
            self._adj[ed.b].append((ed.a, ed))
        self.entrance = next(n for n, d in self.nodes.items() if d["kind"] == "entrance")
        self.exit = next(n for n, d in self.nodes.items() if d["kind"] == "exit")
        self.spaces = sorted(n for n, d in self.nodes.items() if d["kind"] == "space")
        self.occupied = {}                               # space -> plate
        self.parked = {}                                 # plate -> space

    # ---------- loading / resetting ----------
    @classmethod
    def load(cls, path=None):
        with open(path or os.path.join(DATA, "lot.json")) as f:
            return cls(json.load(f))

    def reset(self):
        self.occupied.clear(); self.parked.clear()
        for e in self.edges.values():
            e.blocked = False

    def apply_scenario(self, sc):
        self.reset()
        for sp, plate in sc.get("occupied", {}).items():
            self.park(plate, sp)
        for key in sc.get("blocked", []):
            self.set_blocked(key, True)

    # ---------- space attributes ----------
    def size_of(self, s): return self.nodes[s]["size"]
    def reserved_for(self, s): return self.nodes[s].get("reserved_for")
    def is_free(self, s): return s not in self.occupied
    def xy(self, n): return self.nodes[n]["x"], self.nodes[n]["y"]

    # ---------- graph ----------
    def find_edge(self, key):
        if key in self.edges: return self.edges[key]
        a, _, b = key.partition("-")
        if f"{b}-{a}" in self.edges: return self.edges[f"{b}-{a}"]
        raise ParkingError(f"unknown aisle '{key}'")

    def set_blocked(self, key, blocked=True):
        e = self.find_edge(key)
        if e.kind == "stall":
            raise ParkingError("stall links cannot be blocked")
        e.blocked = blocked

    def blocked_edges(self):
        return [e.key for e in self.edges.values() if e.blocked]

    def neighbors(self, n):
        """Open neighbours only: blocked aisles are removed from the graph before searching."""
        return [(m, e.weight) for m, e in self._adj[n] if not e.blocked]

    def heuristic(self, n, goal):
        """Straight-line distance in metres. Admissible: every aisle weight >= its straight length."""
        (x1, y1), (x2, y2) = self.xy(n), self.xy(goal)
        return math.hypot(x1 - x2, y1 - y2) * self.mpu

    def dijkstra(self, source):
        dist, pq = {source: 0.0}, [(0.0, source)]
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist[u]: continue
            for v, w in self.neighbors(u):
                if d + w < dist.get(v, 1e18):
                    dist[v] = d + w; heapq.heappush(pq, (d + w, v))
        return dist

    def reachable_from_entrance(self): return self.dijkstra(self.entrance)
    def walking_distances(self):
        """Walking distance from every node to the pedestrian exit."""
        return self.dijkstra(self.exit)

    # ---------- constraints for ONE vehicle / ONE space ----------
    def check(self, v, s, reach=None, ignore_occupancy=False):
        """Return (ok, reason). Hard constraints 1-3 of the CSP + reachability."""
        reach = self.reachable_from_entrance() if reach is None else reach
        if not ignore_occupancy and not self.is_free(s):
            return False, f"occupied by {self.occupied[s]}"
        if v.size == "large" and self.size_of(s) == "small":
            return False, "too small for a large vehicle"
        if v.size == "small" and self.size_of(s) == "large" and not self.small_may_use_large:
            return False, "large space not allowed for small vehicle"
        r = self.reserved_for(s)
        if r and r != v.plate:
            return False, f"reserved for {r}"
        if s not in reach:
            return False, "unreachable (aisle blocked)"
        return True, "ok"

    def candidates(self, v, reach=None, ignore_occupancy=False):
        """Domain of a vehicle -> (list of spaces, {space: reason it was rejected}).
        A driver holding a valid reservation gets exactly that space."""
        reach = self.reachable_from_entrance() if reach is None else reach
        ok, why = [], {}
        for s in self.spaces:
            good, reason = self.check(v, s, reach, ignore_occupancy)
            (ok.append(s) if good else why.__setitem__(s, reason))
        if v.reservation in ok:
            for s in ok:
                if s != v.reservation: why[s] = f"driver holds reservation {v.reservation}"
            ok = [v.reservation]
        return ok, why

    # ---------- state updates ----------
    def park(self, plate, space):
        if space not in self.spaces: raise ParkingError(f"unknown space '{space}'")
        if plate in self.parked: raise ParkingError(f"{plate} is already parked in {self.parked[plate]}")
        if space in self.occupied: raise ParkingError(f"{space} is occupied by {self.occupied[space]}")
        self.occupied[space] = plate; self.parked[plate] = space

    def leave(self, plate):
        if plate not in self.parked:
            raise ParkingError(f"{plate} is not parked here - cannot leave")
        space = self.parked.pop(plate); del self.occupied[space]
        return space

    def free_count(self): return len(self.spaces) - len(self.occupied)


def load_scenarios(path=None):
    with open(path or os.path.join(DATA, "scenarios.json")) as f:
        return json.load(f)


def vehicles_from(sc):
    return [Vehicle(**v) for v in sc["vehicles"]]
