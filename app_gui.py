"""
Servidor local y lanzador para GröbnerStudio (Interfaz Web Moderna).
Ejecutar con:
    python app_gui.py
"""

from dataclasses import asdict
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import threading
import webbrowser

from solver_grobner import SudokuGrobnerSolver, valid_box_shapes
from sudoku_generator import FAMOUS_PUZZLES_9X9, SHIDOKU_4X4_EXAMPLES, SudokuGenerator


WEB_DIR = Path(__file__).resolve().parent / "web"

# Todos los tamaños n×n (4..16) con al menos una subcuadrícula rectangular real (r >= 2, c >= 2)
SUPPORTED_SHAPES: dict[int, list[tuple[int, int]]] = {}
for _n in range(4, 17):
    _shapes = []
    for _r, _c in valid_box_shapes(_n):
        if _r >= 2 and _c >= 2:
            _shapes.append((_r, _c))
            if _r != _c:
                _shapes.append((_c, _r))
    if _shapes:
        SUPPORTED_SHAPES[_n] = _shapes

# Caché de motores F_2 preconstruidos por (size, box_r, box_c)
_SOLVER_CACHE: dict[tuple[int, int, int], SudokuGrobnerSolver] = {}
_CACHE_LOCK = threading.Lock()


def get_solver(size: int, box_r: int | None = None, box_c: int | None = None) -> SudokuGrobnerSolver:
    if size not in SUPPORTED_SHAPES:
        raise ValueError(f"Tamaño no soportado: {size}")
    if box_r is None or box_c is None:
        box_r, box_c = SUPPORTED_SHAPES[size][0]
    if box_r * box_c != size:
        raise ValueError(f"Forma de bloque inválida ({box_r}×{box_c}) para tamaño {size}")

    key = (size, box_r, box_c)
    with _CACHE_LOCK:
        solver = _SOLVER_CACHE.get(key)
        if solver is None:
            solver = SudokuGrobnerSolver(size=size, box_rows=box_r, box_cols=box_c)
            _SOLVER_CACHE[key] = solver
        return solver


def build_presets_payload() -> dict:
    presets = {}
    for name, grid in FAMOUS_PUZZLES_9X9.items():
        presets[name] = {"size": 9, "box_r": 3, "box_c": 3, "grid": grid}
    for name, grid in SHIDOKU_4X4_EXAMPLES.items():
        presets[name] = {"size": 4, "box_r": 2, "box_c": 2, "grid": grid}
    return presets


class GroebnerHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def log_message(self, format, *args):
        # Mantener consola limpia
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def _send_json(self, data: dict, status: int = HTTPStatus.OK):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self):
        if self.path == "/api/meta":
            ideal_meta = {}
            for sz, shapes in SUPPORTED_SHAPES.items():
                for br, bc in shapes:
                    solver = get_solver(sz, br, bc)
                    ideal_meta[f"{sz}:{br}x{bc}"] = {
                        "num_vars": solver.num_vars,
                        "num_u": len(solver._u_masks),
                        "num_q": solver._num_q_generators,
                    }
            self._send_json(
                {
                    "sizes": {str(k): v for k, v in SUPPORTED_SHAPES.items()},
                    "ideals": ideal_meta,
                    "presets": build_presets_payload(),
                }
            )
            return
        if self.path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        try:
            self._handle_post()
        except Exception as exc:
            self._send_json({"error": f"Error interno del servidor: {exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    def _handle_post(self):
        try:
            payload = self._read_json()
        except Exception as exc:
            self._send_json({"error": f"JSON inválido: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return

        if self.path == "/api/generate":
            size = int(payload.get("size", 9))
            box_r = payload.get("box_r")
            box_c = payload.get("box_c")
            box_r = int(box_r) if box_r is not None else None
            box_c = int(box_c) if box_c is not None else None
            clues_ratio = float(payload.get("clues_ratio", 0.38))
            ensure_unique = bool(payload.get("ensure_unique", True))

            try:
                solver = get_solver(size, box_r, box_c)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            puzzle = SudokuGenerator.generate_puzzle(
                size=solver.size,
                box_r=solver.box_rows,
                box_c=solver.box_cols,
                clues_ratio=clues_ratio,
                ensure_unique=ensure_unique,
            )
            self._send_json(
                {
                    "puzzle": puzzle,
                    "ideal": {
                        "num_vars": solver.num_vars,
                        "num_u": len(solver._u_masks),
                        "num_q": solver._num_q_generators,
                    },
                }
            )
            return

        if self.path == "/api/solve":
            size = int(payload.get("size", 9))
            box_r = payload.get("box_r")
            box_c = payload.get("box_c")
            box_r = int(box_r) if box_r is not None else None
            box_c = int(box_c) if box_c is not None else None
            grid = payload.get("grid")
            check_uniqueness = bool(payload.get("check_uniqueness", True))
            record_trace = bool(payload.get("record_trace", False))

            if not isinstance(grid, list) or len(grid) != size:
                self._send_json({"error": "Dimensiones del tablero inválidas"}, status=HTTPStatus.BAD_REQUEST)
                return

            try:
                solver = get_solver(size, box_r, box_c)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return

            solved_grid, stats = solver.solve(
                grid, check_uniqueness=check_uniqueness, record_trace=record_trace
            )
            stats_out = dict(stats)
            stats_out["trace"] = [asdict(step) for step in stats.get("trace", [])]
            self._send_json({"solved_grid": solved_grid, "stats": stats_out})
            return

        self._send_json({"error": "Endpoint no encontrado"}, status=HTTPStatus.NOT_FOUND)


def find_free_port(preferred: int = 8765) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return sock.getsockname()[1]
            except OSError:
                continue
    return 0


def start_server(port: int | None = None, open_browser: bool = True):
    chosen_port = find_free_port(8765 if port is None else port)
    server = ThreadingHTTPServer(("127.0.0.1", chosen_port), GroebnerHandler)
    url = f"http://127.0.0.1:{chosen_port}"
    print(f"GröbnerStudio activo en {url}")
    print("Presiona Ctrl+C en esta consola para detener el servidor.")
    if open_browser:
        threading.Timer(0.35, lambda: webbrowser.open(url)).start()
    return server


if __name__ == "__main__":
    srv = start_server(open_browser=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
        srv.server_close()
