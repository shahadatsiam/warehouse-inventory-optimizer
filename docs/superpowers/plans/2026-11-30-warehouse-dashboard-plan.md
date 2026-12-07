# Warehouse Inventory Optimizer Server & Dashboard Implementation Plan

> **For agentic workers:** Executing inline in this session task-by-task with TDD.

**Goal:** Build a zero-dependency Python 3.14 local server and maintainable web dashboard backed by `warehouse_optimizer.c` (`--solve-json` mode) and atomic JSON disk storage.

**Architecture:** `warehouse_optimizer.c` keeps its interactive CLI untouched when invoked with no arguments and adds a `--solve-json` stdin/stdout mode for `solveDP` and `solveGreedy`. `server.py` serves static assets from `public/`, persists inventory/capacity in `data/warehouse.json`, validates all inputs against C bounds, and calls `warehouse_optimizer.exe --solve-json` via subprocess.

**Tech Stack:** C (GCC 6.3), Python 3.14 stdlib (`http.server`, `json`, `subprocess`, `unittest`), HTML5, CSS3, ES6+ Vanilla JS.

**Spec:** `docs/superpowers/specs/2026-11-30-warehouse-dashboard-design.md`

## Global Constraints
- Zero external Python (`pip`) or Node (`npm`) dependencies.
- Preserve existing interactive CLI behavior in `warehouse_optimizer.c` when `argc == 1`.
- Enforce C bounds everywhere: `capacity` `1..5000`, `MAX_ITEMS` `50`, `MAX_NAME_LEN - 1` `39`, `weight` `1..5000`, `profit` `1..100000`, case-insensitive unique names.
- All JSON string outputs from C must escape `"`, `\`, and control characters.
- Atomic JSON writes for `data/warehouse.json` under a thread lock; static file handler must prevent path traversal outside `public/`.

## Review Focus
- Product names containing quotes, backslashes, or spaces (line-based stdin + JSON escaping in C).
- Empty inventory (`count == 0`) and all-oversized inventory (`feasibleItems == 0`) in `--solve-json` and UI.
- Editing a product while keeping its existing name (must not fail duplicate-name check against itself).
- Stale or missing `warehouse_optimizer.exe` (auto-compiled if missing or older than `.c`).
- Malformed JSON / invalid types sent to `/api/*` returning clean `400` JSON errors without crashing the server.

---

### Task 1: C Solver `--solve-json` Mode
**Files:**
- Modify: `warehouse_optimizer.c`
- Create: `tests/test_server.py` (C solver unit tests)

**Steps:**
- [ ] Write `TestCSolver` tests in `tests/test_server.py` (preset Greedy-trap `dp.profit==220` vs `greedy.profit==160`, empty, unreachable, escaped quotes/backslashes, invalid input exit code 1).
- [ ] Run `python -m unittest tests.test_server.TestCSolver -v` and verify it fails before editing `warehouse_optimizer.c`.
- [ ] Add `printJsonString`, `readLineTrimmed`, `runSolveJsonMode`, and `int main(int argc, char *argv[])` dispatch to `warehouse_optimizer.c`.
- [ ] Compile with `gcc -Wall -Wextra warehouse_optimizer.c -o warehouse_optimizer.exe` and run `TestCSolver` + interactive CLI smoke test.

### Task 2: Python Persistence Store & HTTP Server
**Files:**
- Create: `server.py`
- Modify: `tests/test_server.py` (Store & HTTP API tests)

**Steps:**
- [ ] Add `TestWarehouseStore` and `TestWarehouseAPI` tests to `tests/test_server.py` covering persistence, bounds, duplicate rejection (`409`), CRUD (`POST/PUT/DELETE`), `preset`, `clear`, `optimize`, invalid JSON (`400`), and static path traversal (`403/404`).
- [ ] Run `python -m unittest tests.test_server -v` and verify new tests fail.
- [ ] Implement `WarehouseStore`, `ensure_binary`, `solve_via_c`, `WarehouseHandler`, and `create_server` in `server.py`.
- [ ] Run `python -m unittest discover -s tests -v` and verify all tests pass.

### Task 3: Maintainable Warehouse Dashboard UI
**Files:**
- Create: `public/index.html`
- Create: `public/styles.css`
- Create: `public/app.js`

**Steps:**
- [ ] Build semantic HTML structure in `public/index.html` (header toolbar, KPI strip with capacity editor, Add/Edit product form, inventory table, DP vs. Greedy comparison & explainability panel).
- [ ] Style with clean industrial/warehouse control-room design in `public/styles.css` (responsive two-column workspace, clear typography, tabular numbers, `Eligible`/`TOO LARGE` badges, utilization bars).
- [ ] Implement `public/app.js` connecting all UI actions to `/api/*` endpoints with live `$/unit` preview, inline edit mode, error/toast feedback, and automatic result refresh on state changes.

### Task 4: Full Verification & Live Browser Check
**Steps:**
- [ ] Run full `python -m unittest discover -s tests -v`.
- [ ] Start `server.py` and verify live UI workflows in browser (load preset, run DP vs Greedy comparison, add/edit/delete product, verify persistence across reload).
