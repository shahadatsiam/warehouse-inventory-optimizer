"""Local HTTP server, JSON disk store, and C solver bridge for Warehouse Inventory Optimizer."""

from __future__ import annotations

import json
import mimetypes
import os
import subprocess
import sys
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_PATH = Path(
    os.environ.get("DATA_FILE", str(ROOT_DIR / "data" / "warehouse.json"))
)
DEFAULT_PUBLIC_DIR = ROOT_DIR / "public"
DEFAULT_C_PATH = ROOT_DIR / "warehouse_optimizer.c"
BINARY_NAME = "warehouse_optimizer.exe" if sys.platform == "win32" else "warehouse_optimizer"
DEFAULT_EXE_PATH = ROOT_DIR / BINARY_NAME

LIMITS = {
    "maxItems": 50,
    "maxCapacity": 5000,
    "maxNameLen": 39,
    "maxProfit": 100000,
}

PRESET_CAPACITY = 50
PRESET_PRODUCTS = [
    {"name": "Industrial Server Rack", "weight": 10, "profit": 60},
    {"name": "Medical MRI Coil", "weight": 20, "profit": 100},
    {"name": "Solar Inverter Array", "weight": 30, "profit": 120},
    {"name": "Oversized Turbine", "weight": 65, "profit": 500},
]

_COMPILE_LOCK = threading.Lock()


class AppError(Exception):
    status_code = HTTPStatus.BAD_REQUEST


class ValidationError(AppError):
    status_code = HTTPStatus.BAD_REQUEST


class NotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND


class ConflictError(AppError):
    status_code = HTTPStatus.CONFLICT


class SolverError(AppError):
    status_code = HTTPStatus.INTERNAL_SERVER_ERROR


def _require_int(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be a whole number.")
    if value < minimum or value > maximum:
        raise ValidationError(f"{field} must be between {minimum} and {maximum}.")
    return value


def _require_name(value: Any) -> str:
    if not isinstance(value, str):
        raise ValidationError("Product name must be text.")
    cleaned = value.strip()
    if not cleaned:
        raise ValidationError("Product name cannot be empty.")
    if len(cleaned) > LIMITS["maxNameLen"]:
        raise ValidationError(
            f"Product name cannot exceed {LIMITS['maxNameLen']} characters."
        )
    if any(ch in cleaned for ch in ("\r", "\n")):
        raise ValidationError("Product name cannot contain line breaks.")
    return cleaned


class WarehouseStore:
    """Thread-safe JSON persistence for warehouse capacity and product catalog."""

    def __init__(
        self,
        data_path: Path = DEFAULT_DATA_PATH,
        seed_preset: bool | None = None,
    ) -> None:
        self.data_path = Path(data_path)
        if seed_preset is None:
            seed_preset = os.environ.get("SEED_PRESET", "").lower() in (
                "1",
                "true",
                "yes",
            )
        self.seed_preset = seed_preset
        self._lock = threading.Lock()
        self._state = self._load_or_init()

    def _load_or_init(self) -> dict[str, Any]:
        if self.data_path.exists():
            raw = json.loads(self.data_path.read_text(encoding="utf-8"))
            return {
                "capacity": int(raw.get("capacity", PRESET_CAPACITY)),
                "nextId": int(raw.get("nextId", 1)),
                "products": list(raw.get("products", [])),
            }
        if self.seed_preset:
            products = [{"id": idx, **item} for idx, item in enumerate(PRESET_PRODUCTS, start=1)]
            initial = {
                "capacity": PRESET_CAPACITY,
                "nextId": len(products) + 1,
                "products": products,
            }
        else:
            initial = {"capacity": PRESET_CAPACITY, "nextId": 1, "products": []}
        self._write_atomic(initial)
        return initial

    def _write_atomic(self, state: dict[str, Any]) -> None:
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=".warehouse_", suffix=".tmp", dir=str(self.data_path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, indent=2)
            os.replace(tmp_name, self.data_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def _snapshot(self) -> dict[str, Any]:
        return {
            "capacity": self._state["capacity"],
            "products": [dict(item) for item in self._state["products"]],
            "limits": dict(LIMITS),
        }

    def _has_duplicate_name(self, name: str, exclude_id: int | None = None) -> bool:
        target = name.casefold()
        return any(
            item["id"] != exclude_id and item["name"].casefold() == target
            for item in self._state["products"]
        )

    def get_state(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot()

    def set_capacity(self, capacity: Any) -> dict[str, Any]:
        valid = _require_int(capacity, "Capacity", 1, LIMITS["maxCapacity"])
        with self._lock:
            self._state["capacity"] = valid
            self._write_atomic(self._state)
            return self._snapshot()

    def add_product(self, name: Any, weight: Any, profit: Any) -> dict[str, Any]:
        clean_name = _require_name(name)
        valid_weight = _require_int(weight, "Space required", 1, LIMITS["maxCapacity"])
        valid_profit = _require_int(profit, "Net profit", 1, LIMITS["maxProfit"])

        with self._lock:
            if len(self._state["products"]) >= LIMITS["maxItems"]:
                raise ValidationError(
                    f"Maximum catalog limit ({LIMITS['maxItems']} items) reached."
                )
            if self._has_duplicate_name(clean_name):
                raise ConflictError(
                    f"A product named '{clean_name}' already exists."
                )

            product = {
                "id": self._state["nextId"],
                "name": clean_name,
                "weight": valid_weight,
                "profit": valid_profit,
            }
            self._state["nextId"] += 1
            self._state["products"].append(product)
            self._write_atomic(self._state)
            return dict(product)

    def update_product(
        self, product_id: int, name: Any, weight: Any, profit: Any
    ) -> dict[str, Any]:
        clean_name = _require_name(name)
        valid_weight = _require_int(weight, "Space required", 1, LIMITS["maxCapacity"])
        valid_profit = _require_int(profit, "Net profit", 1, LIMITS["maxProfit"])

        with self._lock:
            target = next(
                (item for item in self._state["products"] if item["id"] == product_id),
                None,
            )
            if target is None:
                raise NotFoundError(f"Product #{product_id} not found.")
            if self._has_duplicate_name(clean_name, exclude_id=product_id):
                raise ConflictError(
                    f"A product named '{clean_name}' already exists."
                )

            target["name"] = clean_name
            target["weight"] = valid_weight
            target["profit"] = valid_profit
            self._write_atomic(self._state)
            return dict(target)

    def delete_product(self, product_id: int) -> dict[str, Any]:
        with self._lock:
            before = len(self._state["products"])
            self._state["products"] = [
                item for item in self._state["products"] if item["id"] != product_id
            ]
            if len(self._state["products"]) == before:
                raise NotFoundError(f"Product #{product_id} not found.")
            self._write_atomic(self._state)
            return self._snapshot()

    def load_preset(self) -> dict[str, Any]:
        with self._lock:
            products = []
            for idx, item in enumerate(PRESET_PRODUCTS, start=1):
                products.append({"id": idx, **item})
            self._state = {
                "capacity": PRESET_CAPACITY,
                "nextId": len(products) + 1,
                "products": products,
            }
            self._write_atomic(self._state)
            return self._snapshot()

    def clear(self) -> dict[str, Any]:
        with self._lock:
            self._state["products"] = []
            self._state["nextId"] = 1
            self._write_atomic(self._state)
            return self._snapshot()


def ensure_binary(
    c_path: Path = DEFAULT_C_PATH, exe_path: Path = DEFAULT_EXE_PATH
) -> None:
    """Compile warehouse_optimizer.c if the executable is missing or stale."""
    with _COMPILE_LOCK:
        needs_build = not exe_path.exists()
        if not needs_build and c_path.exists():
            needs_build = c_path.stat().st_mtime > exe_path.stat().st_mtime
        if not needs_build:
            return
        if not c_path.exists():
            raise SolverError(f"C source file not found: {c_path}")

        proc = subprocess.run(
            ["gcc", "-Wall", "-Wextra", str(c_path), "-o", str(exe_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise SolverError(f"Failed to compile C solver: {proc.stderr.strip()}")


def solve_via_c(
    capacity: int,
    products: list[dict[str, Any]],
    exe_path: Path = DEFAULT_EXE_PATH,
    c_path: Path = DEFAULT_C_PATH,
) -> dict[str, Any]:
    """Invoke warehouse_optimizer.exe --solve-json and parse its JSON response."""
    ensure_binary(c_path=c_path, exe_path=exe_path)

    lines = [f"{capacity} {len(products)}"]
    for item in products:
        lines.append(f"{item['id']} {item['weight']} {item['profit']}")
        lines.append(item["name"])
    payload = "\n".join(lines) + "\n"

    try:
        proc = subprocess.run(
            [str(exe_path), "--solve-json"],
            input=payload,
            text=True,
            capture_output=True,
            timeout=10,
        )
    except subprocess.TimeoutExpired as exc:
        raise SolverError("C optimization solver timed out.") from exc

    if not proc.stdout.strip():
        raise SolverError(f"C solver produced no output (exit {proc.returncode}).")

    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise SolverError(f"Invalid JSON from C solver: {exc}") from exc

    if proc.returncode != 0 or result.get("status") == "error":
        raise SolverError(result.get("error", "C solver returned an error."))
    return result


class WarehouseHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        store: WarehouseStore,
        public_dir: Path,
        exe_path: Path,
        c_path: Path,
        quiet: bool = False,
    ) -> None:
        self.store = store
        self.public_dir = Path(public_dir).resolve()
        self.exe_path = Path(exe_path)
        self.c_path = Path(c_path)
        self.quiet = quiet
        super().__init__(server_address, WarehouseRequestHandler)


class WarehouseRequestHandler(BaseHTTPRequestHandler):
    server: WarehouseHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        if not self.server.quiet:
            super().log_message(format, *args)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self, required: bool = True) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            if required:
                raise ValidationError("Request body is required.")
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Malformed JSON request body.") from exc
        if not isinstance(data, dict):
            raise ValidationError("JSON body must be an object.")
        return data

    def _parse_product_id(self, path: str) -> int | None:
        prefix = "/api/products/"
        if not path.startswith(prefix):
            return None
        tail = path[len(prefix) :]
        if not tail.isdigit():
            raise ValidationError("Product ID must be a positive integer.")
        return int(tail)

    def _serve_static(self, raw_path: str) -> None:
        rel = unquote(raw_path).lstrip("/")
        if not rel:
            rel = "index.html"
        if ".." in Path(rel).parts:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Access denied."})
            return

        candidate = (self.server.public_dir / rel).resolve()
        try:
            candidate.relative_to(self.server.public_dir)
        except ValueError:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Access denied."})
            return

        if not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "File not found."})
            return

        mime_type, _ = mimetypes.guess_type(str(candidate))
        mime_type = mime_type or "application/octet-stream"
        if mime_type.startswith("text/") or mime_type in (
            "application/javascript",
            "application/json",
        ):
            content_type = f"{mime_type}; charset=utf-8"
        else:
            content_type = mime_type
        content = candidate.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _handle_api_error(self, exc: AppError) -> None:
        self._send_json(int(exc.status_code), {"error": str(exc)})

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/state":
            self._send_json(HTTPStatus.OK, self.server.store.get_state())
            return
        if path.startswith("/api/"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint."})
            return
        self._serve_static(path)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/products":
                body = self._read_json_body()
                product = self.server.store.add_product(
                    body.get("name"), body.get("weight"), body.get("profit")
                )
                self._send_json(
                    HTTPStatus.CREATED,
                    {"product": product, "state": self.server.store.get_state()},
                )
            elif path == "/api/preset":
                self._read_json_body(required=False)
                self._send_json(HTTPStatus.OK, {"state": self.server.store.load_preset()})
            elif path == "/api/clear":
                self._read_json_body(required=False)
                self._send_json(HTTPStatus.OK, {"state": self.server.store.clear()})
            elif path == "/api/optimize":
                body = self._read_json_body(required=False)
                compare = bool(body.get("compare", True))
                state = self.server.store.get_state()
                result = solve_via_c(
                    state["capacity"],
                    state["products"],
                    exe_path=self.server.exe_path,
                    c_path=self.server.c_path,
                )
                result["compare"] = compare
                self._send_json(HTTPStatus.OK, result)
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint."})
        except AppError as exc:
            self._handle_api_error(exc)

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/capacity":
                body = self._read_json_body()
                state = self.server.store.set_capacity(body.get("capacity"))
                self._send_json(HTTPStatus.OK, {"state": state})
                return

            product_id = self._parse_product_id(path)
            if product_id is not None:
                body = self._read_json_body()
                product = self.server.store.update_product(
                    product_id, body.get("name"), body.get("weight"), body.get("profit")
                )
                self._send_json(
                    HTTPStatus.OK,
                    {"product": product, "state": self.server.store.get_state()},
                )
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint."})
        except AppError as exc:
            self._handle_api_error(exc)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        try:
            product_id = self._parse_product_id(path)
            if product_id is not None:
                state = self.server.store.delete_product(product_id)
                self._send_json(HTTPStatus.OK, {"state": state})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint."})
        except AppError as exc:
            self._handle_api_error(exc)


def resolve_default_host() -> str:
    if "HOST" in os.environ:
        return os.environ["HOST"]
    return "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"


def create_server(
    address: tuple[str, int] | None = None,
    data_path: Path = DEFAULT_DATA_PATH,
    public_dir: Path = DEFAULT_PUBLIC_DIR,
    exe_path: Path = DEFAULT_EXE_PATH,
    c_path: Path = DEFAULT_C_PATH,
    quiet: bool = True,
) -> WarehouseHTTPServer:
    host = resolve_default_host()
    port = int(os.environ.get("PORT", "8000"))
    bind_addr = address or (host, port)
    store = WarehouseStore(data_path=data_path)
    return WarehouseHTTPServer(
        bind_addr,
        store=store,
        public_dir=public_dir,
        exe_path=exe_path,
        c_path=c_path,
        quiet=quiet,
    )


if __name__ == "__main__":
    ensure_binary()
    httpd = create_server(quiet=False)
    host, port = httpd.server_address
    print(f"Warehouse Inventory Optimizer running at http://{host}:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        httpd.server_close()
