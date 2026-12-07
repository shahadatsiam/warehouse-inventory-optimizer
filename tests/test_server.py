import json
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
EXE_PATH = ROOT_DIR / "warehouse_optimizer.exe"


def run_c_solver(capacity: int, items: list[dict]) -> subprocess.CompletedProcess:
    lines = [f"{capacity} {len(items)}"]
    for item in items:
        lines.append(f"{item['id']} {item['weight']} {item['profit']}")
        lines.append(item["name"])
    payload = "\n".join(lines) + "\n"
    return subprocess.run(
        [str(EXE_PATH), "--solve-json"],
        input=payload,
        text=True,
        capture_output=True,
        timeout=5,
    )


class TestCSolver(unittest.TestCase):
    def test_preset_greedy_trap_returns_optimal_dp_and_comparison(self):
        items = [
            {"id": 1, "name": "Industrial Server Rack", "weight": 10, "profit": 60},
            {"id": 2, "name": "Medical MRI Coil", "weight": 20, "profit": 100},
            {"id": 3, "name": "Solar Inverter Array", "weight": 30, "profit": 120},
            {"id": 4, "name": "Oversized Turbine", "weight": 65, "profit": 500},
        ]
        proc = run_c_solver(50, items)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)

        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["capacity"], 50)
        self.assertEqual(data["count"], 4)
        self.assertEqual(data["dp"]["profit"], 220)
        self.assertEqual(data["dp"]["weight"], 50)
        self.assertEqual(data["dp"]["unused"], 0)
        self.assertEqual(data["dp"]["selectedIds"], [2, 3])
        self.assertEqual(
            data["dp"]["skipped"],
            [
                {"id": 1, "name": "Industrial Server Rack", "reason": "lower_combined_yield"},
                {"id": 4, "name": "Oversized Turbine", "reason": "exceeds_capacity"},
            ],
        )
        self.assertEqual(data["greedy"]["profit"], 160)
        self.assertEqual(data["greedy"]["weight"], 30)
        self.assertEqual(data["greedy"]["unused"], 20)
        self.assertEqual(data["greedy"]["selectedIds"], [1, 2])
        self.assertEqual(data["deltaProfit"], 60)
        self.assertIn("+$60", data["explanation"])

    def test_empty_inventory_returns_empty_status(self):
        proc = run_c_solver(50, [])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "empty")
        self.assertEqual(data["count"], 0)

    def test_all_oversized_returns_unreachable_status(self):
        items = [
            {"id": 7, "name": "Oversized Turbine", "weight": 65, "profit": 500},
        ]
        proc = run_c_solver(50, items)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "unreachable")
        self.assertEqual(data["dp"]["profit"], 0)
        self.assertEqual(data["dp"]["selectedIds"], [])
        self.assertEqual(
            data["dp"]["skipped"],
            [{"id": 7, "name": "Oversized Turbine", "reason": "exceeds_capacity"}],
        )

    def test_json_escaping_in_product_names(self):
        items = [
            {"id": 1, "name": 'Rack "A" \\ Unit', "weight": 10, "profit": 50},
        ]
        proc = run_c_solver(20, items)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["dp"]["selectedIds"], [1])

    def test_invalid_capacity_exits_nonzero_with_error_json(self):
        proc = run_c_solver(0, [])
        self.assertNotEqual(proc.returncode, 0)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "error")
        self.assertIn("error", data)


class TestWarehouseStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data_file = Path(self.tmp.name) / "warehouse.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_persists_products_and_capacity_across_reloads(self):
        from server import WarehouseStore

        store = WarehouseStore(self.data_file)
        self.assertEqual(store.get_state()["capacity"], 50)
        self.assertEqual(store.get_state()["products"], [])

        store.set_capacity(120)
        created = store.add_product("Industrial Server Rack", 10, 60)
        self.assertEqual(created["id"], 1)

        reloaded = WarehouseStore(self.data_file)
        state = reloaded.get_state()
        self.assertEqual(state["capacity"], 120)
        self.assertEqual(len(state["products"]), 1)
        self.assertEqual(state["products"][0]["name"], "Industrial Server Rack")

    def test_duplicate_name_case_insensitive_and_self_edit_allowed(self):
        from server import ConflictError, ValidationError, WarehouseStore

        store = WarehouseStore(self.data_file)
        p1 = store.add_product("Server Rack", 10, 60)
        store.add_product("MRI Coil", 20, 100)

        with self.assertRaises(ConflictError):
            store.add_product("server rack", 5, 20)

        updated = store.update_product(p1["id"], "server rack", 12, 75)
        self.assertEqual(updated["profit"], 75)

        with self.assertRaises(ConflictError):
            store.update_product(p1["id"], "mri coil", 12, 75)

        with self.assertRaises(ValidationError):
            store.add_product("X" * 40, 10, 10)

        with self.assertRaises(ValidationError):
            store.set_capacity(5001)

    def test_seed_preset_initializes_preset_on_first_run_and_host_resolution(self):
        import os
        from unittest.mock import patch
        from server import WarehouseStore, resolve_default_host

        store = WarehouseStore(self.data_file, seed_preset=True)
        state = store.get_state()
        self.assertEqual(state["capacity"], 50)
        self.assertEqual(len(state["products"]), 4)

        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_default_host(), "127.0.0.1")
        with patch.dict(os.environ, {"PORT": "10000"}, clear=True):
            self.assertEqual(resolve_default_host(), "0.0.0.0")
        with patch.dict(os.environ, {"HOST": "127.0.0.1", "PORT": "10000"}, clear=True):
            self.assertEqual(resolve_default_host(), "127.0.0.1")


class TestWarehouseAPI(unittest.TestCase):
    def setUp(self):
        from server import create_server

        self.tmp = tempfile.TemporaryDirectory()
        self.data_file = Path(self.tmp.name) / "warehouse.json"
        self.public_dir = Path(self.tmp.name) / "public"
        self.public_dir.mkdir(parents=True, exist_ok=True)
        (self.public_dir / "index.html").write_text("<html><body>OK</body></html>", encoding="utf-8")

        self.server = create_server(
            ("127.0.0.1", 0),
            data_path=self.data_file,
            public_dir=self.public_dir,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def request_json(self, method: str, path: str, body=None, raw_bytes=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = raw_bytes
        headers = {}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif raw_bytes is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read().decode("utf-8"))

    def test_crud_preset_optimize_and_error_handling(self):
        status, state = self.request_json("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertEqual(state["capacity"], 50)

        status, _ = self.request_json("PUT", "/api/capacity", {"capacity": 200})
        self.assertEqual(status, 200)

        status, bad = self.request_json("PUT", "/api/capacity", {"capacity": 9999})
        self.assertEqual(status, 400)
        self.assertIn("error", bad)

        status, created = self.request_json(
            "POST", "/api/products", {"name": "Pallet A", "weight": 15, "profit": 90}
        )
        self.assertEqual(status, 201)
        pid = created["product"]["id"]

        status, dup = self.request_json(
            "POST", "/api/products", {"name": "pallet a", "weight": 10, "profit": 50}
        )
        self.assertEqual(status, 409)
        self.assertIn("error", dup)

        status, malformed = self.request_json("POST", "/api/products", raw_bytes=b"{bad json")
        self.assertEqual(status, 400)
        self.assertIn("error", malformed)

        status, updated = self.request_json(
            "PUT", f"/api/products/{pid}", {"name": "Pallet A+", "weight": 18, "profit": 110}
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["product"]["profit"], 110)

        status, missing = self.request_json("DELETE", "/api/products/9999")
        self.assertEqual(status, 404)
        self.assertIn("error", missing)

        status, _ = self.request_json("POST", "/api/preset", {})
        self.assertEqual(status, 200)

        status, opt = self.request_json("POST", "/api/optimize", {"compare": True})
        self.assertEqual(status, 200)
        self.assertEqual(opt["status"], "ok")
        self.assertEqual(opt["dp"]["profit"], 220)
        self.assertEqual(opt["greedy"]["profit"], 160)
        self.assertEqual(opt["deltaProfit"], 60)

        status, _ = self.request_json("POST", "/api/clear", {})
        self.assertEqual(status, 200)
        status, empty_opt = self.request_json("POST", "/api/optimize", {"compare": True})
        self.assertEqual(status, 200)
        self.assertEqual(empty_opt["status"], "empty")

    def test_static_path_traversal_is_blocked(self):
        import http.client

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/../server.py")
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="ignore")
        conn.close()
        self.assertIn(resp.status, (403, 404))
        self.assertNotIn("WarehouseStore", body)

    def test_serves_image_asset_with_binary_mime_type(self):
        import http.client

        assets_dir = self.public_dir / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        (assets_dir / "warehouse-hero.jpg").write_bytes(b"\xff\xd8\xff\xe0test")

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/assets/warehouse-hero.jpg")
        resp = conn.getresponse()
        data = resp.read()
        content_type = resp.getheader("Content-Type")
        conn.close()

        self.assertEqual(resp.status, 200)
        self.assertEqual(content_type, "image/jpeg")
        self.assertEqual(data, b"\xff\xd8\xff\xe0test")


if __name__ == "__main__":
    unittest.main()
