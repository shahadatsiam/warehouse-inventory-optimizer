# Warehouse Inventory Optimizer — Server & Dashboard Design Spec

**Date:** 2026-11-30
**Workspace:** `s:\Warhouse inventory Optimizer`

## 1. Overview & Goals

Build a lightweight, zero-dependency local server and maintainable web dashboard on top of the existing C CLI (`warehouse_optimizer.c`). The C program remains the single source of truth for the `solveDP` (0/1 Knapsack Dynamic Programming) and `solveGreedy` (Profit/Weight ratio heuristic) algorithms, while a Python 3.14 standard-library HTTP server provides persistent JSON storage and a clean single-page dashboard UI.

### Success Criteria
1. Running `warehouse_optimizer.exe` with no arguments preserves the exact existing interactive terminal menu.
2. Running `warehouse_optimizer.exe --solve-json` solves a given inventory and capacity non-interactively via `stdin`/`stdout` JSON.
3. Starting `server.py` launches an HTTP server serving the dashboard and REST API with persistent disk storage (`data/warehouse.json`), requiring no external `pip` or `npm` packages.
4. From the dashboard, the user can view/update warehouse capacity, add/edit/delete products, load the preset Greedy-trap scenario, clear inventory, and run both DP Optimization and DP-vs.-Greedy Comparison with full explainability.

---

## 2. File Structure

```text
s:\Warhouse inventory Optimizer\
├── warehouse_optimizer.c      # Existing CLI + `--solve-json` non-interactive mode
├── warehouse_optimizer.exe    # Compiled Windows executable
├── server.py                  # Python stdlib HTTP server, JSON store, C subprocess bridge
├── data\
│   └── warehouse.json         # Persistent state (auto-created on startup)
├── public\
│   ├── index.html             # Single-page dashboard markup
│   ├── styles.css             # Styling, status badges, utilization & comparison bars
│   └── app.js                 # Vanilla JS state management, API client, DOM rendering
└── tests\
    └── test_server.py         # Unittest suite for C `--solve-json`, store, and HTTP API
```

---

## 3. Component Design

### 3.1 C Solver Engine (`warehouse_optimizer.c`)

#### Existing Behavior (Preserved)
- `main(void)` becomes `int main(int argc, char *argv[])`.
- When `argc == 1` (no CLI flags), execution enters the existing interactive terminal loop unchanged.

#### New Non-Interactive Mode (`--solve-json`)
- Triggered when `argc >= 2 && strcmp(argv[1], "--solve-json") == 0`.
- **Input Protocol (`stdin`):**
  - Line 1: `<capacity> <count>` (two integers).
  - Next `<count>` item blocks, each consisting of two lines:
    - Line A: `<id> <weight> <profit>`
    - Line B: `<product_name>` (raw line up to `MAX_NAME_LEN - 1` characters, trimmed of trailing `\r`/`\n`).
  - Why line-based input instead of JSON parsing in C: avoids brittle hand-rolled JSON parsing in C while supporting arbitrary product names (spaces, symbols, quotes).
- **Input Validation:**
  - `capacity` must be in `[1, MAX_CAPACITY]` (`1..5000`).
  - `count` must be in `[0, MAX_ITEMS]` (`0..50`).
  - Each item must have `weight` in `[1, MAX_CAPACITY]` and `profit` in `[1, 100000]`, and a non-empty name.
  - On invalid input, print `{"status":"error","error":"<message>"}` to `stdout` and exit with code `1`.
- **Edge Cases & Output Protocol (`stdout`):**
  - **Empty (`count == 0`):**
    ```json
    {"status":"empty","capacity":50,"count":0,"message":"No products in inventory. Add items before optimizing."}
    ```
  - **Unreachable (`feasibleItems == 0`, all items have `weight > capacity`):**
    ```json
    {"status":"unreachable","capacity":50,"count":1,"message":"Every product exceeds the warehouse capacity (50 units).","dp":{"profit":0,"weight":0,"unused":50,"utilizationPct":0.0,"selectedIds":[],"skipped":[{"id":1,"name":"...","reason":"exceeds_capacity"}]}}
    ```
  - **Normal (`status == "ok"`):**
    - Calls `solveDP` and `solveGreedy`.
    - Computes `unused`, `utilizationPct`, `selectedIds` (for both DP and Greedy), and `skipped` list for DP with `reason` (`"exceeds_capacity"` when `weight > capacity`, else `"lower_combined_yield"`).
    - Computes `deltaProfit = dpProfit - greedyProfit` and `explanation` string matching the CLI logic.
    - All string fields (product `name`, `explanation`, `message`) are escaped via a dedicated `printJsonString(const char *s)` helper (handling `"`, `\`, `\b`, `\f`, `\n`, `\r`, `\t`, and control chars).

---

### 3.2 Python Server & Persistence (`server.py`)

#### Runtime & Startup
- Uses Python 3.14 standard library (`http.server.ThreadingHTTPServer`, `json`, `os`, `pathlib`, `subprocess`, `threading`, `tempfile`).
- Configurable via environment variables with sensible defaults:
  - `HOST` default `"127.0.0.1"`
  - `PORT` default `8000`
- On startup (and before running optimization if needed), checks whether `warehouse_optimizer.exe` exists and is at least as new as `warehouse_optimizer.c`; if missing or stale, compiles it automatically via `gcc warehouse_optimizer.c -o warehouse_optimizer.exe`.

#### Disk Store (`WarehouseStore` -> `data/warehouse.json`)
- Thread-safe (`threading.Lock`) JSON file store with atomic writes (write to temp file in `data/`, then `os.replace`).
- Schema:
  ```json
  {
    "capacity": 50,
    "nextId": 1,
    "products": [
      { "id": 1, "name": "Industrial Server Rack", "weight": 10, "profit": 60 }
    ]
  }
  ```
- **Validation Rules (matching C constants):**
  - `capacity`: integer `1..5000`
  - `products` count: max `50`
  - `name`: stripped non-empty string, length `1..39` (`MAX_NAME_LEN - 1`), case-insensitive unique across catalog
  - `weight`: integer `1..5000`
  - `profit`: integer `1..100000`
- **Preset Scenario:** Mirrors `loadSampleData` in `warehouse_optimizer.c`:
  - `capacity = 50`, `nextId = 5`, 4 products:
    1. `Industrial Server Rack` (`weight: 10`, `profit: 60`)
    2. `Medical MRI Coil` (`weight: 20`, `profit: 100`)
    3. `Solar Inverter Array` (`weight: 30`, `profit: 120`)
    4. `Oversized Turbine` (`weight: 65`, `profit: 500`)

#### REST API Endpoints
All `/api/*` responses return `application/json; charset=utf-8` and appropriate HTTP status codes (`200`, `201`, `400`, `404`, `409`, `500`).

- `GET /api/state` — returns `{ capacity, products, limits: { maxItems: 50, maxCapacity: 5000, maxNameLen: 39, maxProfit: 100000 } }`.
- `PUT /api/capacity` — body `{ "capacity": int }`; updates capacity and returns updated state.
- `POST /api/products` — body `{ "name": str, "weight": int, "profit": int }`; validates, assigns `nextId`, saves, returns `201` with `{ product, state }`. Duplicate name returns `409`.
- `PUT /api/products/<id>` — body `{ "name": str, "weight": int, "profit": int }`; validates (allowing same product's own name), updates, saves, returns `{ product, state }`. Unknown ID returns `404`.
- `DELETE /api/products/<id>` — removes product, saves, returns `{ state }`. Unknown ID returns `404`.
- `POST /api/preset` — resets store to the 4-item preset scenario (`capacity = 50`) and returns `{ state }`.
- `POST /api/clear` — clears all products (keeping current `capacity`, resetting `nextId = 1`) and returns `{ state }`.
- `POST /api/optimize` — optional body `{ "compare": bool }` (default `true`). Formats current `capacity` and `products` into the `--solve-json` `stdin` protocol, executes `warehouse_optimizer.exe --solve-json` with a 10-second timeout, parses JSON `stdout`, and returns the result (`compare: false` omits or flags Greedy display on UI while backend still returns clean structured output).

---

### 3.3 Maintainable Dashboard UI (`public/`)

Clean, modern, single-page dashboard built with plain HTML5, CSS3, and ES6+ JavaScript (no build step, no frameworks):

1. **Header & Action Toolbar:**
   - App title ("Warehouse Inventory Optimizer"), quick **Load Preset Scenario** and **Clear Inventory** buttons, and server connection status indicator.
2. **KPI Summary Strip:**
   - **Warehouse Capacity** (inline editable number input + Save button)
   - **Products Loaded** (`count / 50`)
   - **Optimal Profit** (`$0` until run, then DP profit)
   - **Space Utilization** (`weight / capacity` units + percentage progress bar)
3. **Catalog Management Panel:**
   - **Add / Edit Product Form:** Name, Space Required (`1–5000`), Net Profit (`$1–$100,000`), live `$/unit` efficiency preview, client-side validation + server error banner, and Cancel button when editing an existing row.
   - **Inventory Table:** Columns for `ID`, `Product Name`, `Space (units)`, `Profit ($)`, `$/Unit`, `Status` (`Eligible` badge vs. `TOO LARGE` warning badge when `weight > capacity`), and `Edit` / `Delete` row actions.
4. **Optimization & DP-vs.-Greedy Panel:**
   - Primary buttons: **Optimize (DP Optimal)** and **Compare DP vs. Greedy**.
   - **Comparison Cards (shown in compare mode):** Side-by-side `Dynamic Programming (Optimal)` vs. `Greedy (Ratio Heuristic)` cards showing Total Profit, Space Utilized bar, and Remaining Dead Space, plus an **Algorithmic Explanation** callout highlighting `+$delta` when DP outperforms Greedy.
   - **Selected & Skipped Breakdown:**
     - Selected products list (`[+]`) with space and profit contribution.
     - Rejected / Skipped products list (`[-]`) with human-readable explainability reason (`Exceeds total capacity` vs. `Lower combined profit yield than selected set`).

---

## 4. Error Handling & Security

- **Path Traversal Guard:** Static file serving resolves paths strictly within `public/` and rejects any path escaping `public/`.
- **Subprocess Safety:** `subprocess.run` invokes `[str(EXE_PATH), "--solve-json"]` with `shell=False` and explicit timeout (`10s`); C input does not allow command injection.
- **Data Integrity:** `WarehouseStore` validates all numeric ranges and string lengths before persisting or passing to C, and writes `data/warehouse.json` atomically under a mutex lock.

---

## 5. Verification Plan

1. **Automated Tests (`tests/test_server.py` using `python -m unittest`):**
   - C binary `--solve-json`:
     - Preset 4-item Greedy-trap dataset (`capacity=50`): verifies `status == "ok"`, `dp.profit == 220`, `dp.weight == 50`, `greedy.profit == 160`, `greedy.weight == 30`, `deltaProfit == 60`, and correct `skipped` reasons.
     - Empty catalog (`count=0`): verifies `status == "empty"`.
     - All oversized items (`weight > capacity`): verifies `status == "unreachable"`.
     - Product name containing quotes/backslashes (`"Test \"Rack\" \\1"`): verifies valid JSON output.
   - Python `WarehouseStore` & `ThreadingHTTPServer` integration tests (against a temp data file on an ephemeral port `0`):
     - `GET /api/state`, `PUT /api/capacity`, `POST /api/products`, duplicate rejection (`409`), bounds rejection (`400`), `PUT /api/products/<id>`, `DELETE /api/products/<id>`, `POST /api/preset`, `POST /api/clear`, `POST /api/optimize`.
2. **Existing C CLI Regression Check:**
   - Recompile `warehouse_optimizer.exe` cleanly with `gcc -Wall -Wextra` and verify interactive mode still runs (`option 2 -> option 6 -> option 0`).
3. **Live Browser Check:**
   - Start `server.py` and verify all dashboard workflows visually and functionally in Chrome.
