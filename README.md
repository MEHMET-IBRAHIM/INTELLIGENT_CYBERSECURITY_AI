# Smart Parking Allocation and Navigation System
AI semester project - Air University, Islamabad. Synthetic data only; educational prototype.

## Run (Python 3.9+; no pip installs needed)
1. Unzip, then in VS Code: **File > Open Folder** > `smart_parking`.
2. Open `main.py` and press **F5** (pick "Run GUI demo"), or in the VS Code terminal:
   ```
   python main.py          # GUI demo
   python main.py --cli    # command-line menu
   python -m unittest discover -s tests -v   # 10 test cases
   ```
   Windows: use `py` if `python` is not found. Linux only: `sudo apt install python3-tk`.

## What maps to the proposal
| Proposal step | File | Demo in GUI |
|---|---|---|
| 1 Model (graph, space attributes, synthetic data) | `parking/model.py`, `data/lot.json`, `data/scenarios.json` | lot canvas |
| 2 CSP + backtracking | `parking/csp.py` | tab **1 Allocate**: step through the search tree |
| 3 BFS / UCS / A*, blocked aisles removed first | `parking/search.py` | tab **2 Navigate**: animated expansion, compare view |
| 4 Hill Climbing (+ GA comparison, exact optimum) | `parking/optimize.py` | tab **3 Optimize**: plans + cost chart |
| 5 Explanations, park/leave updates | `parking/explain.py`, `Lot.park/leave` | log pane, tab **0 Lot** |
| 6 Interface | `parking/gui.py`, `parking/cli.py` | - |
| 6 Testing plan | `parking/testcases.py`, `tests/` | tab **5 Tests** |
| 7 Evaluation | `parking/evaluate.py` -> `results/benchmark.csv` | tab **4 Evaluate** |

## Mouse controls on the lot
Click an **aisle** = block/unblock. Click a **space** = set navigation target. Right-click a space = toggle occupied.

## 5-minute demo script
1. Scenario 3 > tab 1 > *Run CSP* > *Play*: small cars grab large spaces, vans fail, CSP backtracks.
2. Scenario 6 > *Run CSP*: "no compatible space" with reasons.
3. Scenario 2: reservations (VIP-777 -> P08, others never get P08/P17).
4. Scenario 4 > tab 2 > target P05 > *Compare all 3*: BFS (fewest hops) costs more metres than UCS/A*; A* expands fewer nodes. Click aisles to block more and re-run.
5. Scenario 5 > tab 3 > *Run*: CSP plan vs Hill Climbing vs GA vs exact optimum; swap-only HC shows a local optimum.
6. Tab 4 > *Run benchmark*; tab 5 > *Run all test cases*.

## Design decisions (say these in the viva)
- **Edges**: weight = straight length x congestion factor (>= 1), so the straight-line heuristic is admissible and A* is optimal. Orange aisles are congested.
- **Sizes**: large vehicles need large spaces; small vehicles may use either (`small_may_use_large` in `lot.json`).
- **Reservations**: a reserved space is only usable by its holder, and a holder with a valid reserved space is assigned exactly that space.
- **Hill Climbing objective**: sum of `walk_weight x walking distance to the pedestrian exit`. With all weights = 1 that is plain total walking distance, but then swapping two vehicles never changes the sum, so only *moves to free spaces* help. `walk_weight` (elderly, luggage...) makes swaps meaningful. Swap-only HC is shown to expose the local-optimum limitation; the Hungarian algorithm gives the exact optimum for comparison.
- BFS/UCS/A* test the goal when a node is popped, so "nodes expanded" is comparable.
