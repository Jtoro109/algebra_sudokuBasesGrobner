"""
Interfaz Gráfica de Escritorio (Desktop GUI) para el Solucionador de Sudoku con Bases de Gröbner.
Permite:
- Diseñar / editar el Sudoku directamente (modo 4x4 o 9x9).
- Resolver usando el motor algebraico de Gröbner.
- Cargar ejemplos predefinidos.
- Ver estadísticas algebraicas en tiempo real (polinomios generados, tamaño de base, tiempo).
"""

import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from solver_grobner import SudokuGrobnerSolver


class SudokuApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sudoku Gröbner Solver | Álgebra Computacional")
        self.geometry("720x800")
        self.minsize(650, 720)
        self.configure(bg="#0f172a")

        self.current_size = tk.IntVar(value=4)
        self.cells = {}
        self.solver = None

        self._create_styles()
        self._build_ui()
        self._switch_grid_size()

    def _create_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#0f172a")
        style.configure("Header.TLabel", background="#0f172a", foreground="#38bdf8", font=("Segoe UI", 18, "bold"))
        style.configure("Sub.TLabel", background="#0f172a", foreground="#94a3b8", font=("Segoe UI", 10))
        style.configure("Stats.TLabel", background="#1e293b", foreground="#f8fafc", font=("Consolas", 10))

    def _build_ui(self):
        # 1. Header
        header_frame = ttk.Frame(self)
        header_frame.pack(fill="x", padx=20, pady=(15, 5))

        title = ttk.Label(header_frame, text="Sudoku Gröbner Solver", style="Header.TLabel")
        title.pack(anchor="center")

        subtitle = ttk.Label(
            header_frame,
            text="Solución exacta mediante ideales polinomiales y Bases de Gröbner",
            style="Sub.TLabel"
        )
        subtitle.pack(anchor="center", pady=(2, 10))

        # 2. Controles superiores (Tamaño y Preajustes)
        ctrl_frame = ttk.Frame(self)
        ctrl_frame.pack(fill="x", padx=20, pady=5)

        ttk.Label(ctrl_frame, text="Tamaño:", foreground="#e2e8f0", background="#0f172a", font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 8))
        
        rb4 = tk.Radiobutton(
            ctrl_frame, text="4 x 4 (Instantáneo)", variable=self.current_size, value=4,
            command=self._switch_grid_size, bg="#0f172a", fg="#38bdf8", selectcolor="#1e293b",
            activebackground="#0f172a", activeforeground="#38bdf8", font=("Segoe UI", 10)
        )
        rb4.pack(side="left", padx=5)

        rb9 = tk.Radiobutton(
            ctrl_frame, text="9 x 9 (Estándar)", variable=self.current_size, value=9,
            command=self._switch_grid_size, bg="#0f172a", fg="#38bdf8", selectcolor="#1e293b",
            activebackground="#0f172a", activeforeground="#38bdf8", font=("Segoe UI", 10)
        )
        rb9.pack(side="left", padx=5)

        btn_sample = tk.Button(
            ctrl_frame, text="Cargar Ejemplo", command=self._load_sample,
            bg="#334155", fg="#f8fafc", activebackground="#475569", activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=4, cursor="hand2"
        )
        btn_sample.pack(side="right", padx=5)

        btn_clear = tk.Button(
            ctrl_frame, text="Limpiar", command=self._clear_board,
            bg="#475569", fg="#f8fafc", activebackground="#64748b", activeforeground="#ffffff",
            font=("Segoe UI", 9), relief="flat", padx=10, pady=4, cursor="hand2"
        )
        btn_clear.pack(side="right", padx=5)

        # 3. Contenedor de la cuadrícula
        self.board_container = tk.Frame(self, bg="#1e293b", bd=2, relief="solid")
        self.board_container.pack(pady=15, padx=20)

        # 4. Botones de acción principales
        action_frame = ttk.Frame(self)
        action_frame.pack(fill="x", padx=20, pady=5)

        self.btn_solve = tk.Button(
            action_frame, text="Calcular Base de Gröbner y Resolver",
            command=self._solve_sudoku, bg="#0284c7", fg="#ffffff",
            activebackground="#0369a1", activeforeground="#ffffff",
            font=("Segoe UI", 12, "bold"), relief="flat", pady=8, cursor="hand2"
        )
        self.btn_solve.pack(fill="x")

        # 5. Panel de Estadísticas y Resultados Matemáticos
        self.stats_card = tk.LabelFrame(
            self, text=" Reporte Algebraico ", bg="#1e293b", fg="#38bdf8",
            font=("Segoe UI", 10, "bold"), padx=12, pady=10
        )
        self.stats_card.pack(fill="both", expand=True, padx=20, pady=(10, 15))

        self.lbl_status = tk.Label(
            self.stats_card, text="Estado: Esperando entrada de datos...",
            bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 10), anchor="w"
        )
        self.lbl_status.pack(fill="x")

        self.txt_stats = tk.Text(
            self.stats_card, height=6, bg="#0f172a", fg="#a5f3fc",
            font=("Consolas", 10), bd=0, padx=8, pady=8, state="disabled"
        )
        self.txt_stats.pack(fill="both", expand=True, pady=(5, 0))

    def _switch_grid_size(self):
        size = self.current_size.get()
        self.solver = SudokuGrobnerSolver(size=size)
        self._render_grid(size)

    def _render_grid(self, size):
        for widget in self.board_container.winfo_children():
            widget.destroy()
        self.cells = {}

        box_r = 2 if size == 4 else 3
        box_c = 2 if size == 4 else 3
        cell_font = ("Consolas", 20 if size == 4 else 14, "bold")
        cell_w = 4 if size == 4 else 2

        for i in range(size):
            for j in range(size):
                pad_top = 4 if (i % box_r == 0 and i != 0) else 1
                pad_bottom = 4 if ((i + 1) % box_r == 0 and i != size - 1) else 1
                pad_left = 4 if (j % box_c == 0 and j != 0) else 1
                pad_right = 4 if ((j + 1) % box_c == 0 and j != size - 1) else 1

                entry = tk.Entry(
                    self.board_container, width=cell_w, font=cell_font,
                    justify="center", bg="#0f172a", fg="#f8fafc",
                    insertbackground="#38bdf8", bd=1, relief="solid"
                )
                entry.grid(row=i, column=j, padx=(pad_left, pad_right), pady=(pad_top, pad_bottom), ipady=6 if size == 4 else 2)
                self.cells[(i, j)] = entry

    def _clear_board(self):
        for entry in self.cells.values():
            entry.delete(0, tk.END)
            entry.config(fg="#f8fafc", bg="#0f172a")
        self._update_stats_display("Tablero limpio. Introduce números o carga un ejemplo.")

    def _load_sample(self):
        self._clear_board()
        size = self.current_size.get()
        if size == 4:
            sample = [
                [1, 0, 0, 4],
                [0, 0, 0, 0],
                [0, 0, 4, 0],
                [2, 0, 0, 1]
            ]
        else:
            sample = [
                [5, 3, 0, 0, 7, 0, 0, 0, 0],
                [6, 0, 0, 1, 9, 5, 0, 0, 0],
                [0, 9, 8, 0, 0, 0, 0, 6, 0],
                [8, 0, 0, 0, 6, 0, 0, 0, 3],
                [4, 0, 0, 8, 0, 3, 0, 0, 1],
                [7, 0, 0, 0, 2, 0, 0, 0, 6],
                [0, 6, 0, 0, 0, 0, 2, 8, 0],
                [0, 0, 0, 4, 1, 9, 0, 0, 5],
                [0, 0, 0, 0, 8, 0, 0, 7, 9]
            ]

        for i in range(size):
            for j in range(size):
                if sample[i][j] != 0:
                    self.cells[(i, j)].insert(0, str(sample[i][j]))
                    self.cells[(i, j)].config(fg="#38bdf8")
        self._update_stats_display(f"Ejemplo {size}x{size} cargado con éxito.")

    def _get_grid_data(self):
        size = self.current_size.get()
        grid = []
        for i in range(size):
            row = []
            for j in range(size):
                val_str = self.cells[(i, j)].get().strip()
                if not val_str:
                    row.append(0)
                else:
                    try:
                        val = int(val_str)
                        if 1 <= val <= size:
                            row.append(val)
                        else:
                            messagebox.showerror("Error de rango", f"En posición ({i+1}, {j+1}): El valor debe estar entre 1 y {size}.")
                            return None
                    except ValueError:
                        messagebox.showerror("Error de formato", f"En posición ({i+1}, {j+1}): '{val_str}' no es un número válido.")
                        return None
            grid.append(row)
        return grid

    def _solve_sudoku(self):
        grid = self._get_grid_data()
        if grid is None:
            return

        self.btn_solve.config(state="disabled", text="Calculando Base de Gröbner...")
        self.lbl_status.config(text="Generando sistema polinomial y ejecutando Buchberger...", fg="#fbbf24")

        # Ejecutamos en segundo plano para no congelar la GUI
        def worker():
            solved_grid, stats = self.solver.solve(grid)
            self.after(0, lambda: self._on_solved(grid, solved_grid, stats))

        threading.Thread(target=worker, daemon=True).start()

    def _on_solved(self, initial_grid, solved_grid, stats):
        self.btn_solve.config(state="normal", text="Calcular Base de Gröbner y Resolver")
        size = self.current_size.get()

        if solved_grid:
            self.lbl_status.config(text="✓ Solución exacta encontrada con éxito", fg="#4ade80")
            for i in range(size):
                for j in range(size):
                    self.cells[(i, j)].delete(0, tk.END)
                    self.cells[(i, j)].insert(0, str(solved_grid[i][j]))
                    if initial_grid[i][j] != 0:
                        self.cells[(i, j)].config(fg="#38bdf8")  # Pistas iniciales
                    else:
                        self.cells[(i, j)].config(fg="#4ade80", bg="#1e293b")  # Celdas calculadas
            
            report = (
                f"• Estado: Sistema Consistente (Variedad Algebraica Unipuntual)\n"
                f"• Polinomios en el ideal inicial: {stats['total_polynomials']}\n"
                f"• Polinomios en la Base de Gröbner Reducida: {stats['basis_size']}\n"
                f"• Tiempo construcción del ideal: {stats['build_time']:.4f} s\n"
                f"• Tiempo cálculo Base de Gröbner: {stats['grobner_time']:.4f} s\n"
                f"• Tiempo total algebraico: {stats['total_time']:.4f} s"
            )
            self._update_stats_display(report)
        else:
            self.lbl_status.config(text="✗ Sudoku inconsistente o sin solución", fg="#f87171")
            report = (
                f"• Estado: 1 ∈ <G> (Ideal unidad / Hilbert Nullstellensatz)\n"
                f"• Motivo: {stats.get('reason', 'Sin solución')}\n"
                f"• Polinomios generados: {stats.get('total_polynomials', 0)}\n"
                f"• Tiempo de cálculo: {stats.get('total_time', 0):.4f} s"
            )
            self._update_stats_display(report)

    def _update_stats_display(self, text):
        self.txt_stats.config(state="normal")
        self.txt_stats.delete("1.0", tk.END)
        self.txt_stats.insert("1.0", text)
        self.txt_stats.config(state="disabled")


if __name__ == "__main__":
    app = SudokuApp()
    app.mainloop()
