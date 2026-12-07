const state = {
  capacity: 50,
  products: [],
  limits: { maxItems: 50, maxCapacity: 5000, maxNameLen: 39, maxProfit: 100000 },
  editingId: null,
  lastOptimization: null,
  compareMode: true,
};

const els = {
  serverBadge: document.getElementById("serverBadge"),
  capacityForm: document.getElementById("capacityForm"),
  capacityInput: document.getElementById("capacityInput"),
  productCountValue: document.getElementById("productCountValue"),
  eligibleCountHint: document.getElementById("eligibleCountHint"),
  optimalProfitValue: document.getElementById("optimalProfitValue"),
  optimalProfitHint: document.getElementById("optimalProfitHint"),
  utilizationValue: document.getElementById("utilizationValue"),
  utilizationBar: document.getElementById("utilizationBar"),
  alertBanner: document.getElementById("alertBanner"),
  productForm: document.getElementById("productForm"),
  nameInput: document.getElementById("nameInput"),
  weightInput: document.getElementById("weightInput"),
  profitInput: document.getElementById("profitInput"),
  ratioPreview: document.getElementById("ratioPreview"),
  submitProductBtn: document.getElementById("submitProductBtn"),
  cancelEditBtn: document.getElementById("cancelEditBtn"),
  inventoryBody: document.getElementById("inventoryBody"),
  emptyCatalogState: document.getElementById("emptyCatalogState"),
  loadPresetBtn: document.getElementById("loadPresetBtn"),
  clearBtn: document.getElementById("clearBtn"),
  optimizeDpBtn: document.getElementById("optimizeDpBtn"),
  compareBtn: document.getElementById("compareBtn"),
  optimizerContent: document.getElementById("optimizerContent"),
};

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showAlert(message, kind = "success") {
  els.alertBanner.textContent = message;
  els.alertBanner.className = `alert ${kind === "error" ? "alert-error" : "alert-success"}`;
}

function clearAlert() {
  els.alertBanner.className = "alert hidden";
  els.alertBanner.textContent = "";
}

async function apiRequest(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function applyState(nextState) {
  state.capacity = nextState.capacity;
  state.products = nextState.products;
  if (nextState.limits) {
    state.limits = nextState.limits;
  }
  renderCatalogAndKpis();
}

function updateRatioPreview() {
  const w = Number(els.weightInput.value);
  const p = Number(els.profitInput.value);
  if (Number.isInteger(w) && w > 0 && Number.isInteger(p) && p > 0) {
    els.ratioPreview.textContent = `$${(p / w).toFixed(2)}/unit`;
  } else {
    els.ratioPreview.textContent = "—";
  }
}

function resetProductForm() {
  state.editingId = null;
  els.productForm.reset();
  els.submitProductBtn.textContent = "Add Product";
  els.cancelEditBtn.classList.add("hidden");
  updateRatioPreview();
}

function startEditProduct(productId) {
  const item = state.products.find((p) => p.id === productId);
  if (!item) return;
  state.editingId = item.id;
  els.nameInput.value = item.name;
  els.weightInput.value = item.weight;
  els.profitInput.value = item.profit;
  els.submitProductBtn.textContent = `Save #${item.id}`;
  els.cancelEditBtn.classList.remove("hidden");
  updateRatioPreview();
  els.nameInput.focus();
}

function renderCatalogAndKpis() {
  els.capacityInput.value = state.capacity;
  const total = state.products.length;
  const eligible = state.products.filter((p) => p.weight <= state.capacity).length;

  els.productCountValue.textContent = `${total} / ${state.limits.maxItems}`;
  els.eligibleCountHint.textContent = `${eligible} eligible for ${state.capacity} units`;

  els.inventoryBody.innerHTML = "";
  if (total === 0) {
    els.emptyCatalogState.classList.remove("hidden");
  } else {
    els.emptyCatalogState.classList.add("hidden");
    for (const item of state.products) {
      const ratio = (item.profit / item.weight).toFixed(2);
      const tooLarge = item.weight > state.capacity;
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${item.id}</td>
        <td><strong>${escapeHtml(item.name)}</strong></td>
        <td class="num">${item.weight} units</td>
        <td class="num">$${item.profit.toLocaleString()}</td>
        <td class="num">$${ratio}</td>
        <td>
          <span class="status-pill ${tooLarge ? "status-warn" : "status-ok"}">
            ${tooLarge ? "TOO LARGE" : "Eligible"}
          </span>
        </td>
        <td class="actions-col">
          <div class="row-actions">
            <button type="button" class="btn btn-secondary btn-sm edit-btn" data-id="${item.id}">Edit</button>
            <button type="button" class="btn btn-danger-outline btn-sm delete-btn" data-id="${item.id}">Delete</button>
          </div>
        </td>
      `;
      els.inventoryBody.appendChild(tr);
    }
  }

  renderOptimizationKpis();
}

function renderOptimizationKpis() {
  const opt = state.lastOptimization;
  if (!opt || opt.status === "empty") {
    els.optimalProfitValue.textContent = "—";
    els.optimalProfitHint.textContent = "Run optimizer to calculate";
    els.utilizationValue.textContent = "—";
    els.utilizationBar.style.width = "0%";
    return;
  }

  const dp = opt.dp;
  els.optimalProfitValue.textContent = `$${dp.profit.toLocaleString()}`;
  els.optimalProfitHint.textContent = `${dp.selectedIds.length} product(s) selected`;
  els.utilizationValue.textContent = `${dp.weight} / ${opt.capacity} (${dp.utilizationPct.toFixed(1)}%)`;
  els.utilizationBar.style.width = `${Math.min(100, dp.utilizationPct)}%`;
}

const RACK_COLORS = ["#1d4ed8", "#047857", "#0f766e", "#b45309", "#4338ca", "#0369a1"];

function renderRackBar(result, productMap) {
  const dp = result.dp;
  const segments = dp.selectedIds
    .map((id, idx) => {
      const item = productMap.get(id);
      if (!item) return "";
      const pct = (100 * item.weight) / result.capacity;
      const color = RACK_COLORS[idx % RACK_COLORS.length];
      return `
        <div class="rack-segment" style="width:${pct.toFixed(2)}%;background:${color}"
             title="${escapeHtml(item.name)}: ${item.weight} units ($${item.profit})">
          ${escapeHtml(item.name)} (${item.weight})
        </div>
      `;
    })
    .join("");

  const unusedPct = (100 * dp.unused) / result.capacity;
  const unusedSegment =
    dp.unused > 0
      ? `<div class="rack-unused" style="width:${unusedPct.toFixed(2)}%" title="Unused capacity: ${dp.unused} units">${dp.unused} free</div>`
      : "";

  return `
    <div class="rack-card">
      <div class="rack-header">
        <span>Optimal Bay Allocation (${dp.weight} / ${result.capacity} units)</span>
        <span>${dp.utilizationPct.toFixed(1)}% packed</span>
      </div>
      <div class="rack-bar" role="img" aria-label="Warehouse rack allocation bar">
        ${segments}${unusedSegment}
      </div>
    </div>
  `;
}

function renderOptimizationResult(result) {
  state.lastOptimization = result;
  renderOptimizationKpis();

  if (result.status === "empty") {
    els.optimizerContent.innerHTML = `<div class="empty-state">${escapeHtml(result.message)}</div>`;
    return;
  }

  const productMap = new Map(state.products.map((p) => [p.id, p]));
  const dp = result.dp;

  if (result.status === "unreachable") {
    const skippedItems = (dp.skipped || [])
      .map(
        (s) => `
          <li class="skipped-item">
            <span><strong>${escapeHtml(s.name)}</strong></span>
            <span class="item-reason">Exceeds total capacity (&gt; ${result.capacity} units)</span>
          </li>
        `
      )
      .join("");
    els.optimizerContent.innerHTML = `
      <div class="explain-box">${escapeHtml(result.message)}</div>
      <div class="result-section">
        <h3>Skipped Products</h3>
        <ul class="item-list">${skippedItems}</ul>
      </div>
    `;
    return;
  }

  const compareBlock = result.compare
    ? `
      <div class="compare-grid">
        <div class="algo-card ${result.deltaProfit > 0 ? "winner" : ""}">
          <div class="algo-title">
            <span>Dynamic Programming</span>
            <span class="status-pill status-ok">Optimal</span>
          </div>
          <div class="algo-metric">$${dp.profit.toLocaleString()}</div>
          <div class="algo-meta">${dp.weight} / ${result.capacity} units (${dp.utilizationPct.toFixed(1)}%) &middot; ${dp.unused} dead space</div>
          <div class="progress-track"><div class="progress-fill" style="width:${Math.min(100, dp.utilizationPct)}%"></div></div>
        </div>
        <div class="algo-card">
          <div class="algo-title">
            <span>Greedy (Ratio Heuristic)</span>
            <span class="status-pill ${result.deltaProfit > 0 ? "status-warn" : "status-ok"}">
              ${result.deltaProfit > 0 ? `-$${result.deltaProfit}` : "Tied"}
            </span>
          </div>
          <div class="algo-metric">$${result.greedy.profit.toLocaleString()}</div>
          <div class="algo-meta">${result.greedy.weight} / ${result.capacity} units (${result.greedy.utilizationPct.toFixed(1)}%) &middot; ${result.greedy.unused} dead space</div>
          <div class="progress-track"><div class="progress-fill greedy" style="width:${Math.min(100, result.greedy.utilizationPct)}%"></div></div>
        </div>
      </div>
      <div class="explain-box ${result.deltaProfit > 0 ? "gain" : ""}">
        ${escapeHtml(result.explanation)}
      </div>
    `
    : `
      <div class="explain-box gain">
        Optimal DP Profit: <strong>$${dp.profit.toLocaleString()}</strong> using
        <strong>${dp.weight} / ${result.capacity} units</strong> (${dp.utilizationPct.toFixed(1)}% utilization, ${dp.unused} unused).
      </div>
    `;

  const selectedList = dp.selectedIds
    .map((id) => {
      const item = productMap.get(id);
      if (!item) return "";
      return `
        <li class="selected-item">
          <span><strong>${escapeHtml(item.name)}</strong></span>
          <span class="item-reason">${item.weight} units &middot; $${item.profit.toLocaleString()}</span>
        </li>
      `;
    })
    .join("");

  const skippedList =
    dp.skipped.length === 0
      ? `<div class="empty-state">All products fit within warehouse capacity.</div>`
      : `<ul class="item-list">${dp.skipped
          .map((s) => {
            const reasonText =
              s.reason === "exceeds_capacity"
                ? `Exceeds warehouse capacity (${result.capacity} units)`
                : "Lower combined profit yield than selected set";
            return `
              <li class="skipped-item">
                <span><strong>${escapeHtml(s.name)}</strong></span>
                <span class="item-reason">${reasonText}</span>
              </li>
            `;
          })
          .join("")}</ul>`;

  els.optimizerContent.innerHTML = `
    ${compareBlock}
    ${renderRackBar(result, productMap)}
    <div class="result-section">
      <h3>Selected Products (${dp.selectedIds.length})</h3>
      <ul class="item-list">${selectedList}</ul>
    </div>
    <div class="result-section">
      <h3>Rejected / Skipped Products (${dp.skipped.length})</h3>
      ${skippedList}
    </div>
  `;
}

async function runOptimization(compare = state.compareMode) {
  state.compareMode = compare;
  try {
    const result = await apiRequest("/api/optimize", {
      method: "POST",
      body: JSON.stringify({ compare }),
    });
    renderOptimizationResult(result);
  } catch (err) {
    showAlert(err.message, "error");
  }
}

async function loadInitialState() {
  try {
    const data = await apiRequest("/api/state");
    applyState(data);
    els.serverBadge.textContent = "Connected";
    els.serverBadge.className = "status-pill status-ok";
    if (data.products.length > 0) {
      await runOptimization(true);
    }
  } catch (err) {
    els.serverBadge.textContent = "Offline";
    els.serverBadge.className = "status-pill status-err";
    showAlert(`Failed to reach server: ${err.message}`, "error");
  }
}

els.capacityForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const capacity = Number(els.capacityInput.value);
  try {
    const data = await apiRequest("/api/capacity", {
      method: "PUT",
      body: JSON.stringify({ capacity }),
    });
    applyState(data.state);
    showAlert(`Warehouse capacity updated to ${capacity} units.`);
    if (state.lastOptimization) {
      await runOptimization(state.compareMode);
    }
  } catch (err) {
    showAlert(err.message, "error");
  }
});

els.productForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const payload = {
    name: els.nameInput.value.trim(),
    weight: Number(els.weightInput.value),
    profit: Number(els.profitInput.value),
  };

  try {
    if (state.editingId !== null) {
      const data = await apiRequest(`/api/products/${state.editingId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      applyState(data.state);
      showAlert(`Updated '${data.product.name}'.`);
      resetProductForm();
    } else {
      const data = await apiRequest("/api/products", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      applyState(data.state);
      showAlert(`Added '${data.product.name}'.`);
      resetProductForm();
    }
    if (state.lastOptimization) {
      await runOptimization(state.compareMode);
    }
  } catch (err) {
    showAlert(err.message, "error");
  }
});

els.inventoryBody.addEventListener("click", async (e) => {
  const editBtn = e.target.closest(".edit-btn");
  if (editBtn) {
    clearAlert();
    startEditProduct(Number(editBtn.dataset.id));
    return;
  }

  const deleteBtn = e.target.closest(".delete-btn");
  if (deleteBtn) {
    clearAlert();
    const id = Number(deleteBtn.dataset.id);
    try {
      const data = await apiRequest(`/api/products/${id}`, { method: "DELETE" });
      if (state.editingId === id) {
        resetProductForm();
      }
      applyState(data.state);
      showAlert(`Deleted product #${id}.`);
      if (state.lastOptimization) {
        await runOptimization(state.compareMode);
      }
    } catch (err) {
      showAlert(err.message, "error");
    }
  }
});

els.cancelEditBtn.addEventListener("click", () => {
  clearAlert();
  resetProductForm();
});

els.loadPresetBtn.addEventListener("click", async () => {
  clearAlert();
  try {
    const data = await apiRequest("/api/preset", { method: "POST", body: "{}" });
    resetProductForm();
    applyState(data.state);
    showAlert("Loaded Preset Scenario (Capacity = 50 units).");
    await runOptimization(true);
  } catch (err) {
    showAlert(err.message, "error");
  }
});

els.clearBtn.addEventListener("click", async () => {
  clearAlert();
  try {
    const data = await apiRequest("/api/clear", { method: "POST", body: "{}" });
    resetProductForm();
    applyState(data.state);
    state.lastOptimization = null;
    renderOptimizationKpis();
    els.optimizerContent.innerHTML =
      '<div class="empty-state">Inventory cleared. Add products or load the preset scenario to optimize.</div>';
    showAlert("Inventory cleared.");
  } catch (err) {
    showAlert(err.message, "error");
  }
});

els.optimizeDpBtn.addEventListener("click", () => {
  clearAlert();
  runOptimization(false);
});

els.compareBtn.addEventListener("click", () => {
  clearAlert();
  runOptimization(true);
});

els.weightInput.addEventListener("input", updateRatioPreview);
els.profitInput.addEventListener("input", updateRatioPreview);

loadInitialState();
