(() => {
  const state = {
    sizes: {},        // size -> [[br, bc], ...]
    ideals: {},       // "size:brxbc" -> { num_vars, num_u, num_q }
    presets: {},      // name -> { size, box_r, box_c, grid }
    size: 9,
    boxR: 3,
    boxC: 3,
    cluesSet: new Set(), // "r,c" keys for original clues
    lastStats: null,
    basisFilter: "ones",
    trace: [],
    traceIdx: 0,
    playTimer: null,
    genSeq: 0,
    cellInputs: [],   // 2D array [r][c] -> HTMLInputElement
  };

  // DOM helpers
  const $ = (id) => document.getElementById(id);

  const els = {
    ringSubtitle: $("ringSubtitle"),
    navLab: $("navLab"),
    navTheory: $("navTheory"),
    viewLab: $("viewLab"),
    viewTheory: $("viewTheory"),
    themeToggle: $("themeToggle"),
    themeIcon: $("themeIcon"),
    themeLabel: $("themeLabel"),
    sizeSelect: $("sizeSelect"),
    shapeSelect: $("shapeSelect"),
    densityRange: $("densityRange"),
    densityVal: $("densityVal"),
    btnGenerate: $("btnGenerate"),
    presetSelect: $("presetSelect"),
    btnLoadPreset: $("btnLoadPreset"),
    sudokuGrid: $("sudokuGrid"),
    boardMetaText: $("boardMetaText"),
    chkUniqueness: $("chkUniqueness"),
    btnSolve: $("btnSolve"),
    btnStep: $("btnStep"),
    btnClearSolution: $("btnClearSolution"),
    btnClearAll: $("btnClearAll"),
    statusBadge: $("statusBadge"),
    elapsedTime: $("elapsedTime"),
    chipValid: $("chipValid"),
    chipCor: $("chipCor"),
    chipLemma: $("chipLemma"),
    verdictText: $("verdictText"),
    statVars: $("statVars"),
    statU: $("statU"),
    statQ: $("statQ"),
    statP: $("statP"),
    mLinear: $("mLinear"),
    mSPoly: $("mSPoly"),
    mURed: $("mURed"),
    mDeg2: $("mDeg2"),
    mBranches: $("mBranches"),
    mUnsat: $("mUnsat"),
    basisList: $("basisList"),
    basisSearch: $("basisSearch"),
    traceList: $("traceList"),
    traceProgress: $("traceProgress"),
    btnStepReset: $("btnStepReset"),
    btnStepPrev: $("btnStepPrev"),
    btnStepPlay: $("btnStepPlay"),
    btnStepNext: $("btnStepNext"),
    btnStepEnd: $("btnStepEnd"),
  };

  // ---------------------------------------------------------------------------
  // API Helpers
  // ---------------------------------------------------------------------------
  async function apiGet(url) {
    const res = await fetch(url);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function apiPost(url, payload) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  // ---------------------------------------------------------------------------
  // Initialization
  // ---------------------------------------------------------------------------
  async function init() {
    const meta = await apiGet("/api/meta");
    state.sizes = meta.sizes;
    state.ideals = meta.ideals || {};
    state.presets = meta.presets;

    // Populate sizes
    const sizeKeys = Object.keys(state.sizes).map(Number).sort((a, b) => a - b);
    els.sizeSelect.innerHTML = "";
    for (const n of sizeKeys) {
      const opt = document.createElement("option");
      opt.value = n;
      opt.textContent = `${n}×${n}`;
      if (n === 9) opt.selected = true;
      els.sizeSelect.appendChild(opt);
    }

    // Populate presets
    for (const [name, item] of Object.entries(state.presets)) {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = `${item.size}×${item.size} · ${name}`;
      els.presetSelect.appendChild(opt);
    }

    bindEvents();
    onSizeChanged(9, true);
  }

  function bindEvents() {
    // View switcher
    els.navLab.addEventListener("click", () => switchMainView("lab"));
    els.navTheory.addEventListener("click", () => switchMainView("theory"));

    // Theme toggle
    els.themeToggle.addEventListener("click", () => {
      const html = document.documentElement;
      const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
      html.setAttribute("data-theme", next);
      els.themeIcon.textContent = next === "dark" ? "☀" : "☾";
      els.themeLabel.textContent = next === "dark" ? "Claro" : "Oscuro";
    });

    // Config changes
    els.sizeSelect.addEventListener("change", () => {
      onSizeChanged(Number(els.sizeSelect.value), true);
    });

    els.shapeSelect.addEventListener("change", () => {
      const [br, bc] = els.shapeSelect.value.split("x").map(Number);
      state.boxR = br;
      state.boxC = bc;
      renderGrid();
      updateIdealHeaderPreview();
      generateRandomPuzzle();
    });

    els.densityRange.addEventListener("input", () => {
      els.densityVal.textContent = `${els.densityRange.value}%`;
    });

    // Board actions
    els.btnGenerate.addEventListener("click", generateRandomPuzzle);
    els.btnLoadPreset.addEventListener("click", () => {
      const name = els.presetSelect.value;
      if (name && state.presets[name]) {
        loadPreset(state.presets[name]);
      }
    });

    els.btnSolve.addEventListener("click", () => runSolve(false));
    els.btnStep.addEventListener("click", () => runSolve(true));
    els.btnClearSolution.addEventListener("click", clearSolutionOnly);
    els.btnClearAll.addEventListener("click", clearAllBoard);

    // Inspector subtabs
    document.querySelectorAll(".subtab").forEach((btn) => {
      btn.addEventListener("click", () => switchSubtab(btn.dataset.subtab));
    });

    // Basis filters
    document.querySelectorAll(".fpill").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".fpill").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.basisFilter = btn.dataset.filter;
        renderBasisList();
      });
    });

    els.basisSearch.addEventListener("input", renderBasisList);

    // Trace playback
    els.btnStepReset.addEventListener("click", () => goToTraceStep(0));
    els.btnStepPrev.addEventListener("click", () => goToTraceStep(Math.max(0, state.traceIdx - 1)));
    els.btnStepNext.addEventListener("click", () => goToTraceStep(Math.min(state.trace.length, state.traceIdx + 1)));
    els.btnStepEnd.addEventListener("click", () => goToTraceStep(state.trace.length));
    els.btnStepPlay.addEventListener("click", togglePlayTrace);
  }

  function switchMainView(view) {
    const isLab = view === "lab";
    els.navLab.classList.toggle("active", isLab);
    els.navTheory.classList.toggle("active", !isLab);
    els.viewLab.classList.toggle("hidden", !isLab);
    els.viewTheory.classList.toggle("hidden", isLab);
  }

  function switchSubtab(name) {
    document.querySelectorAll(".subtab").forEach((b) => {
      b.classList.toggle("active", b.dataset.subtab === name);
    });
    $("paneBasis").classList.toggle("active", name === "basis");
    $("paneTrace").classList.toggle("active", name === "trace");
  }

  // ---------------------------------------------------------------------------
  // Grid Setup & Interaction
  // ---------------------------------------------------------------------------
  function onSizeChanged(n, autoGenerate = false) {
    stopPlayTrace();
    state.size = n;
    els.sizeSelect.value = String(n);

    const shapes = state.sizes[String(n)] || [[Math.sqrt(n), Math.sqrt(n)]];
    els.shapeSelect.innerHTML = "";
    for (const [br, bc] of shapes) {
      const opt = document.createElement("option");
      opt.value = `${br}x${bc}`;
      opt.textContent = `${br}×${bc}`;
      els.shapeSelect.appendChild(opt);
    }
    // Default to most square shape (last in list)
    const [defBr, defBc] = shapes[shapes.length - 1];
    state.boxR = defBr;
    state.boxC = defBc;
    els.shapeSelect.value = `${defBr}x${defBc}`;

    renderGrid();
    updateIdealHeaderPreview();
    if (autoGenerate) {
      generateRandomPuzzle();
    }
  }

  function renderGrid() {
    const n = state.size;
    const br = state.boxR;
    const bc = state.boxC;
    const gridEl = els.sudokuGrid;

    // Responsive cell sizing so 4x4 through 16x16 fit neatly
    let cellPx = 48;
    let fontPx = 19;
    if (n <= 4) { cellPx = 68; fontPx = 26; }
    else if (n <= 6) { cellPx = 56; fontPx = 22; }
    else if (n <= 9) { cellPx = 46; fontPx = 19; }
    else if (n <= 12) { cellPx = 36; fontPx = 14; }
    else { cellPx = 29; fontPx = 12; }

    gridEl.style.gridTemplateColumns = `repeat(${n}, ${cellPx}px)`;
    gridEl.style.setProperty("--cell-size", `${cellPx}px`);
    gridEl.style.setProperty("--cell-font", `${fontPx}px`);
    gridEl.innerHTML = "";
    state.cellInputs = [];

    for (let r = 0; r < n; r++) {
      const rowArr = [];
      for (let c = 0; c < n; c++) {
        const inp = document.createElement("input");
        inp.type = "text";
        inp.inputMode = "numeric";
        inp.maxLength = n >= 10 ? 2 : 1;
        inp.className = "cell-input";
        inp.dataset.r = r;
        inp.dataset.c = c;

        if ((c + 1) % bc === 0 && c < n - 1) inp.classList.add("box-right");
        if ((r + 1) % br === 0 && r < n - 1) inp.classList.add("box-bottom");
        if (c === n - 1) inp.classList.add("last-col");
        if (r === n - 1) inp.classList.add("last-row");

        inp.addEventListener("focus", () => highlightPeers(r, c));
        inp.addEventListener("blur", clearPeerHighlight);
        inp.addEventListener("input", () => onCellInput(inp, r, c));
        inp.addEventListener("keydown", (e) => onCellKeyDown(e, r, c));

        gridEl.appendChild(inp);
        rowArr.push(inp);
      }
      state.cellInputs.push(rowArr);
    }

    updateBoardMeta();
  }

  function onCellInput(inp, r, c) {
    const cleaned = inp.value.replace(/[^0-9]/g, "");
    if (cleaned === "") {
      inp.value = "";
      state.cluesSet.delete(`${r},${c}`);
      inp.classList.remove("clue", "solved", "step-highlight");
    } else {
      const num = parseInt(cleaned, 10);
      if (num >= 1 && num <= state.size) {
        inp.value = String(num);
        state.cluesSet.add(`${r},${c}`);
        inp.classList.add("clue");
        inp.classList.remove("solved", "step-highlight");
      } else {
        inp.value = "";
      }
    }
    updateBoardMeta();
  }

  function onCellKeyDown(e, r, c) {
    const n = state.size;
    let nr = r;
    let nc = c;
    if (e.key === "ArrowUp") nr = (r - 1 + n) % n;
    else if (e.key === "ArrowDown") nr = (r + 1) % n;
    else if (e.key === "ArrowLeft") nc = (c - 1 + n) % n;
    else if (e.key === "ArrowRight") nc = (c + 1) % n;
    else return;

    e.preventDefault();
    state.cellInputs[nr][nc].focus();
  }

  function highlightPeers(r, c) {
    const n = state.size;
    const br = state.boxR;
    const bc = state.boxC;
    const boxRowStart = Math.floor(r / br) * br;
    const boxColStart = Math.floor(c / bc) * bc;

    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const sameBox =
          i >= boxRowStart && i < boxRowStart + br &&
          j >= boxColStart && j < boxColStart + bc;
        const isPeer = (i === r || j === c || sameBox) && !(i === r && j === c);
        state.cellInputs[i][j].classList.toggle("peer", isPeer);
      }
    }
  }

  function clearPeerHighlight() {
    for (const row of state.cellInputs) {
      for (const inp of row) {
        inp.classList.remove("peer");
      }
    }
  }

  function readGrid() {
    const n = state.size;
    const grid = [];
    for (let r = 0; r < n; r++) {
      const row = [];
      for (let c = 0; c < n; c++) {
        const v = parseInt(state.cellInputs[r][c].value, 10);
        row.push(Number.isFinite(v) && v >= 1 && v <= n ? v : 0);
      }
      grid.push(row);
    }
    return grid;
  }

  function writePuzzleToBoard(grid) {
    stopPlayTrace();
    const n = grid.length;
    state.cluesSet.clear();
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        const inp = state.cellInputs[r][c];
        inp.classList.remove("clue", "solved", "step-highlight");
        if (grid[r][c] !== 0) {
          inp.value = String(grid[r][c]);
          inp.classList.add("clue");
          state.cluesSet.add(`${r},${c}`);
        } else {
          inp.value = "";
        }
      }
    }
    updateBoardMeta();
    resetTelemetry(`Tablero ${n}×${n} listo. Pulsa Resolver para calcular la Base de Gröbner.`);
  }

  function updateBoardMeta() {
    const n = state.size;
    let clues = 0;
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        if (state.cellInputs[r][c].value.trim() !== "") clues++;
      }
    }
    const empty = n * n - clues;
    els.boardMetaText.textContent = `Pistas (P): ${clues} · Celdas vacías: ${empty}`;
    els.statP.textContent = String(clues);
  }

  function updateIdealHeaderPreview() {
    const n = state.size;
    const key = `${n}:${state.boxR}x${state.boxC}`;
    const info = state.ideals[key];
    const vars = info ? info.num_vars : n * n * n;
    const numU = info ? info.num_u : 4 * n * n;
    const numQ = info ? info.num_q : null;
    els.ringSubtitle.textContent = `Ideal I = ⟨U, Q, P⟩ ⊂ 𝔽₂[x₁, …, x_${vars}]`;
    els.statVars.textContent = vars.toLocaleString();
    els.statU.textContent = numU.toLocaleString();
    els.statQ.textContent = numQ !== null ? numQ.toLocaleString() : "—";
  }

  // ---------------------------------------------------------------------------
  // Random Generator & Presets
  // ---------------------------------------------------------------------------
  async function generateRandomPuzzle() {
    const seq = ++state.genSeq;
    els.btnGenerate.disabled = true;
    els.btnGenerate.textContent = "Generando...";
    els.statusBadge.className = "status-pill neutral";
    els.statusBadge.textContent = "Generando tablero...";
    els.verdictText.textContent = `Generando Sudoku aleatorio ${state.size}×${state.size} (bloques ${state.boxR}×${state.boxC})...`;

    try {
      const ratio = Number(els.densityRange.value) / 100;
      const data = await apiPost("/api/generate", {
        size: state.size,
        box_r: state.boxR,
        box_c: state.boxC,
        clues_ratio: ratio,
        ensure_unique: els.chkUniqueness.checked && state.size <= 9,
      });
      if (seq !== state.genSeq) return;
      writePuzzleToBoard(data.puzzle);
      els.statVars.textContent = data.ideal.num_vars.toLocaleString();
      els.statU.textContent = data.ideal.num_u.toLocaleString();
      els.statQ.textContent = data.ideal.num_q.toLocaleString();
    } catch (err) {
      if (seq !== state.genSeq) return;
      els.statusBadge.className = "status-pill err";
      els.statusBadge.textContent = "Error de conexión";
      els.verdictText.textContent = `No se pudo generar el tablero (${err.message}). Verifica que python app_gui.py siga corriendo en la terminal.`;
    } finally {
      if (seq === state.genSeq) {
        els.btnGenerate.disabled = false;
        els.btnGenerate.innerHTML = "<span>🎲</span> Generar aleatorio";
      }
    }
  }

  function loadPreset(preset) {
    if (state.size !== preset.size || state.boxR !== preset.box_r || state.boxC !== preset.box_c) {
      onSizeChanged(preset.size, false);
      state.boxR = preset.box_r;
      state.boxC = preset.box_c;
      els.shapeSelect.value = `${preset.box_r}x${preset.box_c}`;
      renderGrid();
      updateIdealHeaderPreview();
    }
    writePuzzleToBoard(preset.grid);
  }

  function clearSolutionOnly() {
    stopPlayTrace();
    const n = state.size;
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        const inp = state.cellInputs[r][c];
        if (!state.cluesSet.has(`${r},${c}`)) {
          inp.value = "";
          inp.classList.remove("solved", "step-highlight");
        }
      }
    }
    updateBoardMeta();
    resetTelemetry("Solución retirada; se conservan las pistas originales.");
  }

  function clearAllBoard() {
    stopPlayTrace();
    state.cluesSet.clear();
    for (const row of state.cellInputs) {
      for (const inp of row) {
        inp.value = "";
        inp.classList.remove("clue", "solved", "step-highlight");
      }
    }
    updateBoardMeta();
    resetTelemetry("Tablero vacío.");
  }

  // ---------------------------------------------------------------------------
  // Solving & Telemetry
  // ---------------------------------------------------------------------------
  async function runSolve(stepMode) {
    stopPlayTrace();
    const grid = readGrid();

    // Freeze current filled cells as clues
    state.cluesSet.clear();
    for (let r = 0; r < state.size; r++) {
      for (let c = 0; c < state.size; c++) {
        const inp = state.cellInputs[r][c];
        inp.classList.remove("clue", "solved", "step-highlight");
        if (grid[r][c] !== 0) {
          state.cluesSet.add(`${r},${c}`);
          inp.classList.add("clue");
        }
      }
    }

    els.btnSolve.disabled = true;
    els.btnStep.disabled = true;

    try {
      const data = await apiPost("/api/solve", {
        size: state.size,
        box_r: state.boxR,
        box_c: state.boxC,
        grid,
        check_uniqueness: els.chkUniqueness.checked,
        record_trace: stepMode,
      });

      state.lastStats = data.stats;
      renderStats(data.stats);

      if (stepMode) {
        state.trace = (data.stats.trace || []).filter((t) => t.step_type !== "Pista inicial (P)");
        switchSubtab("trace");
        goToTraceStep(0);
        renderTraceList();
      } else {
        if (data.solved_grid) {
          applySolvedGrid(data.solved_grid);
        }
        switchSubtab("basis");
      }
    } catch (err) {
      els.statusBadge.className = "status-pill err";
      els.statusBadge.textContent = "Error al resolver";
      els.verdictText.textContent = `No se pudo conectar con el servidor (${err.message}). Verifica que python app_gui.py siga ejecutándose.`;
    } finally {
      els.btnSolve.disabled = false;
      els.btnStep.disabled = false;
    }
  }

  function applySolvedGrid(solved) {
    const n = state.size;
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        const inp = state.cellInputs[r][c];
        inp.value = String(solved[r][c]);
        inp.classList.remove("step-highlight");
        if (state.cluesSet.has(`${r},${c}`)) {
          inp.classList.add("clue");
          inp.classList.remove("solved");
        } else {
          inp.classList.add("solved");
          inp.classList.remove("clue");
        }
      }
    }
  }

  function renderStats(st) {
    els.elapsedTime.textContent = `${st.elapsed_ms.toFixed(2)} ms`;
    els.statVars.textContent = st.num_vars.toLocaleString();
    els.statU.textContent = st.num_u.toLocaleString();
    els.statQ.textContent = st.num_q.toLocaleString();
    els.statP.textContent = st.clues.toLocaleString();

    els.mLinear.textContent = st.linear_added.toLocaleString();
    els.mSPoly.textContent = st.s_polys_reduced.toLocaleString();
    els.mURed.textContent = st.u_reductions.toLocaleString();
    els.mDeg2.textContent = st.deg2_deductions.toLocaleString();
    els.mBranches.textContent = st.components_explored.toLocaleString();
    els.mUnsat.textContent = st.components_unsat.toLocaleString();

    if (!st.solvable) {
      els.statusBadge.className = "status-pill err";
      els.statusBadge.textContent = "Sin solución · 1 ∈ G";
      els.verdictText.textContent = st.reason;
      setChip(els.chipValid, "✗ Inconsistente", "err");
      setChip(els.chipCor, "Nullstellensatz: 1 ∈ G", "warn");
      setChip(els.chipLemma, "✓ Lema 2.19: LT coprimos", "ok");
    } else if (st.unique === true) {
      els.statusBadge.className = "status-pill ok";
      els.statusBadge.textContent = "✓ Solución única";
      els.verdictText.textContent =
        `Base de Gröbner reducida de I: ${st.basis_size.toLocaleString()} polinomios lineales ` +
        `(${st.basis_ones.length} de la forma x_fcd + 1 y ${st.basis_zeros.length.toLocaleString()} de la forma x_fcd).`;
      setChip(els.chipValid, st.valid ? "✓ Solución válida" : "✗ Error", st.valid ? "ok" : "err");
      setChip(els.chipCor, "✓ Corolario 3.1: Base lineal", "ok");
      setChip(els.chipLemma, "✓ Lema 2.19: LT coprimos", "ok");
    } else {
      els.statusBadge.className = st.unique === false ? "status-pill warn" : "status-pill ok";
      els.statusBadge.textContent = st.unique === false ? "⚠ Múltiples soluciones" : "✓ Solución encontrada";
      els.verdictText.textContent = st.unique === false
        ? "Se encontró una solución válida, pero el ideal admite más de una solución."
        : "Solución válida encontrada (verificación de unicidad desactivada).";
      setChip(els.chipValid, "✓ Solución válida", "ok");
      setChip(els.chipCor, st.unique === false ? "⚠ Varias componentes" : "Unicidad omitida", "warn");
      setChip(els.chipLemma, "✓ Lema 2.19: LT coprimos", "ok");
    }

    renderBasisList();
  }

  function setChip(el, text, kind) {
    el.textContent = text;
    el.className = `chip ${kind || ""}`.trim();
  }

  function resetTelemetry(message) {
    state.lastStats = null;
    els.elapsedTime.textContent = "— ms";
    els.statusBadge.className = "status-pill neutral";
    els.statusBadge.textContent = "Listo para resolver";
    els.verdictText.textContent = message;
    setChip(els.chipValid, "Solución válida", "");
    setChip(els.chipCor, "Corolario 3.1", "");
    setChip(els.chipLemma, "Lema 2.19 (LT coprimos)", "");
    els.mLinear.textContent = "0";
    els.mSPoly.textContent = "0";
    els.mURed.textContent = "0";
    els.mDeg2.textContent = "0";
    els.mBranches.textContent = "0";
    els.mUnsat.textContent = "0";
    els.basisList.innerHTML = `<div class="empty-state">Resuelve un tablero para inspeccionar su base de Gröbner reducida.</div>`;
    els.traceList.innerHTML = `<div class="empty-state">Pulsa "Paso a paso" para visualizar cada deducción algebraica sobre el tablero.</div>`;
    els.traceProgress.textContent = "0 / 0 pasos";
  }

  function renderBasisList() {
    const st = state.lastStats;
    if (!st) return;

    let items = [];
    if (!st.solvable) {
      items = ["1"];
    } else if (state.basisFilter === "ones") {
      items = st.basis_ones;
    } else if (state.basisFilter === "zeros") {
      items = st.basis_zeros;
    } else {
      items = st.basis_polys;
    }

    const q = els.basisSearch.value.trim().toLowerCase();
    const filtered = q ? items.filter((p) => p.toLowerCase().includes(q)) : items;
    const limit = 400;
    const shown = filtered.slice(0, limit);

    if (shown.length === 0) {
      els.basisList.innerHTML = `<div class="empty-state">Sin polinomios que coincidan con "${q}".</div>`;
      return;
    }

    const frag = document.createDocumentFragment();
    for (const poly of shown) {
      const span = document.createElement("span");
      span.className = poly.includes("+ 1") ? "poly-chip one" : "poly-chip";
      span.textContent = poly;
      frag.appendChild(span);
    }
    if (filtered.length > limit) {
      const more = document.createElement("span");
      more.className = "poly-chip";
      more.textContent = `+${(filtered.length - limit).toLocaleString()} más (usa el filtro para buscar)`;
      frag.appendChild(more);
    }

    els.basisList.innerHTML = "";
    els.basisList.appendChild(frag);
  }

  // ---------------------------------------------------------------------------
  // Step-by-step Trace Playback
  // ---------------------------------------------------------------------------
  function renderTraceList() {
    if (state.trace.length === 0) {
      els.traceList.innerHTML = `<div class="empty-state">No hubo deducciones adicionales tras las pistas iniciales.</div>`;
      return;
    }
    const frag = document.createDocumentFragment();
    state.trace.forEach((step, idx) => {
      const row = document.createElement("div");
      row.className = "trace-item";
      row.textContent = `${String(idx + 1).padStart(2, "0")}. ${step.description}`;
      row.addEventListener("click", () => goToTraceStep(idx + 1));
      frag.appendChild(row);
    });
    els.traceList.innerHTML = "";
    els.traceList.appendChild(frag);
  }

  function goToTraceStep(targetIdx) {
    state.traceIdx = targetIdx;
    const n = state.size;

    // Reset non-clue cells
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        const inp = state.cellInputs[r][c];
        inp.classList.remove("step-highlight");
        if (!state.cluesSet.has(`${r},${c}`)) {
          inp.value = "";
          inp.classList.remove("solved");
        }
      }
    }

    // Apply steps up to targetIdx
    let lastCell = null;
    for (let i = 0; i < targetIdx; i++) {
      const step = state.trace[i];
      if (step.cell && step.digit) {
        const [r, c] = step.cell;
        const inp = state.cellInputs[r][c];
        inp.value = String(step.digit);
        inp.classList.add("solved");
        lastCell = [r, c];
      }
    }

    if (lastCell && targetIdx > 0) {
      state.cellInputs[lastCell[0]][lastCell[1]].classList.add("step-highlight");
    }

    els.traceProgress.textContent = `${targetIdx} / ${state.trace.length} pasos`;

    const items = els.traceList.querySelectorAll(".trace-item");
    items.forEach((el, idx) => {
      const active = idx === targetIdx - 1;
      el.classList.toggle("active", active);
      if (active) el.scrollIntoView({ block: "nearest" });
    });
  }

  function togglePlayTrace() {
    if (state.playTimer) {
      stopPlayTrace();
      return;
    }
    if (state.traceIdx >= state.trace.length) {
      goToTraceStep(0);
    }
    els.btnStepPlay.textContent = "⏸";
    state.playTimer = setInterval(() => {
      if (state.traceIdx >= state.trace.length) {
        stopPlayTrace();
        return;
      }
      goToTraceStep(state.traceIdx + 1);
    }, 140);
  }

  function stopPlayTrace() {
    if (state.playTimer) {
      clearInterval(state.playTimer);
      state.playTimer = null;
    }
    if (els.btnStepPlay) {
      els.btnStepPlay.textContent = "▶";
    }
  }

  init().catch((err) => {
    console.error("Error inicializando GröbnerStudio:", err);
    if (els.statusBadge) {
      els.statusBadge.className = "status-pill err";
      els.statusBadge.textContent = "Servidor desconectado";
      els.verdictText.textContent = `Error inicializando la interfaz (${err.message}). Ejecuta python app_gui.py.`;
    }
  });
})();
