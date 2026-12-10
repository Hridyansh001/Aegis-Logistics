const API_BASE = "http://127.0.0.1:8000";

const state = {
  bases: new Map(),
  corridors: new Map(),
  items: new Map(),
  convoys: [],
  selectedMissionId: null,
  selectedCorridorId: null,
  selectedBaseId: null,
};

// Initialize Leaflet map centered on Ladakh sector
const map = L.map("map", { zoomControl: false }).setView([34.36, 77.84], 9);
L.control.zoom({ position: "bottomright" }).addTo(map);

L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  attribution: "&copy; OpenStreetMap contributors",
  maxZoom: 18,
}).addTo(map);

const baseLayerGroup = L.layerGroup().addTo(map);
const corridorLayerGroup = L.layerGroup().addTo(map);
const highlightLayerGroup = L.layerGroup().addTo(map);

async function apiFetch(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail || `HTTP ${res.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function setStatus(online, text) {
  const dot = document.getElementById("status-dot");
  const label = document.getElementById("api-status");
  dot.classList.toggle("online", online);
  label.textContent = text;
}

function switchTab(tabName) {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `panel-${tabName}`);
  });
}

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

function corridorColor(status) {
  if (status === "COMPROMISED") return "#f85149";
  if (status === "CONTESTED") return "#d29922";
  return "#3fb950";
}

function renderMap() {
  baseLayerGroup.clearLayers();
  corridorLayerGroup.clearLayers();
  highlightLayerGroup.clearLayers();

  // Draw corridors
  state.corridors.forEach((corridor) => {
    const fromBase = state.bases.get(corridor.from_base_id);
    const toBase = state.bases.get(corridor.to_base_id);
    if (!fromBase || !toBase) return;

    const coords = [
      [fromBase.latitude, fromBase.longitude],
      [toBase.latitude, toBase.longitude],
    ];

    const line = L.polyline(coords, {
      color: corridorColor(corridor.status),
      weight: corridor.corridor_id === state.selectedCorridorId ? 5 : 3.5,
      opacity: corridor.status === "COMPROMISED" ? 0.55 : 0.9,
      dashArray: corridor.status === "COMPROMISED" ? "6, 8" : null,
    });

    line.bindTooltip(
      `${corridor.code} | ${corridor.status} | threat ${corridor.threat_score.toFixed(2)} | cap ${corridor.max_tonnage}t`,
      { sticky: true }
    );

    line.on("click", () => {
      state.selectedCorridorId = corridor.corridor_id;
      document.getElementById("corridor-select").value = String(corridor.corridor_id);
      syncCorridorControls();
      switchTab("intel");
      renderMap();
    });

    line.addTo(corridorLayerGroup);
  });

  // Highlight active convoy route if selected
  const selectedMission = state.convoys.find((m) => m.mission_id === state.selectedMissionId);
  if (selectedMission && selectedMission.route_corridor_ids.length > 0) {
    selectedMission.route_corridor_ids.forEach((cid) => {
      const corridor = state.corridors.get(cid);
      if (!corridor) return;
      const fromBase = state.bases.get(corridor.from_base_id);
      const toBase = state.bases.get(corridor.to_base_id);
      if (!fromBase || !toBase) return;

      L.polyline(
        [
          [fromBase.latitude, fromBase.longitude],
          [toBase.latitude, toBase.longitude],
        ],
        { color: "#58a6ff", weight: 7, opacity: 0.45 }
      ).addTo(highlightLayerGroup);
    });
  }

  // Draw bases
  state.bases.forEach((base) => {
    const radius = base.echelon_type === "STRATEGIC_DEPOT" ? 9 : base.echelon_type === "STAGING_BASE" ? 7.5 : 6.5;
    const marker = L.circleMarker([base.latitude, base.longitude], {
      radius,
      color: "#e6edf3",
      weight: 1.5,
      fillColor: "#1f6feb",
      fillOpacity: 0.95,
    });

    marker.bindTooltip(`${base.code} (${base.echelon_type})`, {
      permanent: true,
      direction: "top",
      offset: [0, -8],
      className: "base-label",
    });

    marker.on("click", () => {
      state.selectedBaseId = base.base_id;
      document.getElementById("base-select").value = String(base.base_id);
      loadBaseInventory(base.base_id);
      switchTab("intel");
    });

    marker.addTo(baseLayerGroup);
  });
}

function populateSelectors() {
  const originSelect = document.getElementById("origin-select");
  const destSelect = document.getElementById("dest-select");
  const baseSelect = document.getElementById("base-select");
  const corridorSelect = document.getElementById("corridor-select");
  const skuSelect = document.getElementById("sku-select");

  const prevOrigin = originSelect.value;
  const prevDest = destSelect.value;
  const prevBase = baseSelect.value;
  const prevCorridor = corridorSelect.value;
  const prevSku = skuSelect.value;

  const baseOptions = [...state.bases.values()]
    .map((b) => `<option value="${b.base_id}">${b.code}</option>`)
    .join("");

  originSelect.innerHTML = baseOptions;
  destSelect.innerHTML = baseOptions;
  baseSelect.innerHTML = baseOptions;

  const baseIds = [...state.bases.keys()];
  originSelect.value = prevOrigin || String(baseIds[0] || "");
  destSelect.value = prevDest || String(baseIds[baseIds.length - 1] || "");
  baseSelect.value = prevBase || String(baseIds[0] || "");

  corridorSelect.innerHTML = [...state.corridors.values()]
    .map((c) => `<option value="${c.corridor_id}">${c.code} (${c.status})</option>`)
    .join("");
  if (prevCorridor && state.corridors.has(Number(prevCorridor))) {
    corridorSelect.value = prevCorridor;
  }
  state.selectedCorridorId = Number(corridorSelect.value) || null;
  syncCorridorControls();

  skuSelect.innerHTML = [...state.items.values()]
    .map((item) => `<option value="${item.sku}">${item.sku} (${item.unit_weight_kg} kg/unit)</option>`)
    .join("");
  if (prevSku && state.items.has(prevSku)) {
    skuSelect.value = prevSku;
  }
  updateTonnagePreview();
}

function updateTonnagePreview() {
  const sku = document.getElementById("sku-select").value;
  const qty = Number(document.getElementById("qty-input").value) || 0;
  const item = state.items.get(sku);
  const tonnes = item ? ((qty * item.unit_weight_kg) / 1000).toFixed(4) : "0.0000";
  document.getElementById("tonnage-preview").textContent = `${tonnes} t`;
}

function syncCorridorControls() {
  const corridor = state.corridors.get(state.selectedCorridorId);
  if (!corridor) return;
  const slider = document.getElementById("threat-slider");
  slider.value = String(corridor.threat_score);
  document.getElementById("threat-val").textContent = corridor.threat_score.toFixed(2);
  document.getElementById("corridor-meta").textContent =
    `Status: ${corridor.status} | Dist: ${corridor.distance_km} km | Max: ${corridor.max_tonnage} t`;
}

function renderConvoys() {
  const container = document.getElementById("convoy-list");
  document.getElementById("convoy-count").textContent = String(state.convoys.length);

  if (state.convoys.length === 0) {
    container.innerHTML = `<div class="stream-item muted">No convoys dispatched yet.</div>`;
    return;
  }

  container.innerHTML = state.convoys
    .map((m) => {
      const origin = state.bases.get(m.origin_base_id)?.code || m.origin_base_id;
      const dest = state.bases.get(m.destination_base_id)?.code || m.destination_base_id;
      const routeText = m.route_corridor_codes.length ? m.route_corridor_codes.join(" / ") : "NO VALID PATH";
      const selectedClass = m.mission_id === state.selectedMissionId ? "selected" : "";
      return `
        <div class="stream-item ${selectedClass}" data-mission-id="${m.mission_id}">
          <div class="item-top">
            <strong class="mono">${m.callsign}</strong>
            <span class="badge ${m.status}">${m.status}</span>
          </div>
          <div class="small muted">${origin} to ${dest} &bull; ${m.quantity} units (${m.cargo_tonnes} t)</div>
          <div class="mono small" style="margin-top:3px;">${routeText} &bull; ${m.total_distance_km} km (cost ${m.weighted_cost})</div>
        </div>
      `;
    })
    .join("");

  container.querySelectorAll(".stream-item[data-mission-id]").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedMissionId = Number(el.dataset.missionId);
      renderConvoys();
      renderMap();
    });
  });
}

async function loadBaseInventory(baseId) {
  const container = document.getElementById("inventory-list");
  try {
    const batches = await apiFetch(`/api/v1/inventory/bases/${baseId}`);
    if (batches.length === 0) {
      container.innerHTML = `<div class="stream-item muted">No inventory batches at this base.</div>`;
      return;
    }
    const itemById = new Map([...state.items.values()].map((i) => [i.item_id, i]));
    container.innerHTML = batches
      .map((b) => {
        const item = itemById.get(b.item_id);
        return `
          <div class="stream-item">
            <div class="item-top">
              <strong class="mono">${b.lot_number}</strong>
              <span class="mono small muted">FEFO #${b.priority_rank}</span>
            </div>
            <div class="small">${item ? item.sku : `Item #${b.item_id}`}</div>
            <div class="mono small muted" style="margin-top:2px;">
              Available: <span style="color:var(--open)">${b.quantity_available}</span> |
              Reserved: <span style="color:var(--contested)">${b.quantity_reserved}</span>
            </div>
          </div>
        `;
      })
      .join("");
  } catch (err) {
    container.innerHTML = `<div class="stream-item muted">${err.message}</div>`;
  }
}

async function refreshAll() {
  try {
    const [topology, items, convoys] = await Promise.all([
      apiFetch("/api/v1/theater/topology"),
      apiFetch("/api/v1/inventory/items"),
      apiFetch("/api/v1/convoys"),
    ]);

    state.bases = new Map(topology.bases.map((b) => [b.base_id, b]));
    state.corridors = new Map(topology.corridors.map((c) => [c.corridor_id, c]));
    state.items = new Map(items.map((i) => [i.sku, i]));
    state.convoys = convoys;

    if (!state.selectedMissionId && convoys.length > 0) {
      state.selectedMissionId = convoys[convoys.length - 1].mission_id;
    }

    const callsignInput = document.getElementById("callsign-input");
    if (!callsignInput.value) {
      callsignInput.value = `CONVOY-0${convoys.length + 1}`;
    }

    populateSelectors();
    renderConvoys();
    renderMap();

    const activeBaseId = Number(document.getElementById("base-select").value);
    if (activeBaseId) {
      await loadBaseInventory(activeBaseId);
    }

    setStatus(true, "API ONLINE :8000");
  } catch (err) {
    setStatus(false, "API OFFLINE");
    console.error(err);
  }
}

// Event Listeners
document.getElementById("sku-select").addEventListener("change", updateTonnagePreview);
document.getElementById("qty-input").addEventListener("input", updateTonnagePreview);

document.getElementById("dispatch-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const feedback = document.getElementById("dispatch-feedback");
  feedback.hidden = true;

  const payload = {
    callsign: document.getElementById("callsign-input").value.trim(),
    origin_base_id: Number(document.getElementById("origin-select").value),
    destination_base_id: Number(document.getElementById("dest-select").value),
    item_sku: document.getElementById("sku-select").value,
    quantity: Number(document.getElementById("qty-input").value),
    threat_weight: Number(document.getElementById("threat-weight-input").value),
  };

  try {
    const mission = await apiFetch("/api/v1/convoys/dispatch", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.selectedMissionId = mission.mission_id;
    document.getElementById("callsign-input").value = `CONVOY-0${state.convoys.length + 2}`;
    feedback.className = "feedback";
    feedback.textContent = `Dispatched ${mission.callsign} via ${mission.route_corridor_codes.join(" / ")} (${mission.cargo_tonnes} t).`;
    feedback.hidden = false;
    await refreshAll();
  } catch (err) {
    feedback.className = "feedback error";
    feedback.textContent = err.message;
    feedback.hidden = false;
  }
});

document.getElementById("corridor-select").addEventListener("change", (e) => {
  state.selectedCorridorId = Number(e.target.value);
  syncCorridorControls();
  renderMap();
});

document.getElementById("threat-slider").addEventListener("input", (e) => {
  document.getElementById("threat-val").textContent = Number(e.target.value).toFixed(2);
});

document.getElementById("update-threat-btn").addEventListener("click", async () => {
  const feedback = document.getElementById("strike-feedback");
  feedback.hidden = true;
  const threatScore = Number(document.getElementById("threat-slider").value);

  try {
    const updated = await apiFetch(`/api/v1/intel/corridors/${state.selectedCorridorId}/threat`, {
      method: "PATCH",
      body: JSON.stringify({ threat_score: threatScore }),
    });
    feedback.className = "feedback";
    feedback.textContent = `${updated.code} set to ${updated.status} (threat ${updated.threat_score.toFixed(2)}).`;
    feedback.hidden = false;
    await refreshAll();
  } catch (err) {
    feedback.className = "feedback error";
    feedback.textContent = err.message;
    feedback.hidden = false;
  }
});

document.getElementById("strike-btn").addEventListener("click", async () => {
  const feedback = document.getElementById("strike-feedback");
  feedback.hidden = true;

  try {
    const result = await apiFetch(`/api/v1/intel/corridors/${state.selectedCorridorId}/strike`, {
      method: "POST",
    });
    const impacted = result.affected_missions.length
      ? result.affected_missions.map((m) => `${m.callsign}: ${m.status}`).join(", ")
      : "No active convoys affected";
    feedback.className = "feedback error";
    feedback.textContent = `STRIKE on ${result.corridor.code}. ${impacted}.`;
    feedback.hidden = false;
    await refreshAll();
  } catch (err) {
    feedback.className = "feedback error";
    feedback.textContent = err.message;
    feedback.hidden = false;
  }
});

document.getElementById("base-select").addEventListener("change", (e) => {
  loadBaseInventory(Number(e.target.value));
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.getElementById("advisor-question").value = chip.dataset.q;
  });
});

document.getElementById("advisor-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const out = document.getElementById("advisor-output");
  const question = document.getElementById("advisor-question").value.trim();
  out.innerHTML = `<div class="advisor-block muted">Querying pgvector doctrine and live telemetry...</div>`;

  try {
    const res = await apiFetch("/api/v1/advisor/ask", {
      method: "POST",
      body: JSON.stringify({ question, top_k: 2 }),
    });

    const doctrineHtml = res.retrieved_doctrine
      .map(
        (d) => `
        <div style="margin-bottom:8px;">
          <div class="item-top">
            <strong class="mono">${d.code}</strong>
            <span class="mono small accent">sim ${d.similarity.toFixed(3)}</span>
          </div>
          <div class="small"><strong>${d.title}:</strong> ${d.content}</div>
        </div>
      `
      )
      .join("");

    out.innerHTML = `
      <div class="advisor-block">
        <h4>Operational Recommendation</h4>
        <div>${res.recommendation}</div>
      </div>
      <div class="advisor-block">
        <h4>Matched Doctrine (pgvector Cosine)</h4>
        ${doctrineHtml}
      </div>
    `;
  } catch (err) {
    out.innerHTML = `<div class="advisor-block" style="color:#ff7b72;">${err.message}</div>`;
  }
});
document.getElementById("reset-theater-btn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  btn.textContent = "Resetting...";

  try {
    await apiFetch("/api/v1/theater/reset", { method: "POST" });
    state.selectedMissionId = null;
    document.getElementById("callsign-input").value = "CONVOY-01";
    document.getElementById("dispatch-feedback").hidden = true;
    document.getElementById("strike-feedback").hidden = true;
    document.getElementById("advisor-output").innerHTML = "";
    await refreshAll();
  } catch (err) {
    setStatus(false, `RESET FAILED: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Reset Theater";
  }
});
refreshAll();