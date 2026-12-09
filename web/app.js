/* Schematik x PresentX Studio v2.1 — Client Controller */

const SESSION_ID = (() => {
  let id = sessionStorage.getItem("schematik_sid");
  if (!id) {
    id = "sess_" + Math.random().toString(36).slice(2, 12);
    sessionStorage.setItem("schematik_sid", id);
  }
  return id;
})();

const LLM_MODELS = {
  "Google Gemini": ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-pro-preview"],
  "OpenRouter": ["deepseek/deepseek-chat", "anthropic/claude-sonnet-4-6", "meta-llama/llama-3.3-70b-instruct", "google/gemini-3.8-flash"],
  "OpenAI": ["gpt-4o-mini", "gpt-4o", "gpt-4.1"],
  "Groq / Custom": ["llama-3.3-70b-versatile", "mixtral-8x7b-32768"],
};

const VLM_MODELS = {
  "Offline Deterministic": ["deterministic-opencv-ece"],
  "Google Gemini (Image & Vision)": [
    "gemini-3.1-flash-image",
    "gemini-3-pro-image",
    "gemini-3.1-flash-lite-image",
    "gemini-3.8-flash",
  ],
  "OpenAI (GPT Image & Vision)": ["gpt-image-1", "gpt-4o", "gpt-4.1"],
  "Anthropic (Claude Vision)": ["claude-sonnet-4-6", "claude-3-7-sonnet-latest", "claude-3-5-sonnet-latest"],
  "OpenRouter (Multi-VLM)": ["google/gemini-3.1-flash-image", "anthropic/claude-sonnet-4-6", "openai/gpt-4o"],
};

let LAST_PCB_DATA = null;
const PCB_LAYERS = { fcu: true, bcu: true, pads: true, silk: true };

document.addEventListener("DOMContentLoaded", () => {
  initMobileMenu();
  onLlmProviderChange();
  onVlmProviderChange();
  restoreSavedKeys();
  loadHealthInfo();
  loadAssetsCatalog();
  bindHeroPrompt();
});

function initMobileMenu() {
  const btn = document.getElementById("mobileMenuBtn");
  const drawer = document.getElementById("mobileDrawer");
  if (!btn || !drawer) return;
  btn.addEventListener("click", () => {
    const open = !drawer.hidden;
    drawer.hidden = open;
    btn.setAttribute("aria-expanded", String(!open));
  });
}

function closeMobileMenu() {
  const drawer = document.getElementById("mobileDrawer");
  const btn = document.getElementById("mobileMenuBtn");
  if (drawer) drawer.hidden = true;
  if (btn) btn.setAttribute("aria-expanded", "false");
}

function toggleApiDock(forceOpen = false) {
  const body = document.getElementById("apiDockBody");
  const btn = document.getElementById("apiToggleBtn");
  if (!body || !btn) return;
  const shouldShow = forceOpen ? true : body.hidden;
  body.hidden = !shouldShow;
  btn.textContent = shouldShow ? "Hide API Settings" : "Show API Settings";
  if (forceOpen) {
    document.getElementById("api-keys")?.scrollIntoView({ behavior: "smooth" });
  }
}

function populateSelect(selectId, items) {
  const sel = document.getElementById(selectId);
  if (!sel) return;
  sel.innerHTML = "";
  (items || []).forEach((val) => {
    const opt = document.createElement("option");
    opt.value = val;
    opt.textContent = val;
    sel.appendChild(opt);
  });
}

function onLlmProviderChange() {
  const prov = document.getElementById("llmProvider").value;
  populateSelect("llmModel", LLM_MODELS[prov] || ["gemini-3.8-flash"]);
  sessionStorage.setItem("sx_llm_provider", prov);
  updateKeyBadges();
}

function onVlmProviderChange() {
  const prov = document.getElementById("vlmProvider").value;
  populateSelect("vlmModel", VLM_MODELS[prov] || ["deterministic-opencv-ece"]);
  sessionStorage.setItem("sx_vlm_provider", prov);
  updateKeyBadges();
}

function syncCustomModel(selectId, customId) {
  // Placeholder hook for model dropdown changes
}

function toggleSecret(inputId, btn) {
  const inp = document.getElementById(inputId);
  if (!inp) return;
  const isPwd = inp.type === "password";
  inp.type = isPwd ? "text" : "password";
  btn.textContent = isPwd ? "Hide" : "Show";
}

function updateKeyBadges() {
  const llmKey = document.getElementById("llmApiKey").value.trim();
  const vlmKey = document.getElementById("vlmApiKey").value.trim();
  const vlmProv = document.getElementById("vlmProvider").value;

  sessionStorage.setItem("sx_llm_key", llmKey);
  sessionStorage.setItem("sx_vlm_key", vlmKey);

  const llmBadge = document.getElementById("llmKeyStatus");
  if (llmKey) {
    llmBadge.textContent = "API 1 LLM: Session BYOK Ready";
    llmBadge.classList.add("ready");
  } else {
    llmBadge.textContent = "API 1 LLM: Server .env / Enter Key";
    llmBadge.classList.remove("ready");
  }

  const vlmBadge = document.getElementById("vlmKeyStatus");
  if (vlmProv.startsWith("Offline")) {
    vlmBadge.textContent = "API 2 VLM/PCB: Offline Ready";
    vlmBadge.classList.add("ready");
  } else if (vlmKey) {
    vlmBadge.textContent = "API 2 VLM/PCB: Session BYOK Ready";
    vlmBadge.classList.add("ready");
  } else {
    vlmBadge.textContent = "API 2 VLM/PCB: Server .env / Fallback";
    vlmBadge.classList.remove("ready");
  }

  const dot = document.getElementById("headerKeyDot");
  if (dot) dot.classList.toggle("active", Boolean(llmKey || vlmKey));
}

function restoreSavedKeys() {
  const lp = sessionStorage.getItem("sx_llm_provider");
  const vp = sessionStorage.getItem("sx_vlm_provider");
  const lk = sessionStorage.getItem("sx_llm_key");
  const vk = sessionStorage.getItem("sx_vlm_key");
  if (lp) { document.getElementById("llmProvider").value = lp; onLlmProviderChange(); }
  if (vp) { document.getElementById("vlmProvider").value = vp; onVlmProviderChange(); }
  if (lk) document.getElementById("llmApiKey").value = lk;
  if (vk) document.getElementById("vlmApiKey").value = vk;
  updateKeyBadges();
}

function getApi1Config() {
  const provider = document.getElementById("llmProvider").value;
  const custom = document.getElementById("llmModelCustom").value.trim();
  const model = custom || document.getElementById("llmModel").value;
  const apiKey = document.getElementById("llmApiKey").value.trim();
  return { provider, model, apiKey };
}

function getApi2Config() {
  const provider = document.getElementById("vlmProvider").value;
  const custom = document.getElementById("vlmModelCustom").value.trim();
  const model = custom || document.getElementById("vlmModel").value;
  const apiKey = document.getElementById("vlmApiKey").value.trim();
  return { provider, model, apiKey };
}

async function loadHealthInfo() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const sel = document.getElementById("pptxTemplateSelect");
    if (sel && Array.isArray(data.templates)) {
      sel.innerHTML = "";
      data.templates.forEach((t) => {
        const opt = document.createElement("option");
        opt.value = typeof t === "string" ? t : t.filename;
        opt.textContent = typeof t === "string" ? t : `${t.name} (${t.filename})`;
        sel.appendChild(opt);
      });
    }
  } catch (e) {
    console.warn("Health check skipped:", e);
  }
}

function switchWorkbenchTab(tabKey) {
  document.querySelectorAll(".wb-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabKey);
  });
  document.querySelectorAll(".wb-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `panel-${tabKey}`);
  });
}

function switchPcbCanvas(subKey) {
  document.querySelectorAll(".canvas-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.sub === subKey);
  });
  ["board", "diagram", "bom"].forEach((k) => {
    const el = document.getElementById(`pcbSub-${k}`);
    if (el) el.hidden = !LAST_PCB_DATA || k !== subKey;
  });
}

function bindHeroPrompt() {
  const form = document.getElementById("heroPromptForm");
  const attach = document.getElementById("heroFileAttach");
  if (attach) {
    attach.addEventListener("change", () => {
      const f = attach.files[0];
      if (f) {
        document.getElementById("heroAttachNote").textContent = `Attached: ${f.name} — ready to process.`;
      }
    });
  }
  if (!form) return;
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const prompt = document.getElementById("heroPromptInput").value.trim();
    const mode = document.querySelector('input[name="heroMode"]:checked')?.value || "pcb";
    const file = attach?.files?.[0];

    document.getElementById("workbench").scrollIntoView({ behavior: "smooth" });
    if (mode === "pcb") {
      switchWorkbenchTab("pcb");
      if (prompt) document.getElementById("pcbPrompt").value = prompt;
      if (file) {
        const dt = new DataTransfer();
        dt.items.add(file);
        document.getElementById("pcbSpecFile").files = dt.files;
      }
      await runPcbDesign();
    } else {
      switchWorkbenchTab("pptx");
      if (prompt) document.getElementById("pptxPrompt").value = prompt;
      if (file) {
        const dt = new DataTransfer();
        dt.items.add(file);
        document.getElementById("pptxDocs").files = dt.files;
      }
    }
  });
}

function applyTemplate(type, payload) {
  document.getElementById("workbench").scrollIntoView({ behavior: "smooth" });
  if (type === "pcb") {
    switchWorkbenchTab("pcb");
    document.getElementById("pcbPrompt").value = payload;
    runPcbDesign();
  } else if (type === "circuit") {
    switchWorkbenchTab("circuit");
    document.getElementById("circuitSampleSelect").value = payload;
    runCircuitLab(false);
  } else if (type === "dsp") {
    switchWorkbenchTab("dsp");
    runDspLab();
  } else if (type === "datasheet") {
    switchWorkbenchTab("datasheet");
    runDatasheetLab();
  }
}

function showBanner(elId, msg, kind = "info") {
  const el = document.getElementById(elId);
  if (!el) return;
  el.hidden = false;
  el.className = "status-banner" + (kind === "error" ? " error" : kind === "success" ? " success" : "");
  el.textContent = msg;
}

/* -------------------------------------------------------------------------
   1. PCB Semantic Design (Prompt -> Diagram PDF -> PCB Board Layout)
   ------------------------------------------------------------------------- */
async function runPcbDesign() {
  const btn = document.getElementById("runPcbBtn");
  const prompt = document.getElementById("pcbPrompt").value.trim() ||
    "ESP32-S3 IoT environmental monitor PCB with BME280 I2C sensor, 0.96-inch OLED header, USB Type-C 5V-to-3.3V AMS1117 LDO, reverse polarity diode, reset switch, and status LED.";
  document.getElementById("pcbPrompt").value = prompt;

  const api2 = getApi2Config();
  const fd = new FormData();
  fd.append("prompt", prompt);
  fd.append("session_id", SESSION_ID);
  fd.append("vlm_provider", api2.provider);
  fd.append("vlm_model", api2.model);
  fd.append("vlm_api_key", api2.apiKey);

  const specFile = document.getElementById("pcbSpecFile").files[0];
  if (specFile) fd.append("spec_file", specFile);

  btn.disabled = true;
  showBanner("pcbStatus", "Stage 1/2: Generating Schematic Diagram PDF, then solving 2-Layer PCB layout...");

  try {
    const res = await fetch("/api/pcb/design", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "PCB synthesis failed.");

    LAST_PCB_DATA = data;
    renderPcbResults(data);
    showBanner("pcbStatus", `Completed via ${data.model_used}${data.ai_image_status ? " · " + data.ai_image_status : ""}.`, "success");
    document.getElementById("sessionStatusChip").textContent = `Session Ready · PCB (${data.drc_summary.component_count} parts)`;
  } catch (err) {
    showBanner("pcbStatus", `Error: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
}

function renderPcbResults(data) {
  document.getElementById("pcbRailSummary").hidden = false;
  document.getElementById("pcbCanvasEmpty").hidden = true;

  const drc = data.drc_summary || {};
  document.getElementById("pcbKpiGrid").innerHTML = [
    ["Board", drc.board_size_mm || "-"],
    ["Stackup", "2L FR-4 1.6mm"],
    ["Parts", drc.component_count ?? "-"],
    ["Nets / Vias", `${drc.net_count ?? 0} / ${drc.via_count ?? 0}`],
  ].map(([k, v]) => `<div class="kpi-box"><div class="kpi-label">${k}</div><div class="kpi-val">${v}</div></div>`).join("");

  const u = data.urls || {};
  const links = [];
  if (u.diagram_pdf) links.push(`<a class="btn-outline-sm" href="${u.diagram_pdf}?download=1" download>📄 Diagram PDF</a>`);
  if (u.pcb_package_pdf) links.push(`<a class="btn-outline-sm" href="${u.pcb_package_pdf}?download=1" download>📘 Full PCB PDF</a>`);
  if (u.kicad_pcb) links.push(`<a class="btn-outline-sm" href="${u.kicad_pcb}?download=1" download>🧩 .kicad_pcb</a>`);
  if (u.semantics_json) links.push(`<a class="btn-outline-sm" href="${u.semantics_json}?download=1" download>{ } JSON</a>`);
  document.getElementById("pcbDownloads").innerHTML = links.join("");

  const dlTop = document.getElementById("btnDlDiagramPdf");
  if (dlTop && u.diagram_pdf) {
    dlTop.hidden = false;
    dlTop.href = `${u.diagram_pdf}?download=1`;
  }

  const ercs = data.semantics?.erc_checks || [];
  document.getElementById("pcbErcList").innerHTML = ercs.map((e) =>
    `<div class="erc-item"><strong>[${e.status || "PASS"}] ${e.rule}:</strong> ${e.detail}</div>`
  ).join("");

  const gallery = [];
  if (u.schematic_png) {
    gallery.push(`<div><div class="box-caption" style="color:#57534E">Verified Vector Schematic & Net Map</div><img src="${u.schematic_png}?t=${Date.now()}" alt="Schematic Diagram" class="preview-img" /></div>`);
  }
  if (u.ai_diagram_png) {
    gallery.push(`<div><div class="box-caption" style="color:#57534E">AI Vision/Image Model Diagram</div><img src="${u.ai_diagram_png}?t=${Date.now()}" alt="AI Concept Diagram" class="preview-img" /></div>`);
  }
  document.getElementById("diagramGallery").innerHTML = gallery.join("");

  if (u.pcb_layout_png) {
    document.getElementById("pcbPngPreview").src = `${u.pcb_layout_png}?t=${Date.now()}`;
  }

  document.querySelector("#pcbBomTable tbody").innerHTML = (data.semantics?.components || []).map((c) =>
    `<tr><td><code>${c.ref}</code></td><td>${c.part}</td><td>${c.value}</td><td><code>${c.package}</code></td><td>${c.block}</td></tr>`
  ).join("");

  document.querySelector("#pcbNetTable tbody").innerHTML = (data.semantics?.nets || []).map((n) =>
    `<tr><td><code>${n.name}</code></td><td>${n.net_class || "signal"}</td><td>${n.trace_width_mm || 0.25} mm</td><td><code>${n.layer || "F.Cu"}</code></td><td>${(n.nodes || []).join(" → ")}</td></tr>`
  ).join("");

  renderInteractivePcbSvg();
  switchPcbCanvas("board");
}

function togglePcbLayer(layer, checked) {
  PCB_LAYERS[layer] = checked;
  renderInteractivePcbSvg();
}

function renderInteractivePcbSvg() {
  const svg = document.getElementById("interactivePcbSvg");
  if (!svg || !LAST_PCB_DATA?.board_svg_data) return;
  const b = LAST_PCB_DATA.board_svg_data;
  const pad = 6;
  const bw = b.board_width_mm;
  const bh = b.board_height_mm;
  svg.setAttribute("viewBox", `${-pad} ${-pad} ${bw + pad * 2} ${bh + pad * 2}`);

  const ns = [];
  ns.push(`<rect x="0" y="0" width="${bw}" height="${bh}" rx="2" fill="#064E3B" stroke="#FACC15" stroke-width="0.6" />`);

  (b.mounting_holes || []).forEach(([hx, hy]) => {
    const sy = bh - hy;
    ns.push(`<circle cx="${hx}" cy="${sy}" r="1.9" fill="#F59E0B" />`);
    ns.push(`<circle cx="${hx}" cy="${sy}" r="1.2" fill="#0B1120" />`);
  });

  if (PCB_LAYERS.bcu) {
    (b.traces || []).filter((t) => t.layer === "B.Cu").forEach((t) => {
      const pts = t.points.map(([x, y]) => `${x},${(bh - y).toFixed(2)}`).join(" ");
      ns.push(`<polyline points="${pts}" fill="none" stroke="#3B82F6" stroke-width="${Math.max(0.45, t.width_mm)}" stroke-linecap="round" stroke-linejoin="round" opacity="0.9"><title>${t.net} (B.Cu)</title></polyline>`);
    });
  }

  if (PCB_LAYERS.fcu) {
    (b.traces || []).filter((t) => t.layer !== "B.Cu").forEach((t) => {
      const pts = t.points.map(([x, y]) => `${x},${(bh - y).toFixed(2)}`).join(" ");
      ns.push(`<polyline points="${pts}" fill="none" stroke="#EF4444" stroke-width="${Math.max(0.5, t.width_mm)}" stroke-linecap="round" stroke-linejoin="round" opacity="0.95"><title>${t.net} (F.Cu)</title></polyline>`);
    });
  }

  (b.components || []).forEach((c) => {
    const x = c.cx_mm - c.w_mm / 2;
    const y = bh - c.cy_mm - c.h_mm / 2;
    if (PCB_LAYERS.silk) {
      ns.push(`<rect x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${c.w_mm}" height="${c.h_mm}" fill="rgba(15,23,42,0.75)" stroke="#F8FAFC" stroke-width="0.35"><title>${c.ref}: ${c.part} (${c.value})</title></rect>`);
      ns.push(`<text x="${c.cx_mm}" y="${(bh - c.cy_mm + 0.8).toFixed(2)}" fill="#F8FAFC" font-size="2.3" font-family="monospace" font-weight="700" text-anchor="middle">${c.ref}</text>`);
    }
    if (PCB_LAYERS.pads) {
      (c.pads || []).forEach(([px, py]) => {
        ns.push(`<rect x="${(px - 0.55).toFixed(2)}" y="${(bh - py - 0.42).toFixed(2)}" width="1.1" height="0.84" fill="#F59E0B" rx="0.15" />`);
      });
    }
  });

  if (PCB_LAYERS.pads) {
    (b.vias || []).forEach((v) => {
      const vy = bh - v.y_mm;
      ns.push(`<circle cx="${v.x_mm}" cy="${vy}" r="0.65" fill="#F59E0B" />`);
      ns.push(`<circle cx="${v.x_mm}" cy="${vy}" r="0.25" fill="#0B1120" />`);
    });
  }

  svg.innerHTML = ns.join("");
}

function sendPcbToPptx() {
  switchWorkbenchTab("pptx");
  const title = LAST_PCB_DATA?.project_title || "PCB Hardware Architecture & Design Review";
  if (!document.getElementById("pptxPrompt").value.trim()) {
    document.getElementById("pptxPrompt").value = `Hardware Engineering & PCB Design Review: ${title}. Include Schematic Block Diagram, 2-Layer PCB Board Layout, BOM, Netlist & ERC/DRC Verification.`;
  }
  document.getElementById("includeEceSession").checked = true;
}

/* -------------------------------------------------------------------------
   2. Circuit Vision & Bode Lab
   ------------------------------------------------------------------------- */
async function runCircuitLab(useOverrides = false) {
  const api2 = getApi2Config();
  const fd = new FormData();
  fd.append("session_id", SESSION_ID);
  fd.append("sample_type", document.getElementById("circuitSampleSelect").value);
  fd.append("use_sample", "true");
  fd.append("vlm_provider", api2.provider);
  fd.append("vlm_model", api2.model);
  fd.append("vlm_api_key", api2.apiKey);

  const file = document.getElementById("circuitFileInput").files[0];
  if (file) fd.append("circuit_image", file);

  if (useOverrides) {
    const overrides = {};
    document.querySelectorAll("#circuitParamInputs input").forEach((inp) => {
      if (inp.value.trim()) overrides[inp.dataset.param] = inp.value.trim();
    });
    fd.append("params_json", JSON.stringify(overrides));
  }

  showBanner("circuitStatus", "Analyzing schematic & computing deterministic SciPy response...");
  try {
    const res = await fetch("/api/ece/circuit", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Circuit analysis failed");

    document.getElementById("circuitEmpty").hidden = true;
    document.getElementById("circuitResults").hidden = false;
    document.getElementById("circuitEditBox").hidden = false;

    const vis = data.vision;
    const calc = data.calculator;
    const metricEntries = Object.entries(calc.metrics || {}).slice(0, 6);
    document.getElementById("circuitKpis").innerHTML = [
      ["Mode", vis.recognition_mode || "OpenCV DIP"],
      ["Topology", calc.circuit_type || vis.circuit_type],
      ...metricEntries.map(([k, v]) => [k.replace(/_/g, " "), v]),
    ].map(([k, v]) => `<div class="kpi-box"><div class="kpi-label">${k}</div><div class="kpi-val">${v}</div></div>`).join("");

    const imgs = [];
    if (vis.annotated_image_url) imgs.push(`<img src="${vis.annotated_image_url}?t=${Date.now()}" alt="Annotated Schematic" class="preview-img" />`);
    if (calc.bode_plot_url) imgs.push(`<img src="${calc.bode_plot_url}?t=${Date.now()}" alt="Deterministic Response Plot" class="preview-img" />`);
    document.getElementById("circuitImages").innerHTML = imgs.join("");

    document.querySelector("#circuitCompTable tbody").innerHTML = (vis.components || []).map((c) =>
      `<tr><td><code>${c.designator}</code></td><td>${c.type}</td><td>${c.extracted_value || "-"}</td><td>${Math.round((c.confidence || 0) * 100)}%</td></tr>`
    ).join("");

    if (!useOverrides) {
      const pWrap = document.getElementById("circuitParamInputs");
      pWrap.innerHTML = Object.entries(vis.suggested_params || {}).map(([k, v]) =>
        `<div class="field"><label>${k}</label><input type="text" data-param="${k}" value="${v}" /></div>`
      ).join("");
    }

    showBanner("circuitStatus", `Verified ${calc.circuit_type}. Saved to session.`, "success");
  } catch (err) {
    showBanner("circuitStatus", `Error: ${err.message}`, "error");
  }
}

/* -------------------------------------------------------------------------
   3. Signal & Waveform DSP Lab
   ------------------------------------------------------------------------- */
async function runDspLab() {
  const fd = new FormData();
  fd.append("session_id", SESSION_ID);
  fd.append("use_sample", "true");
  fd.append("cutoff_hz", document.getElementById("dspCutoff").value || "250");
  fd.append("filter_order", document.getElementById("dspOrder").value || "4");
  const file = document.getElementById("dspFileInput").files[0];
  if (file) fd.append("signal_file", file);

  showBanner("dspStatus", "Running Hann-windowed FFT & zero-phase Butterworth filter...");
  try {
    const res = await fetch("/api/ece/signal", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "DSP analysis failed");

    document.getElementById("dspEmpty").hidden = true;
    document.getElementById("dspResults").hidden = false;

    const m = data.metrics || {};
    document.getElementById("dspKpis").innerHTML = [
      ["Sample Rate", `${m.sample_rate_hz || "-"} Hz`],
      ["Raw Peak", `${m.raw_dominant_freq_hz ?? "-"} Hz`],
      ["Filtered Peak", `${m.filtered_dominant_freq_hz ?? "-"} Hz`],
      ["SNR Gain", `+${m.snr_improvement_db ?? 0} dB`],
      ["THD", `${m.thd_percent ?? 0}%`],
    ].map(([k, v]) => `<div class="kpi-box"><div class="kpi-label">${k}</div><div class="kpi-val">${v}</div></div>`).join("");

    const imgs = [];
    if (data.waveform_plot_url) imgs.push(`<img src="${data.waveform_plot_url}?t=${Date.now()}" alt="Time-Domain Waveform" class="preview-img" />`);
    if (data.fft_plot_url) imgs.push(`<img src="${data.fft_plot_url}?t=${Date.now()}" alt="FFT Magnitude Spectrum" class="preview-img" />`);
    document.getElementById("dspImages").innerHTML = imgs.join("");
    showBanner("dspStatus", "Signal DSP completed and saved to session.", "success");
  } catch (err) {
    showBanner("dspStatus", `Error: ${err.message}`, "error");
  }
}

/* -------------------------------------------------------------------------
   4. Datasheet Matrix Lab
   ------------------------------------------------------------------------- */
async function runDatasheetLab() {
  const fd = new FormData();
  fd.append("session_id", SESSION_ID);
  fd.append("use_sample", "true");
  const files = document.getElementById("datasheetFiles").files;
  for (let i = 0; i < files.length; i++) fd.append("datasheet_files", files[i]);

  showBanner("datasheetStatus", "Extracting electrical specs from PDF datasheets...");
  try {
    const res = await fetch("/api/ece/datasheet", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Datasheet comparison failed");

    document.getElementById("datasheetEmpty").hidden = true;
    const wrap = document.getElementById("datasheetTableWrap");
    wrap.hidden = false;
    const thead = document.querySelector("#datasheetTable thead");
    const tbody = document.querySelector("#datasheetTable tbody");

    thead.innerHTML = `<tr>${(data.headers || []).map((h) => `<th>${h}</th>`).join("")}</tr>`;
    tbody.innerHTML = (data.comparison_rows || []).map((row) =>
      `<tr>${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`
    ).join("");
    showBanner("datasheetStatus", `Compared ${(data.headers?.length || 1) - 1} IC datasheets. Attached to session.`, "success");
  } catch (err) {
    showBanner("datasheetStatus", `Error: ${err.message}`, "error");
  }
}

/* -------------------------------------------------------------------------
   5. PPTX Slide Studio (Separate API 1)
   ------------------------------------------------------------------------- */
function toggleTemplatePicker() {
  const isTpl = document.getElementById("pptxMode").value === "template";
  document.getElementById("pptxTemplateRow").hidden = !isTpl;
}

async function runPptxGeneration() {
  const btn = document.getElementById("runPptxBtn");
  const api1 = getApi1Config();
  const fd = new FormData();
  fd.append("session_id", SESSION_ID);
  fd.append("prompt", document.getElementById("pptxPrompt").value.trim());
  fd.append("youtube_urls", document.getElementById("pptxYoutube").value.trim());
  fd.append("llm_provider", api1.provider);
  fd.append("llm_model", api1.model);
  fd.append("llm_api_key", api1.apiKey);
  fd.append("theme", document.getElementById("pptxTheme").value);
  fd.append("synthesis_mode", document.getElementById("pptxMode").value);
  fd.append("template_name", document.getElementById("pptxTemplateSelect").value || "");
  fd.append("include_ece_session", document.getElementById("includeEceSession").checked ? "true" : "false");

  const docs = document.getElementById("pptxDocs").files;
  for (let i = 0; i < docs.length; i++) fd.append("doc_files", docs[i]);

  btn.disabled = true;
  showBanner("pptxStatus", `Synthesizing editable PPTX via ${api1.provider} (${api1.model})...`);
  try {
    const res = await fetch("/api/pptx/generate", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "PPTX generation failed.");

    document.getElementById("pptxEmpty").hidden = true;
    document.getElementById("pptxResults").hidden = false;

    document.getElementById("pptxKpis").innerHTML = [
      ["Slides Built", data.slide_count || 0],
      ["Provider", api1.provider],
      ["Model", api1.model],
      ["Mode", document.getElementById("pptxMode").value],
    ].map(([k, v]) => `<div class="kpi-box"><div class="kpi-label">${k}</div><div class="kpi-val">${v}</div></div>`).join("");

    document.getElementById("pptxDownloads").innerHTML =
      `<a class="btn-primary-yellow" style="display:inline-flex;align-items:center;justify-content:center;text-decoration:none" href="${data.pptx_url}?download=1" download>⬇ Download Editable PowerPoint (.pptx)</a>`;

    const logsHtml = (data.logs || []).map((l) => `<div class="erc-item">${l}</div>`).join("");
    document.getElementById("pptxVerification").innerHTML = logsHtml;
    document.getElementById("pptxCodeView").textContent = data.code || "";
    showBanner("pptxStatus", `Generated ${data.slide_count} editable slides cleanly!`, "success");
  } catch (err) {
    showBanner("pptxStatus", `Error: ${err.message}`, "error");
  } finally {
    btn.disabled = false;
  }
}

/* -------------------------------------------------------------------------
   6. Vector Asset Browser
   ------------------------------------------------------------------------- */
async function loadAssetsCatalog() {
  const q = document.getElementById("assetSearch")?.value || "";
  try {
    const res = await fetch(`/api/assets?query=${encodeURIComponent(q)}&limit=36`);
    const data = await res.json();
    const tiles = [];
    (data.characters || []).slice(0, 8).forEach((name) => {
      tiles.push(`<div class="asset-tile"><img src="/api/assets/svg/characters/${encodeURIComponent(name)}" alt="${name}" loading="lazy"/><span>char/${name}</span></div>`);
    });
    (data.icons || []).forEach((name) => {
      tiles.push(`<div class="asset-tile"><img src="/api/assets/svg/icons/${encodeURIComponent(name)}" alt="${name}" loading="lazy"/><span>${name}</span></div>`);
    });
    document.getElementById("assetGrid").innerHTML = tiles.join("");
  } catch (e) {
    console.warn("Asset catalog unavailable:", e);
  }
}
