"""Generates data/lot.json (synthetic parking lot). Run: python tools/make_lot.py"""
import json, math, os

M = 5.0  # metres per layout unit
nodes, edges = {}, []

def node(name, kind, x, y, **kw):
    nodes[name] = dict(kind=kind, x=x, y=y, **kw)

def edge(a, b, factor=1.0, kind="aisle"):
    d = math.hypot(nodes[a]["x"] - nodes[b]["x"], nodes[a]["y"] - nodes[b]["y"]) * M
    edges.append(dict(a=a, b=b, weight=round(d * factor, 1), factor=factor, kind=kind))

node("E", "entrance", 0, 3)
node("X", "exit", 10, 3)
xs = {1: 2, 2: 5, 3: 8}
for i, x in xs.items():
    node(f"A{i}", "junction", x, 1)
    node(f"B{i}", "junction", x, 3)
    node(f"C{i}", "junction", x, 5)

# aisles (factor > 1 = congested / speed bumps / pedestrian crossing)
edge("E", "B1"); edge("B3", "X")
edge("B1", "B2", 2.0); edge("B2", "B3", 2.0)          # busy middle lane
edge("A1", "A2"); edge("A2", "A3"); edge("C1", "C2"); edge("C2", "C3", 1.5)
for i in (1, 2, 3):
    edge(f"B{i}", f"A{i}"); edge(f"B{i}", f"C{i}", 1.3 if i == 2 else 1.0)

large = {"P01", "P06", "P07", "P12", "P13", "P18"}
reserved = {"P08": "VIP-777", "P17": "DOC-100"}
n = 0
def stalls(junction, y, dy_label):
    global n
    for dx in (-0.6, 0.6):
        n += 1
        pid = f"P{n:02d}"
        node(pid, "space", xs[int(junction[1])] + dx, y,
             size="large" if pid in large else "small",
             reserved_for=reserved.get(pid))
        edge(junction, pid, 1.0, "stall")

for j in ("A1", "A2", "A3"): stalls(j, 0.3, 0)
for j in ("B1", "B2", "B3"): stalls(j, 2.35, 0)
for j in ("C1", "C2", "C3"): stalls(j, 5.7, 0)

os.makedirs("data", exist_ok=True)
json.dump(dict(meters_per_unit=M, small_may_use_large=True, nodes=nodes, edges=edges),
          open("data/lot.json", "w"), indent=1)
print(len(nodes), "nodes,", len(edges), "edges")
