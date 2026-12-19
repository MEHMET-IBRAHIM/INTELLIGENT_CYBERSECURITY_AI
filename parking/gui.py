"""Tkinter demo UI. Click an aisle = block/unblock. Click a space = choose navigation target.
Right-click a space = toggle occupied. Everything the proposal describes can be run and watched here."""
import math, tkinter as tk
from tkinter import ttk, scrolledtext
from .model import Lot, Vehicle, ParkingError, load_scenarios, vehicles_from
from .csp import solve
from .search import ALGOS
from .optimize import hill_climb, genetic, optimal, cost_of, plain_walk
from .explain import explain_assignment, explain_failure
from .evaluate import benchmark, save_csv
from .testcases import run_all

SC, OX, OY = 64, 50, 40            # pixels per layout unit, canvas offset
CW, CH = 740, 450
COL = dict(free_s="#d8f0d8", free_l="#cfe6f7", occ="#c9c9c9", aisle="#9aa5b1", busy="#e3a65f",
           blocked="#d63031", try_="#ffe066", rej="#ff9b9b", back="#ffb347", ok="#58d68d",
           BFS="#3b82f6", UCS="#16a34a", **{"A*": "#ef4444"})


def make_tree(parent, cols, widths, height=6):
    t = ttk.Treeview(parent, columns=cols, show="headings", height=height)
    for c, w in zip(cols, widths):
        t.heading(c, text=c); t.column(c, width=w, anchor="w", stretch=(c == cols[-1]))
    return t


class App:
    def __init__(self, root):
        self.root = root; root.title("Smart Parking Allocation and Navigation - AI Demo")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(1290, sw - 20)}x{min(800, sh - 90)}+0+0"); root.minsize(900, 560)
        self.sc, self.cw, self.ch = SC, CW, CH
        self.lot, self.scenarios = Lot.load(), load_scenarios()
        self.vehicles, self.csp, self.trace, self.tidx = [], None, [], -1
        self.opt_runs, self.job = {}, None
        self.vis = self.empty_vis()
        self.build_ui(); self.load_scenario(0)

    # ------------------------------------------------------------------ layout
    def build_ui(self):
        top = ttk.Frame(self.root, padding=4); top.pack(fill="x")
        ttk.Label(top, text="Scenario:").pack(side="left")
        self.sc_var = tk.StringVar()
        cb = ttk.Combobox(top, textvariable=self.sc_var, state="readonly", width=38,
                          values=[s["name"] for s in self.scenarios]); cb.pack(side="left", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self.load_scenario(cb.current()))
        ttk.Button(top, text="Reload / reset", command=lambda: self.load_scenario(cb.current())).pack(side="left")
        self.desc = ttk.Label(top, text="", foreground="#444", wraplength=640, justify="left"); self.desc.pack(side="left", padx=10)

        main = ttk.Frame(self.root); main.pack(fill="both", expand=True)
        left = ttk.Frame(main); left.pack(side="left", fill="both", expand=True)
        self.cv = tk.Canvas(left, width=500, height=300, bg="white", highlightthickness=1, highlightbackground="#bbb")
        self.cv.pack(padx=4, fill="both", expand=True)
        self.cv.bind("<Configure>", self.on_resize)
        self.cv.bind("<Button-1>", self.on_click); self.cv.bind("<Button-3>", self.on_rclick)
        self.cv.bind("<Button-2>", self.on_rclick)
        self.hint = ttk.Label(left, foreground="#555", text="Click an aisle: block/unblock  |  click a space: set navigation "
                              "target  |  right-click a space: toggle occupied")
        self.hint.pack(anchor="w", padx=6)
        self.logbox = scrolledtext.ScrolledText(left, height=7, font=("Consolas", 9), wrap="word")
        self.logbox.pack(fill="x", padx=4, pady=4)

        right = ttk.Frame(main, width=470); right.pack(side="right", fill="y", padx=4); right.pack_propagate(False)
        vf = ttk.LabelFrame(right, text="Arriving vehicles (CSP variables)"); vf.pack(fill="x")
        self.vtree = make_tree(vf, ("plate", "size", "reserved", "walk wt"), (110, 70, 80, 70), 5)
        self.vtree.pack(fill="x", padx=4, pady=2)
        row = ttk.Frame(vf); row.pack(fill="x", padx=4, pady=2)
        self.e_plate, self.e_size, self.e_res, self.e_w = tk.StringVar(), tk.StringVar(value="small"), tk.StringVar(), tk.StringVar(value="1")
        ttk.Entry(row, textvariable=self.e_plate, width=9).pack(side="left")
        ttk.Combobox(row, textvariable=self.e_size, values=["small", "large"], width=6, state="readonly").pack(side="left", padx=2)
        res_vals = [""] + [s for s in self.lot.spaces if self.lot.reserved_for(s)]
        ttk.Combobox(row, textvariable=self.e_res, values=res_vals, width=5, state="readonly").pack(side="left")
        ttk.Spinbox(row, textvariable=self.e_w, from_=1, to=5, width=3).pack(side="left", padx=2)
        ttk.Button(row, text="Add", width=5, command=self.add_vehicle).pack(side="left")
        ttk.Button(row, text="Remove", width=7, command=self.remove_vehicle).pack(side="left")

        self.nb = ttk.Notebook(right); self.nb.pack(fill="both", expand=True, pady=4)
        self.tab_lot(); self.tab_csp(); self.tab_nav(); self.tab_opt(); self.tab_eval(); self.tab_tests()

    # ------------------------------------------------------------------ tabs
    def tab_lot(self):
        f = ttk.Frame(self.nb, padding=6); self.nb.add(f, text="0 Lot")
        ttk.Label(f, wraplength=430, justify="left", text=
                  "Step 5 of the proposal: update occupancy when a vehicle parks or leaves. "
                  "Invalid requests are rejected with a message (see log).").pack(anchor="w")
        r = ttk.Frame(f); r.pack(fill="x", pady=6)
        self.p_plate, self.p_space = tk.StringVar(), tk.StringVar()
        ttk.Entry(r, textvariable=self.p_plate, width=12).pack(side="left")
        ttk.Combobox(r, textvariable=self.p_space, values=self.lot.spaces, width=6).pack(side="left", padx=4)
        ttk.Button(r, text="Park", command=self.manual_park).pack(side="left")
        ttk.Button(r, text="Leave", command=self.manual_leave).pack(side="left", padx=4)
        ttk.Button(f, text="Unblock all aisles", command=self.unblock_all).pack(anchor="w")
        self.occ_tree = make_tree(f, ("space", "plate"), (80, 200), 10); self.occ_tree.pack(fill="x", pady=6)

    def tab_csp(self):
        f = ttk.Frame(self.nb, padding=6); self.nb.add(f, text="1 CSP")
        ttk.Label(f, wraplength=440, justify="left", text="Backtracking assigns each vehicle a space. Hard constraints: "
                  "free, fits size, respects reservation, reachable, no sharing. Step through the search tree.").pack(anchor="w")
        o = ttk.Frame(f); o.pack(fill="x", pady=4)
        self.order_var, self.mrv_var = tk.StringVar(value="id"), tk.BooleanVar()
        ttk.Label(o, text="Value order:").pack(side="left")
        ttk.Combobox(o, textvariable=self.order_var, values=["id", "nearest"], width=8, state="readonly").pack(side="left", padx=3)
        ttk.Checkbutton(o, text="MRV (fewest options first)", variable=self.mrv_var).pack(side="left", padx=6)
        b = ttk.Frame(f); b.pack(fill="x")
        for t, c in (("Run CSP", self.run_csp), ("< Step", lambda: self.step_trace(-1)), ("Step >", lambda: self.step_trace(1)),
                     ("Play", self.play_trace), ("Park all", self.park_all)):
            ttk.Button(b, text=t, command=c, width=9).pack(side="left", padx=1)
        self.csp_info = ttk.Label(f, text="", foreground="#0a5"); self.csp_info.pack(anchor="w", pady=3)
        self.trace_list = tk.Listbox(f, height=14, font=("Consolas", 9)); self.trace_list.pack(fill="both", expand=True)
        self.trace_list.bind("<<ListboxSelect>>", lambda e: self.goto_trace(self.trace_list.curselection()))
        leg = ttk.Label(f, foreground="#555", text="yellow=trying  red=rejected  orange=backtrack  green=assigned")
        leg.pack(anchor="w")

    def tab_nav(self):
        f = ttk.Frame(self.nb, padding=6); self.nb.add(f, text="2 Navigate")
        ttk.Label(f, wraplength=440, justify="left", text="Route from the entrance to a space. Blocked aisles are removed "
                  "before searching. BFS = fewest hops, UCS = cheapest, A* = cheapest + straight-line heuristic.").pack(anchor="w")
        r = ttk.Frame(f); r.pack(fill="x", pady=4)
        self.target = tk.StringVar(value="P05")
        ttk.Label(r, text="Target:").pack(side="left")
        ttk.Combobox(r, textvariable=self.target, values=self.lot.spaces, width=6).pack(side="left", padx=3)
        self.algo = tk.StringVar(value="A*")
        for a in ("BFS", "UCS", "A*"): ttk.Radiobutton(r, text=a, variable=self.algo, value=a).pack(side="left", padx=3)
        r2 = ttk.Frame(f); r2.pack(fill="x")
        ttk.Button(r2, text="Run & animate", command=self.run_nav).pack(side="left")
        ttk.Button(r2, text="Compare all 3", command=self.compare_nav).pack(side="left", padx=4)
        ttk.Button(r2, text="Drive car", command=self.drive).pack(side="left")
        ttk.Label(r2, text=" speed").pack(side="left")
        self.speed = tk.Scale(r2, from_=1, to=10, orient="horizontal", length=90); self.speed.set(6); self.speed.pack(side="left")
        self.nav_tree = make_tree(f, ("algo", "cost m", "hops", "expanded", "ms"), (60, 70, 50, 70, 70), 4)
        self.nav_tree.pack(fill="x", pady=6)
        ttk.Label(f, foreground="#555", wraplength=440, text="Compare view: BFS = thick blue, UCS = green, A* = thin red (drawn on top "
                  "of each other). Expansion order, g, h and f values are printed in the log.").pack(anchor="w")

    def tab_opt(self):
        f = ttk.Frame(self.nb, padding=6); self.nb.add(f, text="3 Optimize")
        ttk.Label(f, wraplength=440, justify="left", text="Batch arrivals: CSP gives a VALID plan; Hill Climbing improves "
                  "total (weighted) walking distance to the pedestrian exit. Click a row to show that plan on the lot.").pack(anchor="w")
        ttk.Button(f, text="Run CSP -> Hill Climbing -> GA -> optimum", command=self.run_opt).pack(anchor="w", pady=4)
        self.opt_tree = make_tree(f, ("method", "weighted", "walk m", "iters"), (200, 70, 70, 50), 5)
        self.opt_tree.pack(fill="x"); self.opt_tree.bind("<<TreeviewSelect>>", self.show_opt_row)
        self.chart = tk.Canvas(f, height=170, bg="white", highlightthickness=1, highlightbackground="#ccc")
        self.chart.pack(fill="x", pady=6)

    def tab_eval(self):
        f = ttk.Frame(self.nb, padding=6); self.nb.add(f, text="4 Evaluate")
        ttk.Label(f, wraplength=440, text="Entrance -> every reachable space, using the CURRENT lot state "
                  "(blocked aisles included).").pack(anchor="w")
        r = ttk.Frame(f); r.pack(fill="x", pady=4)
        ttk.Button(r, text="Run benchmark", command=self.run_eval).pack(side="left")
        ttk.Button(r, text="Save CSV", command=self.save_eval).pack(side="left", padx=4)
        self.eval_tree = make_tree(f, ("algo", "avg cost m", "avg expanded", "avg ms", "optimal"), (55, 80, 90, 65, 65), 4)
        self.eval_tree.pack(fill="x"); self.eval_rows = None
        self.ev_chart = tk.Canvas(f, height=200, bg="white", highlightthickness=1, highlightbackground="#ccc")
        self.ev_chart.pack(fill="x", pady=6)

    def tab_tests(self):
        f = ttk.Frame(self.nb, padding=6); self.nb.add(f, text="5 Tests")
        ttk.Button(f, text="Run all test cases", command=self.run_tests).pack(anchor="w")
        self.test_tree = make_tree(f, ("result", "test", "detail"), (50, 190, 400), 16)
        self.test_tree.pack(fill="both", expand=True, pady=6)

    # ------------------------------------------------------------------ helpers
    def log(self, text, clear=False):
        if clear: self.logbox.delete("1.0", "end")
        self.logbox.insert("end", text + "\n"); self.logbox.see("end")

    def empty_vis(self):
        return dict(fill={}, tag={}, exp={}, paths=[], car=None, cur=None)

    def reset_vis(self, redraw=True):
        self.cancel(); self.vis = self.empty_vis()
        if redraw: self.redraw()

    def cancel(self):
        if self.job: self.root.after_cancel(self.job); self.job = None

    def on_resize(self, ev):
        self.cw, self.ch = ev.width, ev.height
        self.sc = max(30, min((ev.width - 100) / 10, (ev.height - 70) / 6))
        self.redraw()

    @property
    def k(self): return self.sc / SC
    def X(self, x): return 50 * self.k + x * self.sc
    def Y(self, y): return 35 * self.k + y * self.sc
    def P(self, n): x, y = self.lot.xy(n); return self.X(x), self.Y(y)

    # ------------------------------------------------------------------ drawing
    def redraw(self):
        c, L, v = self.cv, self.lot, self.vis
        c.delete("all")
        for e in L.edges.values():
            (x1, y1), (x2, y2) = self.P(e.a), self.P(e.b)
            if e.kind == "stall":
                c.create_line(x1, y1, x2, y2, fill="#cfd4da", width=2); continue
            col = COL["blocked"] if e.blocked else (COL["busy"] if e.factor > 1 else COL["aisle"])
            c.create_line(x1, y1, x2, y2, fill=col, width=7, dash=(6, 4) if e.blocked else ())
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            if e.blocked: c.create_text(mx, my, text="X", fill=COL["blocked"], font=("Arial", 16, "bold"))
            else:
                t = c.create_text(mx, my - 9, text=f"{e.weight:g}", font=("Arial", 8), fill="#333")
                bb = c.bbox(t); r = c.create_rectangle(bb, fill="white", outline=""); c.tag_lower(r, t)
        for p, color, w in v["paths"]:
            pts = [q for n in p for q in self.P(n)]
            if len(pts) >= 4: c.create_line(*pts, fill=color, width=w, capstyle="round", joinstyle="round")
        for n, d in L.nodes.items():
            x, y = self.P(n)
            if d["kind"] == "space": self.draw_space(n, x, y)
            elif d["kind"] == "junction":
                c.create_oval(x - 7, y - 7, x + 7, y + 7, fill="white", outline="#555", width=2)
                c.create_text(x + 14, y - 13, text=n, font=("Arial", 8, "bold"), fill="#555")
            else:
                col = "#22c55e" if d["kind"] == "entrance" else "#f59e0b"
                c.create_rectangle(x - 22, y - 14, x + 22, y + 14, fill=col, outline="#333", width=2)
                c.create_text(x, y, text="ENTER" if d["kind"] == "entrance" else "EXIT", font=("Arial", 8, "bold"))
        for n, (k, col) in v["exp"].items():
            x, y = self.P(n)
            c.create_oval(x - 10, y - 10, x + 10, y + 10, fill=col, outline="#333")
            c.create_text(x, y, text=str(k), font=("Arial", 8, "bold"))
        if v["car"]:
            x, y = v["car"]; c.create_oval(x - 9, y - 9, x + 9, y + 9, fill="#1d4ed8", outline="white", width=2)
        free = L.free_count()
        c.create_text(8, self.ch - 8, anchor="sw", font=("Arial", 9), fill="#444",
                      text=f"free {free}/{len(L.spaces)}   blocked: {', '.join(L.blocked_edges()) or 'none'}")
        c.create_text(self.cw - 8, self.ch - 8, anchor="se", font=("Arial", 8), fill="#888",
                      text="orange aisle = congested (cost x factor); numbers = metres")
        self.refresh_occ()

    def draw_space(self, n, x, y):
        c, L, v = self.cv, self.lot, self.vis
        occ = L.occupied.get(n)
        fill = v["fill"].get(n) or (COL["occ"] if occ else COL["free_l"] if L.size_of(n) == "large" else COL["free_s"])
        res = L.reserved_for(n)
        k = self.k; c.create_rectangle(x - 26 * k, y - 17 * k, x + 26 * k, y + 17 * k, fill=fill, outline="#d4a017" if res else "#555",
                           width=3 if res else 1)
        c.create_text(x, y - 6, text=f"{n}{' L' if L.size_of(n) == 'large' else ''}", font=("Arial", 8, "bold"))
        sub = v["tag"].get(n) or occ or (f"res:{res}" if res else "")
        if sub: c.create_text(x, y + 7, text=sub[:9], font=("Arial", 7), fill="#222")

    def refresh_occ(self):
        self.occ_tree.delete(*self.occ_tree.get_children())
        for s, p in sorted(self.lot.occupied.items()): self.occ_tree.insert("", "end", values=(s, p))

    # ------------------------------------------------------------------ mouse
    def hit_space(self, ex, ey):
        for s in self.lot.spaces:
            x, y = self.P(s)
            if abs(ex - x) <= 26 * self.k and abs(ey - y) <= 17 * self.k: return s

    def hit_edge(self, ex, ey):
        best, bd = None, 9
        for e in self.lot.edges.values():
            if e.kind == "stall": continue
            (x1, y1), (x2, y2) = self.P(e.a), self.P(e.b)
            dx, dy = x2 - x1, y2 - y1
            t = max(0, min(1, ((ex - x1) * dx + (ey - y1) * dy) / (dx * dx + dy * dy)))
            d = math.hypot(ex - (x1 + t * dx), ey - (y1 + t * dy))
            if d < bd: best, bd = e, d
        return best

    def on_click(self, ev):
        s = self.hit_space(ev.x, ev.y)
        if s:
            self.target.set(s); self.log(f"target set to {s}"); return
        e = self.hit_edge(ev.x, ev.y)
        if e:
            e.blocked = not e.blocked
            self.reset_vis(False); self.vis["fill"] = {}; self.redraw()
            self.log(f"aisle {e.key} {'BLOCKED' if e.blocked else 'reopened'} - graph edge "
                     f"{'removed' if e.blocked else 'restored'}; reachable spaces: "
                     f"{sum(1 for s in self.lot.spaces if s in self.lot.reachable_from_entrance())}/{len(self.lot.spaces)}")

    def on_rclick(self, ev):
        s = self.hit_space(ev.x, ev.y)
        if not s: return
        try:
            if s in self.lot.occupied: self.log(f"{self.lot.leave(self.lot.occupied[s])} freed")
            else: self.lot.park("MANUAL-" + s, s); self.log(f"{s} marked occupied")
        except ParkingError as e: self.log("!! " + str(e))
        self.redraw()

    # ------------------------------------------------------------------ scenario / vehicles
    def load_scenario(self, i):
        sc = self.scenarios[i]; self.sc_var.set(sc["name"]); self.desc.config(text=sc["description"])
        self.lot.apply_scenario(sc); self.vehicles = vehicles_from(sc)
        self.csp, self.trace, self.tidx = None, [], -1
        self.trace_list.delete(0, "end"); self.csp_info.config(text="")
        self.reset_vis(False); self.refresh_vehicles(); self.redraw()
        self.log(f"Loaded: {sc['name']}\n{sc['description']}", clear=True)

    def refresh_vehicles(self):
        self.vtree.delete(*self.vtree.get_children())
        for v in self.vehicles: self.vtree.insert("", "end", iid=v.plate, values=(v.plate, v.size, v.reservation or "-", f"{v.walk_weight:g}"))

    def add_vehicle(self):
        plate = self.e_plate.get().strip().upper(); res = self.e_res.get() or None
        try:
            if not plate: raise ParkingError("enter a plate")
            if any(v.plate == plate for v in self.vehicles) or plate in self.lot.parked: raise ParkingError(f"{plate} already exists")
            if res and self.lot.reserved_for(res) != plate: raise ParkingError(f"{res} is reserved for {self.lot.reserved_for(res)} - use that plate")
            self.vehicles.append(Vehicle(plate, self.e_size.get(), res, float(self.e_w.get() or 1)))
            self.refresh_vehicles(); self.e_plate.set("")
        except (ParkingError, ValueError) as e: self.log("!! " + str(e))

    def remove_vehicle(self):
        sel = self.vtree.selection()
        self.vehicles = [v for v in self.vehicles if v.plate not in sel]; self.refresh_vehicles()

    def manual_park(self):
        try: self.lot.park(self.p_plate.get().strip().upper(), self.p_space.get().strip().upper()); self.log("parked OK")
        except ParkingError as e: self.log("!! rejected: " + str(e))
        self.redraw()

    def manual_leave(self):
        try: self.log(f"{self.p_plate.get().strip().upper()} left {self.lot.leave(self.p_plate.get().strip().upper())}")
        except ParkingError as e: self.log("!! rejected: " + str(e))
        self.redraw()

    def unblock_all(self):
        for e in self.lot.edges.values(): e.blocked = False
        self.reset_vis(); self.log("all aisles reopened")

    # ------------------------------------------------------------------ CSP
    def run_csp(self):
        if not self.vehicles: self.log("!! add vehicles first"); return
        self.reset_vis(False)
        r = self.csp = solve(self.lot, self.vehicles, self.order_var.get(), self.mrv_var.get())
        self.trace = [e for e in r.trace if e["kind"] != "try"]
        self.trace_list.delete(0, "end")
        for i, e in enumerate(self.trace):
            self.trace_list.insert("end", f"{i + 1:>3} " + "  " * min(e["depth"], 6) +
                                   f"{e['kind']:9} {e['vehicle']} {e['space'] or ''} {e['note'][:40]}")
            self.trace_list.itemconfig(i, fg={"assign": "#0a7a3d", "reject": "#c0392b", "backtrack": "#d35400",
                                              "solution": "#0a7a3d", "fail": "#c0392b"}.get(e["kind"], "black"))
        self.log("CSP domains (legal spaces per vehicle) and why others were excluded:", clear=True)
        for v in self.vehicles:
            dom, why = r.domains[v.plate], r.rejections[v.plate]
            groups = {}
            for s, why_s in why.items(): groups.setdefault(why_s.split(" by ")[0] if why_s.startswith("occupied") else why_s, []).append(s)
            self.log(f" {v.label()}: {len(dom)} legal; excluded -> " + "; ".join(f"{k}: {','.join(ss)}" for k, ss in groups.items()))
        if r.assignment is None:
            self.csp_info.config(text="NO SOLUTION", foreground="#c0392b")
            self.log("\nNO SOLUTION"); [self.log(explain_failure(self.lot, v, r)) for v in self.vehicles if v.plate in r.failed_vehicles]
        else:
            self.csp_info.config(text=f"solved: {r.nodes} assignments tried, {r.backtracks} backtracks", foreground="#0a5")
            self.log("")
            for v in self.vehicles: self.log(explain_assignment(self.lot, v, r.assignment[v.plate], r)); self.log("")
        self.goto_trace([len(self.trace) - 1] if self.trace else [])

    def goto_trace(self, sel):
        if not sel or not self.trace: return
        i = sel[0]; self.tidx = i
        assign, ev = {}, None
        for e in self.trace[:i + 1]:
            if e["kind"] == "assign": assign[e["vehicle"]] = e["space"]
            elif e["kind"] == "backtrack": assign.pop(e["vehicle"], None)
            ev = e
        fill = {s: COL["ok"] for s in assign.values()}
        if ev["space"] and ev["kind"] in ("reject", "backtrack"): fill[ev["space"]] = COL["rej"] if ev["kind"] == "reject" else COL["back"]
        if ev["kind"] == "solution" and self.csp.assignment: assign = self.csp.assignment; fill = {s: COL["ok"] for s in assign.values()}
        self.vis["fill"] = fill; self.vis["tag"] = {s: p for p, s in assign.items()}
        self.redraw()
        self.trace_list.selection_clear(0, "end"); self.trace_list.selection_set(i); self.trace_list.see(i)
        self.csp_info.config(text=f"step {i + 1}/{len(self.trace)}: {ev['kind']} {ev['vehicle']} {ev['space'] or ''}")

    def step_trace(self, d):
        if self.trace: self.goto_trace([max(0, min(len(self.trace) - 1, self.tidx + d))])

    def play_trace(self):
        self.cancel()
        if not self.trace: self.run_csp(); self.tidx = -1
        def tick():
            if self.tidx < len(self.trace) - 1:
                self.step_trace(1); self.job = self.root.after(self.delay(), tick)
        tick()

    def delay(self): return int(520 - 50 * self.speed.get())

    def park_all(self):
        if not self.csp or not self.csp.assignment: self.log("!! run CSP successfully first"); return
        try:
            for p, s in self.csp.assignment.items(): self.lot.park(p, s)
        except ParkingError as e: self.log("!! " + str(e)); return
        done = set(self.csp.assignment); self.vehicles = [v for v in self.vehicles if v.plate not in done]
        self.refresh_vehicles(); self.csp = None; self.reset_vis(); self.log("all vehicles parked; occupancy updated")

    # ------------------------------------------------------------------ navigation
    def run_nav(self, algos=None):
        self.cancel(); t = self.target.get().strip().upper()
        if t not in self.lot.spaces: self.log("!! pick a valid target space"); return
        r = ALGOS[self.algo.get()](self.lot, self.lot.entrance, t)
        self.vis = self.empty_vis(); self.show_nav_rows([r]); self.print_search(r)
        self.nav_last = r; k = [0]
        def tick():
            if k[0] < len(r.order):
                n = r.order[k[0]]["node"]; k[0] += 1
                self.vis["exp"][n] = (k[0], COL["try_"]); self.redraw(); self.job = self.root.after(self.delay(), tick)
            elif r.found:
                self.vis["paths"] = [(r.path, COL[r.algo], 6)]; self.redraw()
            else: self.log("!! no route: target unreachable (blocked aisles)")
        tick()

    def compare_nav(self):
        self.cancel(); t = self.target.get().strip().upper()
        if t not in self.lot.spaces: self.log("!! pick a valid target space"); return
        rs = [ALGOS[a](self.lot, self.lot.entrance, t) for a in ("BFS", "UCS", "A*")]
        self.vis = self.empty_vis(); self.show_nav_rows(rs)
        self.vis["paths"] = [(r.path, COL[r.algo], w) for r, w in zip(rs, (13, 8, 4)) if r.found]
        self.nav_last = rs[-1]; self.redraw(); self.log("", clear=True)
        for r in rs: self.print_search(r, clear=False)
        if not any(r.found for r in rs): self.log("!! no route: target unreachable")
        else: self.log(f"\nBFS minimises hops ({rs[0].hops}) but costs {rs[0].cost} m; UCS/A* minimise metres ({rs[1].cost} m). "
                       f"A* expanded {rs[2].expanded} nodes vs UCS {rs[1].expanded}.")

    def show_nav_rows(self, rs):
        self.nav_tree.delete(*self.nav_tree.get_children())
        for r in rs: self.nav_tree.insert("", "end", values=(r.algo, r.cost if r.found else "no path", r.hops, r.expanded, f"{r.runtime_ms:.3f}"))

    def print_search(self, r, clear=True):
        self.log(f"{r.algo}: " + (" > ".join(r.path) if r.found else "NO ROUTE") + f"   cost {r.cost} m", clear=clear)
        self.log("  expansion order (node g/h/f): " + "  ".join(
            f"{o['node']}" + (f"[{o['g']:g}/{o['h']:g}/{o['f']:g}]" if r.algo != "BFS" else "") for o in r.order))

    def drive(self):
        r = getattr(self, "nav_last", None)
        if not r or not r.found: self.log("!! run a search first"); return
        self.cancel(); pts = []
        for a, b in zip(r.path, r.path[1:]):
            (x1, y1), (x2, y2) = self.P(a), self.P(b); n = max(1, int(math.hypot(x2 - x1, y2 - y1) / 5))
            pts += [(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n) for i in range(n)]
        pts.append(self.P(r.path[-1])); self.vis["paths"] = [(r.path, COL[r.algo], 6)]; self.vis["exp"] = {}
        k = [0]
        def tick():
            if k[0] < len(pts):
                self.vis["car"] = pts[k[0]]; k[0] += 1; self.redraw(); self.job = self.root.after(max(5, 60 - 6 * self.speed.get()), tick)
            else: self.vis["car"] = None; self.redraw()
        tick()

    # ------------------------------------------------------------------ optimisation
    def run_opt(self):
        if not self.vehicles: self.log("!! add vehicles first"); return
        base = solve(self.lot, self.vehicles)
        if base.assignment is None: self.log("!! CSP has no solution - nothing to optimise"); return
        walk = self.lot.walking_distances()
        runs = {"CSP plan (start)": None,
                "Hill Climbing (swap+move)": hill_climb(self.lot, self.vehicles, base.assignment, True),
                "Hill Climbing (swap only)": hill_climb(self.lot, self.vehicles, base.assignment, False),
                "Genetic Algorithm": genetic(self.lot, self.vehicles, base.assignment),
                "Optimal (Hungarian)": optimal(self.lot, self.vehicles)}
        c0 = cost_of(base.assignment, self.vehicles, walk)
        runs["CSP plan (start)"] = type("R", (), dict(assignment=base.assignment, final_cost=c0, iterations=0, history=[c0], moves=[]))
        self.opt_runs = runs; self.opt_tree.delete(*self.opt_tree.get_children())
        for k, r in runs.items():
            self.opt_tree.insert("", "end", iid=k, values=(k, r.final_cost, plain_walk(r.assignment, walk), r.iterations))
        self.draw_chart(runs); hc = runs["Hill Climbing (swap+move)"]
        self.log("Hill Climbing steps (steepest descent):", clear=True)
        for m in hc.moves: self.log("  " + m)
        sw = runs["Hill Climbing (swap only)"]; opt = runs["Optimal (Hungarian)"]
        self.log(f"\nHC {c0} -> {hc.final_cost}.  Swap-only HC stops at {sw.final_cost} (local optimum: it cannot use free spaces).  "
                 f"GA {runs['Genetic Algorithm'].final_cost}.  Exact optimum {opt.final_cost if opt else 'n/a'}.")
        self.opt_tree.selection_set("Hill Climbing (swap+move)")

    def show_opt_row(self, _):
        sel = self.opt_tree.selection()
        if not sel or sel[0] not in self.opt_runs: return
        a = self.opt_runs[sel[0]].assignment; walk = self.lot.walking_distances()
        self.vis = self.empty_vis(); self.vis["fill"] = {s: COL["ok"] for s in a.values()}; self.vis["tag"] = {s: p for p, s in a.items()}
        self.redraw()
        self.log(f"\nPlan: {sel[0]}", clear=False)
        self.log("  " + ", ".join(f"{p}->{s} ({walk[s]:.0f}m)" for p, s in a.items()))

    def draw_chart(self, runs):
        c = self.chart; c.delete("all"); w = int(c.winfo_width() or 440); h = 170
        series = [("HC swap+move", runs["Hill Climbing (swap+move)"].history, "#16a34a"),
                  ("HC swap only", runs["Hill Climbing (swap only)"].history, "#3b82f6"),
                  ("GA best/gen", runs["Genetic Algorithm"].history, "#ef4444")]
        opt = runs["Optimal (Hungarian)"]
        allv = [x for _, hist, _ in series for x in hist] + ([opt.final_cost] if opt else [])
        lo, hi = min(allv) - 5, max(allv) + 5; mx = max(len(hs) for _, hs, _ in series)
        px = lambda i: 40 + i * (w - 60) / max(1, mx - 1); py = lambda v: 15 + (hi - v) * (h - 55) / max(1, hi - lo)
        for name, hs, col in series:
            pts = [q for i, v in enumerate(hs) for q in (px(i), py(v))]
            if len(pts) >= 4: c.create_line(*pts, fill=col, width=2)
            else: c.create_oval(pts[0] - 3, pts[1] - 3, pts[0] + 3, pts[1] + 3, fill=col)
            c.create_oval(px(len(hs) - 1) - 3, py(hs[-1]) - 3, px(len(hs) - 1) + 3, py(hs[-1]) + 3, fill=col, outline=col)
        if opt: c.create_line(40, py(opt.final_cost), w - 20, py(opt.final_cost), fill="#111", dash=(4, 3)); c.create_text(w - 22, py(opt.final_cost) - 8, anchor="e", text=f"optimum {opt.final_cost}", font=("Arial", 8))
        c.create_text(4, 15, anchor="w", text=f"{hi:.0f}", font=("Arial", 8)); c.create_text(4, h - 40, anchor="w", text=f"{lo:.0f}", font=("Arial", 8))
        c.create_text(40, h - 28, anchor="w", text="x: iteration / generation   y: weighted walking cost", font=("Arial", 8), fill="#555")
        for i, (name, _, col) in enumerate(series): c.create_text(40 + i * 130, h - 10, anchor="w", text="- " + name, fill=col, font=("Arial", 9, "bold"))

    # ------------------------------------------------------------------ evaluation / tests
    def run_eval(self):
        self.eval_rows = rows = benchmark(self.lot, 20)
        self.eval_tree.delete(*self.eval_tree.get_children())
        for r in rows: self.eval_tree.insert("", "end", values=tuple(r.values()))
        c = self.ev_chart; c.delete("all"); w = int(c.winfo_width() or 440)
        metrics = [("avg_path_cost_m", "avg path cost (m)"), ("avg_nodes_expanded", "avg nodes expanded")]
        for m, (key, title) in enumerate(metrics):
            x0 = 10 + m * (w // 2); mx = max(r[key] for r in rows) or 1
            c.create_text(x0 + 5, 10, anchor="w", text=title, font=("Arial", 9, "bold"))
            for i, r in enumerate(rows):
                bh = 120 * r[key] / mx; x = x0 + 15 + i * 65
                c.create_rectangle(x, 160 - bh, x + 45, 160, fill=COL[r["algorithm"]], outline="")
                c.create_text(x + 22, 160 - bh - 8, text=f"{r[key]:g}", font=("Arial", 8)); c.create_text(x + 22, 172, text=r["algorithm"], font=("Arial", 9))
        self.log("Evaluation: A* matches UCS on path cost but expands fewer nodes; BFS expands the most and is not cost-optimal.", clear=True)

    def save_eval(self):
        if not self.eval_rows: self.run_eval()
        self.log("saved " + save_csv(self.eval_rows))

    def run_tests(self):
        self.test_tree.delete(*self.test_tree.get_children())
        for n, ok, d in run_all(): self.test_tree.insert("", "end", values=("PASS" if ok else "FAIL", n, d))


def main():
    root = tk.Tk(); ttk.Style().theme_use("clam" if "clam" in ttk.Style().theme_names() else "default")
    App(root); root.mainloop()
