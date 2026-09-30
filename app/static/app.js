const state = {
  master: { nodes: [], relationships: [] },
  masterPositions: null,
  crs: [],
  processedPackages: [],
  crStage: "waiting",
  capabilities: [],
  impact: null,
  blastRadius: null,
  selectedCrId: null,
  blastRequest: 0,
  mode: "master",
  cy: null,
  animation: {
    steps: [],
    pathEdges: [],
    currentStep: -1,
    playing: false,
    timer: null,
    speed: 1250,
  },
  ingest: {
    selectedPreset: "PRESET_BO_IP_CISCO",
    selectedFile: null,
    standardizedResult: null,
    folderFiles: [],
    package: null,
  },
};

const palette = {
  Host: "#5677e8",
  VM: "#3e9c9a",
  ServiceInstance: "#63b982",
  Service: "#8d61d4",
  Database: "#be7d3f",
  Cache: "#cb667f",
  MessageQueue: "#b2a13c",
  Team: "#65758b",
  Rack: "#687282",
  Site: "#4b5563",
  CR: "#80543f",
  DatabaseSchema: "#9b6bd3",
  LoadBalancerTarget: "#2c9eaf",
  LoadBalancerListener: "#2c9eaf",
  RouteTable: "#d48b45",
  FirewallPolicy: "#c95757",
  DNSRecord: "#6da86d",
  IAMPolicy: "#9e77c7",
  Secret: "#b878a8",
  Config: "#758db8",
  FeatureFlag: "#d0a33f",
};

const iconShapes = {
  Host: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 15h18M7 6.5h.01M7 12h.01M7 18h.01"/>',
  VM: '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4M7 8h10M7 12h6"/>',
  Service: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M4.9 4.9 7 7m10 10 2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
  Database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  Rack: '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M5 8h14M5 15h14M9 5h.01M9 11h.01M9 18h.01"/>',
  Site: '<path d="M3 22h18M5 22V5l7-3 7 3v17M9 7v2m6-2v2M9 12v2m6-2v2M9 17v2m6-2v2"/>',
  CR: '<path d="M6 2h9l4 4v16H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zM15 2v5h4M8 12h8M8 16h6"/>',
  FirewallPolicy: '<path d="M12 2 20 5v6c0 5-3.3 8.5-8 11-4.7-2.5-8-6-8-11V5zM9 12l2 2 4-4"/>',
  LoadBalancerTarget: '<circle cx="12" cy="5" r="2"/><circle cx="5" cy="18" r="2"/><circle cx="19" cy="18" r="2"/><path d="M12 7v5M5 16v-4h14v4"/>',
  Team: '<circle cx="9" cy="8" r="3"/><path d="M3 20v-2c0-2.8 2.5-5 6-5s6 2.2 6 5v2M17 5a3 3 0 0 1 0 6m1 2c2 .5 3 2.3 3 5v2"/>',
  StoragePort: '<path d="M4 7 12 3l8 4-8 4zM4 7v10l8 4 8-4V7M12 11v10M4 12l8 4 8-4"/>',
  Cache: '<rect x="3" y="5" width="18" height="15" rx="2"/><path d="M7 9h10M7 13h7M7 17h4"/>',
  MessageQueue: '<path d="M5 4h14v16H5zM8 8h8M8 12h8M8 16h5"/>',
  DNSRecord: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/>',
  RouteTable: '<circle cx="5" cy="5" r="2"/><circle cx="19" cy="8" r="2"/><circle cx="7" cy="19" r="2"/><path d="M7 5h6a6 6 0 0 1 6 1M18 10c-2 5-7 3-10 7"/>',
  Secret: '<circle cx="8" cy="10" r="4"/><path d="m11 13 9 9M16 18l2-2M18 20l2-2"/>',
  IAMPolicy: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3"/>',
  Config: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
  FeatureFlag: '<path d="M5 22V3M5 4c5-3 9 3 14 0v10c-5 3-9-3-14 0"/>',
  BatchRun: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 2v6m10-6v6M3 10h18M8 15l2 2 5-5"/>',
};
iconShapes.ServiceInstance = iconShapes.Service;
iconShapes.DatabaseSchema = iconShapes.Database;
iconShapes.LoadBalancerListener = iconShapes.LoadBalancerTarget;
const iconCache = new Map();

function graphIcon(type, color = "#475467") {
  const key = `${type}:${color}`;
  if (!iconCache.has(key)) {
    const drawing = iconShapes[type] || iconShapes.Config;
    const svg = `<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${drawing}</svg>`;
    iconCache.set(key, `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`);
  }
  return iconCache.get(key);
}

const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(path, {
    ...options,
    headers,
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `${response.status} ${response.statusText}`);
  }
  if (response.status === 204) return null;
  return response.json().catch(() => null);
}

function setStatus(message, error = false) {
  const target = $("#status");
  target.textContent = message;
  target.classList.toggle("error", error);
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function formatTime(value, fallback = "—") {
  if (!value) return fallback;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return fallback;
  return date.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

async function copyText(text, button, successLabel, idleLabel) {
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    if (button) button.textContent = successLabel;
    setTimeout(() => { if (button) button.textContent = idleLabel; }, 1800);
  } catch (error) {
    console.warn("[AutoCAB] Clipboard unavailable:", error);
    setStatus("Không thể truy cập clipboard. Hãy sao chép thủ công.", true);
  }
}

function cyElements() {
  const impacts = new Map(
    (state.impact?.affected_entities || []).map((entity) => [entity.id, entity]),
  );
  const impactStepByEntity = new Map();
  state.animation.steps.forEach((step) => {
    step.entityIds.forEach((entityId) => impactStepByEntity.set(entityId, step.index));
  });
  const animationActive = state.mode === "impact" && state.animation.currentStep >= 0;
  const nodes = state.master.nodes.map((node) => {
    const impact = impacts.get(node.id);
    const impactStep = impactStepByEntity.get(node.id);
    const revealed = animationActive && impact && impactStep <= state.animation.currentStep;
    const current = revealed && impactStep === state.animation.currentStep;
    let classes = "";
    if (state.mode === "impact") {
      if (!impact) classes = "context";
      else if (!revealed) classes = "pending-impact";
      else if (current) classes = "revealed-impact current-step";
      else classes = "revealed-impact";
    }
    return {
      data: {
        ...node,
        label: node.name,
        impact: revealed ? impact.impact : "UNAFFECTED",
        finalImpact: impact?.impact || "UNAFFECTED",
        impactStep: impactStep ?? -1,
        reason: impact?.reason || "Not affected by the current simulation",
        path: impact?.path || [],
        evidence: impact?.evidence || [],
        color: palette[node.type] || "#65758b",
        icon: graphIcon(node.type),
        iconActive: graphIcon(node.type, "#ffffff"),
        iconAccent: graphIcon(node.type, "#b80028"),
      },
      classes,
    };
  });

  const relationships = state.master.relationships.map((edge) => ({
    data: { ...edge, label: edge.type },
    classes: "topology",
  }));

  if (state.mode === "impact" && state.impact) {
    state.animation.pathEdges.forEach((edge) => {
      let classes = "impact-path pending-impact-edge";
      if (edge.stepIndex < state.animation.currentStep) classes = "impact-path revealed-impact-edge";
      if (edge.stepIndex === state.animation.currentStep) classes = "impact-path current-step-edge";
      relationships.push({
        data: {
          id: edge.id,
          source: edge.source,
          target: edge.target,
          label: "IMPACT",
          stepIndex: edge.stepIndex,
        },
        classes,
      });
    });
  }
  return [...nodes, ...relationships];
}

function blastGraphElements() {
  const pathNodes = new Set(
    state.blastRadius.nodes.filter((node) => node.classes === "impact-path").map((node) => node.data.id),
  );
  const localNodes = new Set(state.blastRadius.nodes.map((node) => node.data.id));
  const nearbyNodes = new Set();
  for (const edge of state.master.relationships) {
    if (localNodes.has(edge.source) && !localNodes.has(edge.target)) nearbyNodes.add(edge.target);
    if (localNodes.has(edge.target) && !localNodes.has(edge.source)) nearbyNodes.add(edge.source);
  }
  const surroundingNodes = new Set([...nearbyNodes].sort().slice(0, 40));
  const blastEdges = new Map(state.blastRadius.edges.map((edge) => [edge.data.id, edge]));
  const nodes = state.master.nodes.map((node) => {
    const isRoot = node.id === state.selectedCrId;
    const isPath = pathNodes.has(node.id);
    const isLocal = localNodes.has(node.id);
    const classes = [
      isRoot && "selected-cr",
      isPath && "impact-path",
      isLocal && "blast-neighborhood",
      surroundingNodes.has(node.id) && "blast-surrounding",
    ].filter(Boolean).join(" ");
    return {
      data: { ...node, label: node.name || node.id, icon: graphIcon(node.type), iconActive: graphIcon(node.type, "#ffffff"), iconAccent: graphIcon(node.type, "#b80028") },
      classes,
      ...(state.masterPositions?.has(node.id) ? { position: state.masterPositions.get(node.id) } : {}),
    };
  });
  const knownNodes = new Set(nodes.map((node) => node.data.id));
  for (const node of state.blastRadius.nodes) {
    if (knownNodes.has(node.data.id)) continue;
    nodes.push({
      data: { ...node.data, icon: graphIcon(node.data.type), iconActive: graphIcon(node.data.type, "#ffffff"), iconAccent: graphIcon(node.data.type, "#b80028") },
      classes: `${node.classes} blast-neighborhood${node.data.id === state.selectedCrId ? " selected-cr" : ""}`,
    });
  }
  const edges = state.master.relationships.map((edge) => ({
    data: { ...edge, label: edge.type },
    classes: blastEdges.get(edge.id)?.classes === "impact-path" ? "impact-path" : "",
  }));
  const knownEdges = new Set(edges.map((edge) => edge.data.id));
  for (const edge of state.blastRadius.edges) {
    if (!knownEdges.has(edge.data.id)) edges.push(edge);
  }
  return [...nodes, ...edges];
}

function layoutBlastNeighborhood(cy) {
  const root = cy.nodes().filter((node) => node.id() === state.selectedCrId);
  const localNodes = cy.nodes(".blast-neighborhood, .blast-surrounding");
  if (!root.length || !localNodes.length) return;

  const localEdges = cy.edges().filter((edge) =>
    localNodes.has(edge.source()) && localNodes.has(edge.target()),
  );
  const otherNodes = cy.nodes().not(localNodes);
  const otherBounds = otherNodes.length ? otherNodes.boundingBox({ includeLabels: false }) : null;

  localNodes.union(localEdges).layout({
    name: "breadthfirst",
    roots: root,
    directed: true,
    spacingFactor: 1.6,
    nodeDimensionsIncludeLabels: true,
    avoidOverlap: true,
    padding: 40,
    animate: false,
  }).run();

  if (otherBounds) {
    const localBounds = localNodes.boundingBox({ includeLabels: false });
    const dx = otherBounds.x2 + 180 - localBounds.x1;
    const dy = otherBounds.y1 + (otherBounds.h - localBounds.h) / 2 - localBounds.y1;
    cy.batch(() => {
      localNodes.forEach((node) => {
        const position = node.position();
        node.position({ x: position.x + dx, y: position.y + dy });
      });
    });
  }
}

function renderGraph() {
  const container = $("#cy");
  if (!container) return;
  if (typeof cytoscape === "undefined") {
    console.error("[AutoCAB] Cytoscape library not loaded");
    setStatus("Lỗi: Thư viện đồ thị Cytoscape chưa sẵn sàng.", true);
    return;
  }

  const blastMode = state.mode === "blast";
  const elements = blastMode ? blastGraphElements() : cyElements();
  if (state.mode === "master" && state.masterPositions) {
    elements.forEach((element) => {
      const position = state.masterPositions.get(element.data.id);
      if (position) element.position = position;
    });
  }
  if (state.cy) {
    try { state.cy.destroy(); } catch (e) { console.warn(e); }
  }

  try {
    state.cy = cytoscape({
      container,
      elements,
    style: blastMode ? [
      { selector: "node", style: { "background-color": "#f2f4f7", "border-color": "#b8c0cb", "border-width": 1, width: 30, height: 30, "background-image": "data(icon)", "background-fit": "contain", "background-width": "60%", "background-height": "60%", label: "data(label)", color: "#64748b", "font-size": 9, "text-valign": "bottom", "text-margin-y": 7, "text-outline-color": "#fff", "text-outline-width": 3, opacity: 0.65 } },
      { selector: "node.blast-neighborhood, node.blast-surrounding", style: { opacity: 0.85, width: 27, height: 27 } },
      { selector: "node.impact-path", style: { "background-color": "#ee0033", "border-color": "#b80028", "border-width": 3, "background-image": "data(iconActive)", color: "#b80028", "font-weight": "bold", "font-size": 10, width: 36, height: 36, opacity: 1, "z-index": 10 } },
      { selector: "node.selected-cr", style: { "background-color": "#fff", "border-color": "#ee0033", "border-width": 4, "background-image": "data(iconAccent)", color: "#b80028", width: 48, height: 48, "font-size": 12, "font-weight": "bold", opacity: 1, "z-index": 20 } },
      { selector: "edge", style: { width: 1.2, "line-color": "#c4c8ce", "curve-style": "bezier", opacity: 0.4 } },
      { selector: "edge.impact-path", style: { width: 3.5, "line-color": "#ee0033", "target-arrow-color": "#ee0033", "target-arrow-shape": "triangle", "arrow-scale": 1.1, opacity: 1, "z-index": 9 } },
    ] : [
      {
        selector: "node",
        style: {
          "background-color": "#f2f4f7",
          "background-image": "data(icon)",
          "background-fit": "contain",
          "background-width": "60%",
          "background-height": "60%",
          label: "data(label)",
          color: "#0f172a",
          "font-size": 11,
          "font-weight": "600",
          "text-valign": "bottom",
          "text-margin-y": 8,
          width: 40,
          height: 40,
          "border-width": 2,
          "border-color": "data(color)",
          "text-outline-color": "#ffffff",
          "text-outline-width": 3,
        },
      },
      {
        selector: 'node[impact = "UNAVAILABLE"]',
        style: { "background-color": "#ef5350", "background-image": "data(iconActive)", "border-color": "#ffffff", width: 48, height: 48 },
      },
      {
        selector: 'node[impact = "DEGRADED"]',
        style: { "background-color": "#f6ad3c", "background-image": "data(iconActive)", "border-color": "#ffffff", width: 46, height: 46 },
      },
      {
        selector: 'node[impact = "POTENTIAL"]',
        style: { "background-color": "#e8d04c", "border-color": "#ffffff" },
      },
      { selector: "node.context", style: { opacity: 0.16 } },
      { selector: "node.pending-impact", style: { opacity: 0.12 } },
      {
        selector: "node.revealed-impact",
        style: {
          opacity: 1,
          "transition-property": "background-color, border-color, width, height, opacity",
          "transition-duration": "420ms",
        },
      },
      {
        selector: "node.current-step",
        style: {
          "border-width": 6,
          "border-color": "#ee0033",
          "overlay-color": "#93c5fd",
          "overlay-opacity": 0.18,
          "z-index": 30,
        },
      },
      {
        selector: "edge.topology",
        style: {
          width: 1.5,
          "line-color": "#94a3b8",
          "target-arrow-color": "#94a3b8",
          "target-arrow-shape": "triangle",
          "curve-style": "bezier",
          label: "data(label)",
          color: "#475569",
          "font-size": 8,
          "font-weight": "500",
          "text-rotation": "autorotate",
          "text-background-color": "#ffffff",
          "text-background-opacity": 0.9,
        },
      },
      {
        selector: "edge.impact-path",
        style: {
          width: 4,
          "line-color": "#fb7185",
          "target-arrow-color": "#fb7185",
          "target-arrow-shape": "triangle",
          "curve-style": "bezier",
          "line-style": "dashed",
          "z-index": 20,
        },
      },
      { selector: "edge.pending-impact-edge", style: { display: "none" } },
      {
        selector: "edge.current-step-edge",
        style: {
          width: 6,
          "line-color": "#f8c15c",
          "target-arrow-color": "#f8c15c",
          "line-style": "solid",
        },
      },
      { selector: ":selected", style: { "overlay-color": "#90cdf4", "overlay-opacity": 0.2 } },
    ],
    layout: {
      name: state.mode === "impact" ? "breadthfirst" : state.masterPositions ? "preset" : "cose",
      directed: true,
      padding: 34,
      animate: false,
      spacingFactor: 1.25,
    },
    minZoom: 0.2,
    maxZoom: 2.4,
  });
    if (state.mode === "master" && !state.masterPositions) {
      state.masterPositions = new Map(state.cy.nodes().map((node) => [node.id(), { ...node.position() }]));
    }
    if (blastMode) layoutBlastNeighborhood(state.cy);
    state.cy.on("tap", "node", (event) => showDetails(event.target.data()));
    if (state.mode === "impact" && state.animation.currentStep >= 0) {
      focusAnimationStep(false);
    }
    const renderedCy = state.cy;
    setTimeout(() => {
      if (state.cy === renderedCy) {
        renderedCy.resize();
        if (blastMode) {
          const focus = renderedCy.nodes(".blast-neighborhood, .blast-surrounding");
          if (focus.length) {
            renderedCy.fit(focus, 65);
            if (renderedCy.zoom() > 1.3) renderedCy.zoom(1.3);
          }
        } else {
          renderedCy.fit(undefined, 30);
        }
      }
    }, 120);
  } catch (err) {
    console.error("[AutoCAB] Cytoscape init error:", err);
    setStatus(`Lỗi khởi tạo đồ thị: ${err.message}`, true);
  }
}

function clearAnimationTimer() {
  if (state.animation.timer) window.clearTimeout(state.animation.timer);
  state.animation.timer = null;
}

function pauseAnimation() {
  clearAnimationTimer();
  state.animation.playing = false;
  const playButton = $("#animation-play");
  if (playButton) playButton.textContent = "Play";
}

function renderStepTrack() {
  const track = $("#step-track");
  track.innerHTML = state.animation.steps.map((step) => {
    let status = "pending";
    if (step.index < state.animation.currentStep) status = "complete";
    if (step.index === state.animation.currentStep) status = "current";
    return `<button type="button" class="step-marker ${status}" data-step="${step.index}" aria-label="Go to step ${step.index + 1}: ${step.title}">${step.index + 1}</button>`;
  }).join("");
  track.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => {
      pauseAnimation();
      showAnimationStep(Number(button.dataset.step));
    });
  });
}

function renderAnimationPanel() {
  const step = state.animation.steps[state.animation.currentStep];
  if (!step) return;
  $("#step-counter").textContent = `Step ${step.index + 1} of ${state.animation.steps.length}`;
  $("#step-title").textContent = step.title;
  $("#step-description").textContent = step.description;
  $("#step-previous").disabled = step.index === 0;
  $("#step-next").disabled = step.index === state.animation.steps.length - 1;
  $("#animation-finish").disabled = step.index === state.animation.steps.length - 1;
  $("#animation-play").textContent = state.animation.playing ? "Pause" : "Play";
  renderStepTrack();
}

function focusAnimationStep(animate = true) {
  if (!state.cy) return;
  const step = state.animation.steps[state.animation.currentStep];
  if (!step) return;
  const currentNodes = state.cy.nodes().filter((node) => step.entityIds.includes(node.id()));
  if (!currentNodes.length) return;
  const duration = animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 360 : 0;
  state.cy.animate({ fit: { eles: currentNodes, padding: 140 }, duration });
  showDetails(currentNodes[0].data());
}

function updateGraphForAnimationStep() {
  if (!state.cy) return;
  state.cy.batch(() => {
    state.cy.nodes().forEach((node) => {
      const impactStep = Number(node.data("impactStep"));
      const finalImpact = node.data("finalImpact");
      const affected = impactStep >= 0;
      const revealed = affected && impactStep <= state.animation.currentStep;
      const current = revealed && impactStep === state.animation.currentStep;
      node.removeClass("context pending-impact revealed-impact current-step");
      if (!affected) node.addClass("context");
      else if (!revealed) node.addClass("pending-impact");
      else {
        node.addClass("revealed-impact");
        if (current) node.addClass("current-step");
      }
      node.data("impact", revealed ? finalImpact : "UNAFFECTED");
    });

    state.cy.edges(".impact-path").forEach((edge) => {
      const stepIndex = Number(edge.data("stepIndex"));
      edge.removeClass("pending-impact-edge revealed-impact-edge current-step-edge");
      if (stepIndex > state.animation.currentStep) edge.addClass("pending-impact-edge");
      else if (stepIndex === state.animation.currentStep) edge.addClass("current-step-edge");
      else edge.addClass("revealed-impact-edge");
    });
  });
}

function showAnimationStep(index, focus = true) {
  if (!state.animation.steps.length) return;
  state.animation.currentStep = Math.max(0, Math.min(index, state.animation.steps.length - 1));
  updateGraphForAnimationStep();
  renderAnimationPanel();
  if (focus) focusAnimationStep();
}

function scheduleAnimationStep() {
  clearAnimationTimer();
  if (!state.animation.playing) return;
  if (state.animation.currentStep >= state.animation.steps.length - 1) {
    pauseAnimation();
    setStatus(`Propagation complete: ${state.impact.affected_entities.length} affected entities.`);
    return;
  }
  state.animation.timer = window.setTimeout(() => {
    showAnimationStep(state.animation.currentStep + 1);
    scheduleAnimationStep();
  }, state.animation.speed);
}

function playAnimation() {
  if (!state.animation.steps.length) return;
  if (state.animation.currentStep >= state.animation.steps.length - 1) showAnimationStep(0);
  state.animation.playing = true;
  $("#animation-play").textContent = "Pause";
  scheduleAnimationStep();
}

function prepareImpactAnimation() {
  pauseAnimation();
  state.animation.steps = ImpactAnimation.buildAnimationSteps(state.impact);
  state.animation.pathEdges = ImpactAnimation.buildImpactPathEdges(state.impact, state.animation.steps);
  state.animation.currentStep = state.animation.steps.length ? 0 : -1;
}

function showDetails(data) {
  $("#detail-name").textContent = data.name || data.id;
  const displayProperties = Object.fromEntries(
    Object.entries(data).filter(
      ([key]) => !["label", "color", "icon", "iconActive", "iconAccent", "path", "evidence", "reason", "finalImpact", "impactStep"].includes(key),
    ),
  );
  const values = [
    data.id,
    data.type,
    data.impact,
    data.source || "—",
    data.criticality || "—",
    data.reason || "—",
    data.path?.length ? data.path.join(" → ") : "—",
    JSON.stringify(displayProperties, null, 2),
  ];
  $("#detail-fields").querySelectorAll("dd").forEach((element, index) => {
    element.textContent = values[index];
  });
}

function setMode(mode) {
  if (mode === "impact" && !state.impact) {
    if (state.blastRadius) mode = "blast";
    else return;
  }
  if (mode === "blast" && !state.blastRadius) return;
  if (mode !== "impact") pauseAnimation();
  state.mode = mode;
  $("#master-mode").classList.toggle("active", mode === "master");
  $("#impact-mode")?.classList.toggle("active", mode === "impact" || mode === "blast");
  $("#graph-title").textContent = mode === "blast" ? `Chuỗi tác động · ${state.selectedCrId}` : mode === "master" ? "Master Knowledge Graph" : "Calculated Impact Graph";
  $("#mode-label").textContent = mode === "blast" ? "Chuỗi tác động màu đỏ · ngữ cảnh màu xám" : mode === "master" ? "Source-of-truth topology" : "Ephemeral simulation overlay";
  const showAnimation = mode === "impact" && state.animation.steps.length > 0;
  $("#animation-panel").hidden = !showAnimation;
  $(".graph-shell").classList.toggle("animation-visible", showAnimation);
  renderGraph();
  if (showAnimation) renderAnimationPanel();
}

async function selectCrBlastRadius(crId) {
  const request = ++state.blastRequest;
  state.selectedCrId = crId;
  document.querySelectorAll(".cr-card[data-cr-id]").forEach((card) => {
    card.classList.toggle("selected", card.dataset.crId === crId);
  });
  document.querySelectorAll(".conflict-cr-tag[data-cr-id]").forEach((tag) => {
    tag.classList.toggle("selected", tag.dataset.crId === crId);
  });
  setStatus(`Đang tải chuỗi tác động của ${crId}…`);
  try {
    const graph = await api(`/api/v1/cr/${encodeURIComponent(crId)}/blast-radius?include_context=true`);
    if (request !== state.blastRequest) return;
    state.blastRadius = graph;
    if ($("#impact-mode")) $("#impact-mode").disabled = false;
    setMode("blast");
    setStatus(`${crId}: tập trung ${graph.nodes.length} nút liên quan trong toàn bộ ${state.master.nodes.length} nút.`);
  } catch (error) {
    if (request === state.blastRequest) setStatus(`Không tải được đồ thị ${crId}: ${error.message}`, true);
  }
}

function renderKpiBar(queue) {
  if (!queue) return;
  $("#kpi-total").textContent = queue.total_count ?? 0;
  $("#kpi-green").textContent = queue.green_count ?? 0;
  $("#kpi-yellow").textContent = queue.yellow_count ?? 0;
  $("#kpi-red").textContent = queue.red_count ?? 0;
  $("#conflict-count-pill").textContent = (queue.conflict_groups || []).length;
}

function crLifecycleStage(cr) {
  const approval = String(cr.approval_status || "PENDING").toUpperCase();
  const status = String(cr.status || "PENDING").toUpperCase();
  if (approval === "REJECTED" || ["COMPLETED", "CANCELLED"].includes(status)) return "closed";
  if (approval === "PENDING" || ["DRAFT", "SUBMITTED", "PENDING"].includes(status)) return "waiting";
  return "processing";
}

function allCrListItems(queue) {
  const items = new Map((queue?.items || []).map((item) => [item.cr_id, item]));
  for (const cr of (Array.isArray(state.crs) ? state.crs : [])) {
    items.set(cr.id, { ...(items.get(cr.id) || {}), ...cr, cr_id: cr.id });
  }
  for (const pkg of (Array.isArray(state.processedPackages) ? state.processedPackages : [])) {
    if (pkg.status !== "REQUIRES_REVIEW") continue;
    const crId = pkg.inferred_cr_id || pkg.package_id;
    if (items.has(crId)) continue;
    items.set(crId, {
      cr_id: crId,
      title: pkg.package_name,
      action: "Chờ đối soát",
      target_id: `${pkg.artifacts.length} tệp trong package`,
      requested_by: pkg.source_system,
      status: "DRAFT",
      approval_status: "PENDING",
      triage_status: "UNKNOWN",
      package_id: pkg.package_id,
    });
  }
  return [...items.values()];
}

function renderQueueCards(queue) {
  const container = $("#queue-cards-container");
  if (!container) return;
  const allItems = allCrListItems(queue);
  const counts = { waiting: 0, processing: 0, closed: 0 };
  allItems.forEach((item) => { counts[crLifecycleStage(item)] += 1; });
  $("#cr-list-total").textContent = `${allItems.length} CR`;
  $("#cr-count-waiting").textContent = counts.waiting;
  $("#cr-count-processing").textContent = counts.processing;
  $("#cr-count-closed").textContent = counts.closed;
  const items = allItems.filter((item) => crLifecycleStage(item) === state.crStage);

  if (!items.length) {
    container.innerHTML = `<p class="loading-text">Chưa có CR trong mục này.</p>`;
    return;
  }

  container.innerHTML = items
    .map((it) => {
      const triageStatus = String(it.triage_status || it.risk_level || "UNKNOWN").toUpperCase();
      const pillClass = triageStatus === "RED" || triageStatus === "HIGH" || triageStatus === "CRITICAL" ? "red" : triageStatus === "GREEN" || triageStatus === "LOW" ? "green" : "yellow";
      const timeStr = it.start_time ? `${new Date(it.start_time).toLocaleDateString("vi-VN")} · ${formatTime(it.start_time)}–${formatTime(it.end_time)}` : "Chưa xếp lịch";
      const targetLabel = String(it.target_id || "Chưa xác định").replace(/^[^:]+:/, "");
      const title = it.title || `${it.action || "CHANGE"} ${targetLabel}`;
      const owner = it.requested_by || it.owner_team || "Chưa rõ người yêu cầu";
      const conflict = Boolean(it.conflict_group_id);

      return `
        <div class="cr-card${state.selectedCrId === it.cr_id ? " selected" : ""}" data-cr-id="${escapeHtml(it.cr_id)}" role="button" tabindex="0" aria-label="Xem đồ thị ${escapeHtml(it.cr_id)}">
          <div class="cr-card-header">
            <span class="cr-id-badge">${escapeHtml(it.cr_id)}</span>
            <span class="tag-pill ${pillClass}">${escapeHtml(triageStatus)}</span>
          </div>
          <div class="cr-card-action">${escapeHtml(it.action || "CHANGE")} ${escapeHtml(targetLabel)}</div>
          <p class="cr-card-description" title="${escapeHtml(title)}">${escapeHtml(title)}</p>
          <div class="cr-card-meta">${it.package_id ? "Nguồn package" : "Yêu cầu bởi"}: ${escapeHtml(owner)}</div>
          ${it.package_id ? '<div class="cr-card-meta">Chưa đối soát với Master Graph</div>' : ""}
          <div class="cr-card-meta"><span>${escapeHtml(timeStr)}</span>${conflict ? '<span class="cr-conflict-tag">Xung đột</span>' : ""}</div>
          ${it.package_id ? '<div class="cr-card-footer"><span class="cr-card-meta">Đang chờ rà soát</span></div>' : ""}
        </div>
      `;
    })
    .join("");

  container.querySelectorAll(".cr-card[data-cr-id]").forEach((card) => {
    if (allItems.find((item) => item.cr_id === card.dataset.crId)?.package_id) return;
    card.addEventListener("click", () => selectCrBlastRadius(card.dataset.crId));
    card.addEventListener("keydown", (event) => {
      if (event.target !== card) return;
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectCrBlastRadius(card.dataset.crId);
      }
    });
  });

}

function renderConflictGroups(queue) {
  const container = $("#conflict-groups-container");
  if (!container || !queue) return;

  const groups = queue.conflict_groups || [];
  if (!groups.length) {
    container.innerHTML = `<div class="section-intro">Không phát hiện nhóm xung đột nào trong đợt này. Các CR hoạt động trên các miền độc lập.</div>`;
    return;
  }

  container.innerHTML = groups
    .map((g) => {
      const crIds = Array.isArray(g.cr_ids) ? g.cr_ids : [];
      const crTags = crIds.map((id) => `<button type="button" class="conflict-cr-tag${state.selectedCrId === id ? " selected" : ""}" data-cr-id="${escapeHtml(id)}">${escapeHtml(id)}</button>`).join(" ");
      const singleList = Object.entries(g.single_states || {})
        .map(([id, st]) => `<span>${escapeHtml(id)}: <b>${escapeHtml(st)}</b></span>`)
        .join(" · ");
      const reasons = (g.conflict_reasons || []).map((r) => `<li>${escapeHtml(r)}</li>`).join("");

      return `
        <div class="conflict-card" data-group-id="${escapeHtml(g.group_id)}">
          <div class="conflict-card-header">
            <span class="conflict-title">⚠️ ${escapeHtml(g.title)}</span>
            <span class="tag-pill red">${escapeHtml(g.risk_level)}</span>
          </div>
          <div class="conflict-cr-tags">${crTags}</div>
          <div class="conflict-diff">
            <div class="conflict-diff-row">
              <span>Tác động đơn lẻ:</span>
              <span>${singleList}</span>
            </div>
            <div class="conflict-diff-row">
              <span>Tác động gộp đồng thời:</span>
              <strong class="danger">🚨 ${escapeHtml(g.combined_state)} (Outage)</strong>
            </div>
          </div>
          <ul class="conflict-reasons">${reasons}</ul>
          <div id="stagger-box-${escapeHtml(g.group_id)}" class="stagger-schedule-box" hidden></div>
          <div class="cr-card-footer">
            <button type="button" class="btn-card-action btn-view-combined" data-group-id="${escapeHtml(g.group_id)}">🎬 Xem lan truyền gộp</button>
            <button type="button" class="btn-card-action btn-toggle-stagger" data-group-id="${escapeHtml(g.group_id)}">⚡ Tự động giãn lịch 15p</button>
          </div>
        </div>
      `;
    })
    .join("");

  container.querySelectorAll(".conflict-cr-tag[data-cr-id]").forEach((tag) => {
    tag.addEventListener("click", () => selectCrBlastRadius(tag.dataset.crId));
  });

  container.querySelectorAll(".btn-view-combined").forEach((btn) => {
    btn.addEventListener("click", () => {
      const groupId = btn.dataset.groupId;
      const group = groups.find((g) => g.group_id === groupId);
      if (group) {
        const groupCrs = state.crs.filter((c) => group.cr_ids.includes(c.id));
        if (groupCrs.length) runAnalysis(groupCrs, true);
        else setStatus("Không tìm thấy đủ dữ liệu CR để phân tích gộp", true);
      }
    });
  });

  container.querySelectorAll(".btn-toggle-stagger").forEach((btn) => {
    btn.addEventListener("click", () => {
      const groupId = btn.dataset.groupId;
      const group = groups.find((g) => g.group_id === groupId);
      const box = $(`#stagger-box-${groupId}`);
      if (box && group && group.staggered_schedule) {
        if (!box.hidden) {
          box.hidden = true;
          return;
        }
        const schedLines = Object.entries(group.staggered_schedule)
          .map(([cid, s]) => {
            const start = formatTime(s.start_time);
            const end = formatTime(s.end_time);
            return `• <strong>${escapeHtml(cid)}</strong>: ${start} → ${end} (đệm hồi phục +${escapeHtml(s.buffer_minutes)}p)`;
          })
          .join("<br/>");
        box.innerHTML = `<strong>Lịch trình giãn cách an toàn được đề xuất:</strong><br/>${schedLines}`;
        box.hidden = false;
      }
    });
  });
}

function setupTabs() {
  const tabs = [
    { btn: $("#tab-btn-ingest"), pane: $("#tab-pane-ingest") },
    { btn: $("#tab-btn-queue"), pane: $("#tab-pane-queue") },
    { btn: $("#tab-btn-mop"), pane: $("#tab-pane-mop") },
    { btn: $("#tab-btn-hyperscale"), pane: $("#tab-pane-hyperscale") },
    { btn: $("#tab-btn-ocs"), pane: $("#tab-pane-ocs") },
  ].filter(({ btn, pane }) => btn && pane);

  tabs.forEach(({ btn, pane }, index) => {
    btn.setAttribute("aria-controls", pane.id);
    btn.tabIndex = btn.classList.contains("active") ? 0 : -1;
    btn.addEventListener("click", () => {
      tabs.forEach((t) => {
        t.btn.classList.remove("active");
        t.btn.setAttribute("aria-selected", "false");
        t.btn.tabIndex = -1;
        t.pane.classList.remove("active");
        t.pane.hidden = true;
      });
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      btn.tabIndex = 0;
      pane.classList.add("active");
      pane.hidden = false;
    });
    btn.addEventListener("keydown", (event) => {
      if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) return;
      event.preventDefault();
      let nextIndex = index;
      if (event.key === "Home") nextIndex = 0;
      else if (event.key === "End") nextIndex = tabs.length - 1;
      else if (event.key === "ArrowLeft" || event.key === "ArrowUp") nextIndex = (index - 1 + tabs.length) % tabs.length;
      else nextIndex = (index + 1) % tabs.length;
      tabs[nextIndex].btn.focus();
      tabs[nextIndex].btn.click();
    });
  });

  document.querySelectorAll(".cr-stage-tab").forEach((button) => {
    button.addEventListener("click", () => {
      state.crStage = button.dataset.stage;
      document.querySelectorAll(".cr-stage-tab").forEach((tab) => {
        const active = tab === button;
        tab.classList.toggle("active", active);
        tab.setAttribute("aria-pressed", String(active));
      });
      renderQueueCards(state.reviewQueue);
    });
  });
}

/* ==========================================================================
   CR Ingestion & Standardization (Pre-CAB Gate) Logic
   ========================================================================== */

function guessFolderFilePurpose(file) {
  const name = file.name.toLowerCase();
  if (name.startsWith(".~lock.") || name.startsWith("~$")) return ["Tệp tạm", "Bỏ qua"];
  if (name.endsWith(".xlsx")) {
    if (name.includes("formtest") || name.includes("form test")) return ["Biểu mẫu kiểm thử", "Chờ kiểm tra"];
    if (name.includes("kpi")) return ["KPI giám sát", "Chờ kiểm tra"];
    return ["Workbook Excel", "Chờ kiểm tra cấu trúc"];
  }
  if (name.endsWith(".docx")) return [name.includes("hướng dẫn") ? "Hướng dẫn" : "Tài liệu Word", "Chờ kiểm tra"];
  if (name.endsWith(".zip")) return ["Gói đính kèm", "Kiểm kê"];
  if (name.endsWith(".xls") || name.endsWith(".7z") || name.endsWith(".msg")) return ["Chưa xác định", "Chưa hỗ trợ"];
  return ["Chưa xác định", "Chưa hỗ trợ"];
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(new Error(`Không đọc được ${file.name}`));
    reader.readAsDataURL(file);
  });
}

function renderFolderInventory(artifacts = null) {
  const body = $("#folder-inventory-body");
  const wrap = $("#folder-inventory-wrap");
  if (!body || !wrap) return;
  const rows = artifacts || state.ingest.folderFiles.map((file) => {
    const [purposeLabel, status] = guessFolderFilePurpose(file);
    return { relative_path: file.webkitRelativePath || file.name, purpose_label: purposeLabel, size_bytes: file.size, support_status: status };
  });
  body.innerHTML = rows.map((item) => `
    <tr>
      <td title="${escapeHtml(item.relative_path)}">${escapeHtml(item.relative_path)}</td>
      <td>${escapeHtml(item.purpose_label)}</td>
      <td>${(Number(item.size_bytes || 0) / 1024).toFixed(1)} KB</td>
      <td><span class="artifact-status status-${escapeHtml(String(item.support_status).toLowerCase())}">${escapeHtml(item.support_status)}</span></td>
    </tr>`).join("");
  wrap.hidden = rows.length === 0;
}

function setupFolderIntake() {
  const input = $("#cr-folder-input");
  const select = $("#btn-select-cr-folder");
  const inspect = $("#btn-inspect-package");
  const process = $("#btn-process-package");
  const actions = document.querySelector(".folder-intake-actions");
  if (!input || !select || !inspect || !process) return;
  select.addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    const files = Array.from(input.files || []);
    state.ingest.folderFiles = files;
    state.ingest.package = null;
    const total = files.reduce((sum, file) => sum + file.size, 0);
    const root = files[0]?.webkitRelativePath?.split("/")[0] || "CR package";
    $("#folder-intake-empty").hidden = files.length > 0;
    if (actions) actions.hidden = files.length === 0;
    const summary = $("#folder-intake-summary");
    summary.hidden = files.length === 0;
    summary.textContent = `${root} · ${files.length} tệp · ${(total / 1024 / 1024).toFixed(2)} MB`;
    inspect.disabled = !files.length || files.length > 200 || total > 100 * 1024 * 1024;
    process.disabled = true;
    renderFolderInventory();
  });
  inspect.addEventListener("click", async () => {
    const files = state.ingest.folderFiles;
    if (!files.length || inspect.disabled) return;
    inspect.disabled = true;
    inspect.textContent = "Đang kiểm tra…";
    try {
      const uploads = await Promise.all(files.map(async (file) => ({
        relative_path: file.webkitRelativePath || file.name,
        filename: file.name,
        size_bytes: file.size,
        content_base64: await fileToBase64(file),
      })));
      const packageName = files[0]?.webkitRelativePath?.split("/")[0] || "CR package";
      const result = await api("/api/v1/cr-packages", { method: "POST", body: JSON.stringify({ package_name: packageName, files: uploads }) });
      state.ingest.package = result;
      renderFolderInventory(result.artifacts);
      $("#folder-intake-summary").textContent = `${result.package_name} · ${result.package_kind} · Đầy đủ ${result.completeness_percent}% · ${result.status}`;
      process.disabled = !result.artifacts.some((item) => item.support_status === "READY");
      setStatus(`Đã kiểm tra ${result.artifacts.length} tệp trong ${result.package_name}.`);
    } catch (error) {
      setStatus(`Không thể kiểm tra package: ${error.message}`, true);
    } finally {
      inspect.disabled = false;
      inspect.textContent = "Kiểm tra package";
    }
  });
  process.addEventListener("click", async () => {
    if (!state.ingest.package || process.disabled) return;
    process.disabled = true;
    process.textContent = "Đang xử lý…";
    try {
      const result = await api(`/api/v1/cr-packages/${encodeURIComponent(state.ingest.package.package_id)}/process`, { method: "POST" });
      state.ingest.package = result.package;
      const targetCount = result.target_nodes.length;
      const commandCount = result.paired_commands.length;
      const llm = result.llm_parse || { status: "UNAVAILABLE", annotated_steps: 0, total_steps: 0, annotations: [], warnings: ["Không nhận được trạng thái LLM."] };
      const llmAnnotations = (llm.annotations || []).map((item) => `<li><code>${escapeHtml(item.source_ref)}</code> · <strong>${escapeHtml(item.action_kind)}</strong>${item.phase_suggestion ? ` · ${escapeHtml(item.phase_suggestion)}` : ""} — ${escapeHtml(item.action_description)}<small>Bằng chứng: “${escapeHtml(item.evidence_quote)}” · tin cậy ${Math.round(item.confidence * 100)}%</small></li>`).join("");
      const llmDetails = `<details class="package-llm-results"><summary>LLM ${escapeHtml(llm.status)} · ${llm.annotated_steps}/${llm.total_steps} bước có chú giải</summary><small>Đây là gợi ý có dẫn chứng; lệnh và giai đoạn gốc từ parser rule không bị thay đổi.</small>${llmAnnotations ? `<ol>${llmAnnotations}</ol>` : ""}${(llm.warnings || []).map((warning) => `<small>${escapeHtml(warning)}</small>`).join("")}</details>`;
      const output = $("#folder-process-result");
      output.hidden = false;
      output.innerHTML = `<strong>Đã xử lý package</strong><span>${targetCount} node · ${commandCount} cặp lệnh · ${result.kpi_metrics.length} KPI</span>${llmDetails}<small>${escapeHtml(result.review_blockers.join(" · "))}</small>`;
      const exportButton = document.createElement("button");
      exportButton.type = "button";
      exportButton.className = "secondary-btn package-parser-export";
      exportButton.textContent = "Tải JSON parser Rule + LLM";
      exportButton.addEventListener("click", () => {
        const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        const crName = (result.package.inferred_cr_id || result.package.package_name || "CR")
          .replace(/[^a-zA-Z0-9._-]+/g, "_");
        link.href = url;
        link.download = `${crName}_parser_rule_llm.json`;
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      });
      output.append(exportButton);
      state.processedPackages = await api("/api/v1/cr-packages");
      state.crStage = "waiting";
      document.querySelectorAll(".cr-stage-tab").forEach((tab) => {
        const active = tab.dataset.stage === "waiting";
        tab.classList.toggle("active", active);
        tab.setAttribute("aria-pressed", String(active));
      });
      renderQueueCards(state.reviewQueue);
      setStatus(`Đã lưu ${result.package.inferred_cr_id || result.package.package_id} vào danh sách CR chờ rà soát Master Graph.`);
    } catch (error) {
      setStatus(`Xử lý package thất bại: ${error.message}`, true);
    } finally {
      process.textContent = "Xử lý file hợp lệ";
    }
  });
}

function setupIngestionTab() {
  const presetMeta = {
    PRESET_BO_IP_CISCO: {
      id: "CR-IP-CISCO-01",
      title: "[VNM.BO] Reboot Switch Cisco Nexus 3172 Xử Lý Tràn RAM",
      target: "host:compute-17",
      action: "REBOOT",
    },
    PRESET_BO_IP_VIPA: {
      id: "CR-IP-VIPA-01",
      title: "[VIPA] Chuyển Phân Luồng Route RechargeMe sang NX93180",
      target: "host:storage-04",
      action: "ADD_ROUTE",
    },
    PRESET_BO_IP_F5: {
      id: "CR-IP-F5-01",
      title: "[F5 LB] Tách Node Khỏi Pool mBCCS & Cập Nhật iRules",
      target: "service:mbccs-gateway",
      action: "REMOVE",
    },
    PRESET_OCS_61_PASS: {
      id: "CR-20260920-001",
      title: "[OCS 6.1] Chuyển đổi định tuyến Data 5G sang cụm OCS-Core-02",
      target: "host:compute-02",
      action: "ADD_ROUTE",
    },
    PRESET_OCS_61_CONFLICT: {
      id: "CR-20260920-002",
      title: "[OCS 6.1] Khởi động lại dịch vụ OCS Rating Engine đợt 2",
      target: "host:compute-01",
      action: "REBOOT",
    },
    PRESET_BAD_MOP: {
      id: "CR-BAD-01",
      title: "[LỖI MOP] Sai chính tả drop database và không có rollback",
      target: "database:ocs-rating-db",
      action: "REMOVE",
    },
  };

  function applyPreset(presetKey) {
    state.ingest.selectedPreset = presetKey;
    const meta = presetMeta[presetKey];
    if (meta) {
      const crIdInput = $("#ingest-cr-id");
      const titleInput = $("#ingest-title");
      const targetInput = $("#ingest-target");
      const actionSelect = $("#ingest-action");
      if (crIdInput) crIdInput.value = meta.id;
      if (titleInput) titleInput.value = meta.title;
      if (targetInput) targetInput.value = meta.target;
      if (actionSelect) actionSelect.value = meta.action;
    }
    document.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.preset === presetKey);
    });
  }

  // Set default preset
  applyPreset("PRESET_BO_IP_CISCO");

  // Preset buttons event listeners
  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const preset = btn.dataset.preset;
      applyPreset(preset);
    });
  });

  // Dropzone handling
  setupFolderIntake();

  const dropzone = $("#cr-dropzone");
  const fileInput = $("#cr-file-input");
  const selectedFileInfo = $("#selected-file-info");
  const selectedFileName = $("#selected-file-name");
  const btnRemoveFile = $("#btn-remove-file");

  if (dropzone && fileInput) {
    dropzone.addEventListener("click", (e) => {
      if (e.target !== btnRemoveFile && !e.target.closest("#btn-remove-file")) {
        fileInput.click();
      }
    });

    ["dragenter", "dragover"].forEach((eventName) => {
      dropzone.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropzone.classList.add("dragover");
      });
    });

    ["dragleave", "drop"].forEach((eventName) => {
      dropzone.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropzone.classList.remove("dragover");
      });
    });

    dropzone.addEventListener("drop", (e) => {
      const dt = e.dataTransfer;
      const files = dt?.files;
      if (files && files.length > 0) {
        handleFileSelection(files[0]);
      }
    });

    fileInput.addEventListener("change", (e) => {
      if (e.target.files && e.target.files.length > 0) {
        handleFileSelection(e.target.files[0]);
      }
    });
  }

  if (btnRemoveFile) {
    btnRemoveFile.addEventListener("click", (e) => {
      e.stopPropagation();
      state.ingest.selectedFile = null;
      if (fileInput) fileInput.value = "";
      if (selectedFileInfo) selectedFileInfo.hidden = true;
    });
  }

  function handleFileSelection(file) {
    const extension = file.name.split(".").pop()?.toLowerCase();
    const allowedExtensions = new Set(["xlsx", "docx", "txt", "json"]);
    const maxFileSize = 15 * 1024 * 1024;
    if (!allowedExtensions.has(extension)) {
      setStatus("Định dạng tệp không được hỗ trợ. Chỉ chấp nhận XLSX, DOCX, TXT hoặc JSON.", true);
      return;
    }
    if (file.size > maxFileSize) {
      setStatus("Tệp vượt quá giới hạn 15 MB.", true);
      return;
    }
    const reader = new FileReader();
    const isBinary = extension === "xlsx" || extension === "docx";

    reader.onload = (e) => {
      if (isBinary) {
        const dataUrl = e.target.result;
        const base64 = dataUrl.split(",")[1] || "";
        state.ingest.selectedFile = {
          name: file.name,
          size: file.size,
          isBinary: true,
          base64: base64,
        };
      } else {
        state.ingest.selectedFile = {
          name: file.name,
          size: file.size,
          isBinary: false,
          text: e.target.result,
        };
      }
      if (selectedFileName) selectedFileName.textContent = `📄 ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
      if (selectedFileInfo) selectedFileInfo.hidden = false;
    };

    reader.onerror = () => setStatus("Không thể đọc tệp đã chọn. Vui lòng thử lại.", true);

    if (isBinary) {
      reader.readAsDataURL(file);
    } else {
      reader.readAsText(file);
    }
  }

  // Standardize & Parse button click
  const btnRunStandardize = $("#btn-run-standardize");
  if (btnRunStandardize) {
    btnRunStandardize.addEventListener("click", runStandardizePipeline);
  }

  // Copy & Download JSON buttons
  const btnCopyJson = $("#btn-copy-json");
  if (btnCopyJson) {
    btnCopyJson.addEventListener("click", () => {
      if (!state.ingest.standardizedResult) return;
      const jsonStr = JSON.stringify(state.ingest.standardizedResult, null, 2);
      copyText(jsonStr, btnCopyJson, "✅ Đã chép!", "📋 Sao chép");
    });
  }

  const btnDownloadJson = $("#btn-download-json");
  if (btnDownloadJson) {
    btnDownloadJson.addEventListener("click", () => {
      if (!state.ingest.standardizedResult) return;
      const jsonStr = JSON.stringify(state.ingest.standardizedResult, null, 2);
      const blob = new Blob([jsonStr], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${state.ingest.standardizedResult.cr_id || "CR"}_standardized.json`;
      a.click();
      URL.revokeObjectURL(url);
    });
  }

  // Submit to Review Queue button
  const btnSubmitToQueue = $("#btn-submit-to-queue");
  if (btnSubmitToQueue) {
    btnSubmitToQueue.addEventListener("click", submitStandardizedCR);
  }
}

async function runStandardizePipeline() {
  const progressBox = $("#ingest-progress-box");
  const progressFill = $("#ingest-progress-fill");
  const progressPercent = $("#ingest-progress-percent");
  const outputDash = $("#ingest-output-dashboard");
  const runButton = $("#btn-run-standardize");

  if (!progressBox) return;

  if (runButton?.disabled) return;
  if (runButton) {
    runButton.disabled = true;
    runButton.textContent = "⏳ Đang chuẩn hóa kịch bản…";
  }

  progressBox.hidden = false;
  if (outputDash) outputDash.hidden = true;

  // Reset stages
  for (let i = 1; i <= 4; i++) {
    const card = $(`#stage-card-${i}`);
    const icon = $(`#stage-icon-${i}`);
    const time = $(`#stage-time-${i}`);
    const detail = $(`#stage-detail-${i}`);
    if (card) card.className = "pipeline-step-item pending";
    if (icon) icon.textContent = "○";
    if (time) time.textContent = "—";
    if (detail) detail.textContent = "Đang chờ xử lý...";
  }

  if (progressFill) progressFill.style.width = "0%";
  if (progressPercent) progressPercent.textContent = "0%";

  const payload = {
    cr_id: $("#ingest-cr-id")?.value?.trim() || null,
    title: $("#ingest-title")?.value?.trim() || null,
    target_id: $("#ingest-target")?.value?.trim() || null,
    action: $("#ingest-action")?.value || null,
    preset_key: state.ingest?.selectedPreset || null,
    filename: state.ingest?.selectedFile?.name || null,
    file_base64: state.ingest?.selectedFile?.base64 || null,
    raw_text: state.ingest?.selectedFile?.text || $("#ingest-raw-text")?.value?.trim() || null,
  };

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  try {
    // Stage 1: Running
    setStageStatus(1, "running", "⟳", "Đang trích xuất Metadata & kiểm tra schema...");
    if (progressFill) progressFill.style.width = "25%";
    if (progressPercent) progressPercent.textContent = "25%";

    const apiPromise = api("/api/cr/standardize", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    await sleep(250);

    const res = await apiPromise;
    const stages = res.stages || [];

    // Stage 1 Done
    const s1 = stages[0] || {};
    setStageStatus(1, s1.status === "COMPLETED" ? "done" : "error", s1.status === "COMPLETED" ? "✓" : "✕", s1.detail, `${s1.duration_ms || 15}ms`);

    // Stage 2: Running -> Done
    setStageStatus(2, "running", "⟳", "Đang phân tích cú pháp 4 khối lệnh MOP...");
    if (progressFill) progressFill.style.width = "50%";
    if (progressPercent) progressPercent.textContent = "50%";
    await sleep(250);
    const s2 = stages[1] || {};
    setStageStatus(2, s2.status === "COMPLETED" ? "done" : "error", s2.status === "COMPLETED" ? "✓" : "✕", s2.detail, `${s2.duration_ms || 28}ms`);

    // Stage 3: Running -> Done
    setStageStatus(3, "running", "⟳", "Đang đối soát tính đối xứng Rollback (M → 1)...");
    if (progressFill) progressFill.style.width = "75%";
    if (progressPercent) progressPercent.textContent = "75%";
    await sleep(250);
    const s3 = stages[2] || {};
    const s3Done = s3.status === "COMPLETED";
    setStageStatus(3, s3Done ? "done" : "error", s3Done ? "✓" : "⚠️", s3.detail, `${s3.duration_ms || 12}ms`);

    // Stage 4: Running -> Done
    setStageStatus(4, "running", "⟳", "Đang đóng gói cấu trúc Canonical JSON...");
    if (progressFill) progressFill.style.width = "100%";
    if (progressPercent) progressPercent.textContent = "100%";
    await sleep(250);
    const s4 = stages[3] || {};
    setStageStatus(4, s4.status === "COMPLETED" ? "done" : "error", s4.status === "COMPLETED" ? "✓" : "✕", s4.detail, `${s4.duration_ms || 10}ms`);

    // Save and render
    state.ingest.standardizedResult = res.standardized_cr;
    renderIngestOutput(res);
  } catch (err) {
    console.error("[AutoCAB] Standardize pipeline failed:", err);
    setStageStatus(1, "error", "✕", `Lỗi: ${err.message}`);
    setStatus(`Lỗi chuẩn hóa: ${err.message}`, true);
  } finally {
    if (runButton) {
      runButton.disabled = false;
      runButton.textContent = "⚡ Bắt Đầu Chuẩn Hóa & Bóc Tách Kịch Bản";
    }
  }
}

function setStageStatus(stageNum, statusClass, iconText, detailText, durationText = null) {
  const card = $(`#stage-card-${stageNum}`);
  const icon = $(`#stage-icon-${stageNum}`);
  const time = $(`#stage-time-${stageNum}`);
  const detail = $(`#stage-detail-${stageNum}`);

  if (card) card.className = `pipeline-step-item ${statusClass}`;
  if (icon) icon.textContent = iconText;
  if (detail && detailText) detail.textContent = detailText;
  if (time && durationText) time.textContent = durationText;
}

function renderIngestOutput(res) {
  const outputDash = $("#ingest-output-dashboard");
  if (!outputDash) return;

  outputDash.hidden = false;

  const cr = res.standardized_cr || {};
  const pairedCmds = res.paired_commands || [];
  const kpiChecks = res.kpi_metrics || [];
  const nodes = res.target_nodes || [];

  // Calculate symmetry
  const execCmds = pairedCmds.filter(c => c.phase === "EXECUTE");
  const symmetricCmds = execCmds.filter(c => c.rollback_command && c.rollback_command.trim().length > 0);
  const symmetryPct = execCmds.length > 0 ? Math.round((symmetricCmds.length / execCmds.length) * 100) : 100;

  // Header Card Elements
  const crTitle = $("#out-cr-title");
  const crId = $("#out-cr-id");
  const domainBadge = $("#out-domain-badge");
  const rollbackTime = $("#out-rollback-time");
  const nodeCount = $("#out-node-count");
  const cmdCount = $("#out-cmd-count");
  const symmetryBadge = $("#out-symmetry-badge");
  const execWindow = $("#out-exec-window");

  if (crTitle) crTitle.textContent = res.title || cr.title || "Kịch bản CR";
  if (crId) crId.textContent = `ID: ${res.cr_id || cr.id || "CR-NEW"}`;
  if (domainBadge) domainBadge.textContent = res.domain || "MẢNG IP";
  if (rollbackTime) rollbackTime.textContent = `${res.rollback_time_minutes || 10} Phút`;
  if (nodeCount) nodeCount.textContent = nodes.length || 1;
  if (cmdCount) cmdCount.textContent = pairedCmds.length;
  if (symmetryBadge) {
    symmetryBadge.textContent = `${symmetryPct}% Đối xứng`;
    if (symmetryBadge.parentElement) {
      symmetryBadge.parentElement.style.color = symmetryPct >= 80 ? "#15803D" : "#B91C1C";
    }
  }
  if (execWindow) {
    const start = cr.start_time ? cr.start_time.slice(11, 16) : "00:00";
    const end = cr.end_time ? cr.end_time.slice(11, 16) : "04:30";
    execWindow.textContent = `${start} - ${end}`;
  }

  // Render Target Nodes
  const nodesList = $("#out-nodes-list");
  if (nodesList) {
    if (nodes.length === 0) {
      nodesList.innerHTML = `<span class="node-pill">🎯 ${escapeHtml(cr.target_id || "host:compute-17")}</span>`;
    } else {
      nodesList.innerHTML = nodes.map(n => `
        <span class="node-pill" title="${escapeHtml(n.ip || '')}">
          🖥️ <strong>${escapeHtml(n.name)}</strong> ${n.ip ? `(${escapeHtml(n.ip)})` : ''}
          ${n.area ? `<span class="node-area">${escapeHtml(n.area)}</span>` : ''}
        </span>
      `).join("");
    }
  }

  // Render Paired Commands Table
  const pairedTbody = $("#out-paired-tbody");
  const tableInfo = $("#out-table-info");
  if (pairedTbody) {
    if (pairedCmds.length === 0) {
      pairedTbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-muted); padding: 12px;">Không có lệnh chi tiết</td></tr>`;
    } else {
      pairedTbody.innerHTML = pairedCmds.map(cmd => `
        <tr>
          <td style="text-align: center; color: #64748B;">${cmd.step_no}</td>
          <td class="block-tag">${escapeHtml(cmd.phase)}</td>
          <td class="exec-cli"><code>${escapeHtml(cmd.command)}</code></td>
          <td class="rollback-cli"><code>${cmd.rollback_command ? escapeHtml(cmd.rollback_command) : '—'}</code></td>
        </tr>
      `).join("");
    }
    if (tableInfo) {
      tableInfo.textContent = `Tổng cộng ${pairedCmds.length} cặp lệnh thực thi & khôi phục`;
    }
  }

  // Render KPI Checks Table
  const kpiBlock = $("#out-kpi-block");
  const kpiTbody = $("#out-kpi-tbody");
  if (kpiBlock && kpiTbody) {
    if (kpiChecks.length > 0) {
      kpiBlock.hidden = false;
      kpiTbody.innerHTML = kpiChecks.map(k => `
        <tr>
          <td><strong>${escapeHtml(k.metric)}</strong></td>
          <td><code>${escapeHtml(k.command)}</code></td>
          <td style="color: #059669; font-weight: 600;">${escapeHtml(k.threshold)}</td>
        </tr>
      `).join("");
    } else {
      kpiBlock.hidden = true;
    }
  }

  // Render JSON Code Box
  const jsonPre = $("#out-json-pre");
  if (jsonPre) {
    jsonPre.textContent = JSON.stringify(cr, null, 2);
  }
}

async function submitStandardizedCR() {
  if (!state.ingest?.standardizedResult) {
    alert("Vui lòng chạy chuẩn hóa kịch bản trước khi đẩy vào Hàng đợi thẩm định.");
    return;
  }

  const btnSubmit = $("#btn-submit-to-queue");
  if (btnSubmit) {
    btnSubmit.disabled = true;
    btnSubmit.textContent = "⏳ Đang nạp CR vào Hàng Đợi & Neo4j...";
  }

  try {
    const res = await api("/api/cr/submit", {
      method: "POST",
      body: JSON.stringify({ cr: state.ingest.standardizedResult }),
    });

    // Reload the full records because queue_summary only contains counters.
    const [crs, reviewQueue] = await Promise.all([
      api("/api/cr"),
      api("/api/review-queue"),
    ]);
    state.crs = crs;
    state.reviewQueue = reviewQueue;
    state.crStage = "waiting";
    document.querySelectorAll(".cr-stage-tab").forEach((tab) => {
      const active = tab.dataset.stage === "waiting";
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-pressed", String(active));
    });
    renderKpiBar(state.reviewQueue);
    renderQueueCards(state.reviewQueue);
    renderConflictGroups(state.reviewQueue);

    if (btnSubmit) {
      btnSubmit.textContent = "✅ Đã nạp thành công!";
      btnSubmit.style.background = "#059669";
    }

    setStatus(`Đã nạp thành công ${res.cr_id} vào danh sách CR (tổng ${state.crs.length} CR).`);

    // Automatically transition to the BO Review Queue tab
    setTimeout(() => {
      const tabQueueBtn = $("#tab-btn-queue");
      if (tabQueueBtn) {
        tabQueueBtn.click();
        setTimeout(() => {
          const card = Array.from(document.querySelectorAll(".cr-card[data-cr-id]"))
            .find((item) => item.dataset.crId === res.cr_id);
          if (card) {
            card.scrollIntoView({ behavior: "smooth", block: "center" });
            card.style.transition = "box-shadow 0.4s ease";
            card.style.boxShadow = "0 0 0 3px #EE0033";
            setTimeout(() => { card.style.boxShadow = ""; }, 3000);
          }
        }, 300);
      }
      if (btnSubmit) {
        btnSubmit.disabled = false;
        btnSubmit.textContent = "🚀 Đẩy Vào Hàng Đợi Thẩm Định CAB (Send to Review Queue)";
        btnSubmit.style.background = "#10B981";
      }
    }, 900);
  } catch (err) {
    console.error("[AutoCAB] Submit CR failed:", err);
    alert(`Lỗi đẩy CR vào hàng đợi: ${err.message}`);
    if (btnSubmit) {
      btnSubmit.disabled = false;
      btnSubmit.textContent = "🚀 Đẩy Vào Hàng Đợi Thẩm Định CAB (Send to Review Queue)";
    }
  }
}

function setupMopLinter() {
  const badMopSample = `# MOP Thay The SFP Tu Dia (Bản chưa rà soát)
Dieu kien dam bao:
1. Chuan bi dung cu: echo ready

Cac buoc thuc hien:
2. Disable port: portdisable <PORT_ID>
3. Sao luu cau hinh loi typography: tar –czvf “backup.tar.gz” /tmp/backup/*
4. Xoa du lieu rac: rm -rf /

Phuong an ung cuu:
5. Bat lai port khong khop: portenable 2/15
`;

  const cleanMopSample = `# MOP Thay the SFP Fabric A (Bản chuẩn hóa)
Dieu kien dam bao:
1. Kiem tra multipath tren server: multipath -ll
2. Kiem tra switch SAN: switchshow

Cac buoc thuc hien:
3. Disable port FC: portdisable 1/12

Phuong an ung cuu:
4. Enable lai port: portenable 1/12

Nghiem thu:
5. Kiem tra link online: portshow 1/12
6. Kiem tra multipath phuc hoi: multipath -ll
`;

  $("#btn-load-bad-mop")?.addEventListener("click", () => {
    $("#mop-raw-text").value = badMopSample;
  });

  $("#btn-load-clean-mop")?.addEventListener("click", () => {
    $("#mop-raw-text").value = cleanMopSample;
  });

  $("#btn-run-mop-lint")?.addEventListener("click", async () => {
    const text = $("#mop-raw-text").value.trim();
    if (!text) {
      setStatus("Vui lòng nhập hoặc chọn nội dung MOP để kiểm tra.", true);
      return;
    }
    setStatus("Đang kiểm tra cú pháp MOP qua 5 tầng guardrail…");
    try {
      const res = await api("/api/mop/lint", {
        method: "POST",
        body: JSON.stringify({ raw_text: text, title: "MOP Linter Test" }),
      });

      const resArea = $("#mop-lint-results");
      const summaryBox = $("#mop-summary-box");
      const sanitizedBox = $("#mop-sanitized-box");
      const sanitizedCode = $("#mop-sanitized-code");
      const findingsList = $("#mop-findings-list");

      resArea.hidden = false;
      const recClass = res.recommendation === "AUTO_APPROVAL_RECOMMENDED" ? "pass" : (res.recommendation === "REQUIRES_BO_REVIEW" ? "warn" : "fail");
      summaryBox.className = `mop-summary ${recClass}`;
      summaryBox.innerHTML = `Kết quả: <strong>${escapeHtml(res.recommendation)}</strong> (Lỗi: ${escapeHtml(res.error_count)} · Cảnh báo: ${escapeHtml(res.warning_count)})`;

      if (Object.keys(res.sanitized_commands || {}).length > 0) {
        sanitizedBox.hidden = false;
        sanitizedCode.textContent = Object.entries(res.sanitized_commands)
          .map(([step, cmd]) => `[Bước ${step}]: ${cmd}`)
          .join("\n");
      } else {
        sanitizedBox.hidden = true;
      }

      if (res.findings.length > 0) {
        findingsList.innerHTML = res.findings
          .map(
            (f) => `
          <div class="mop-finding-item ${f.severity.toLowerCase()}">
            <span class="mop-finding-cat">[${f.category}] ${f.severity}</span>
            <div class="mop-finding-msg">${f.message}</div>
            ${f.suggestion ? `<div class="mop-finding-sug">💡 Gợi ý: ${f.suggestion}</div>` : ""}
          </div>
        `,
          )
          .join("");
      } else {
        findingsList.innerHTML = `<div class="mop-finding-item" style="border-left: 3px solid #81c784; color: #81c784;">✓ MOP vượt qua toàn bộ 5 tầng kiểm tra an toàn. Không phát hiện lỗi chính tả, cú pháp hay lệnh nguy hại.</div>`;
      }
      setStatus("Kiểm tra MOP hoàn tất.");
    } catch (err) {
      setStatus(err.message, true);
    }
  });
}

async function loadMaster() {
  state.master = await api("/api/graph/master");
  state.masterPositions = null;
  renderGraph();
}

async function runAnalysis(crs, combined = false) {
  setStatus("Đang thực thi lan truyền xác định (BFS Multi-source)…");
  try {
    const path = combined ? "/api/impact/analyze-combined" : "/api/impact/analyze";
    const body = combined ? { crs } : crs[0];
    state.impact = await api(path, { method: "POST", body: JSON.stringify(body) });
    prepareImpactAnimation();
    if ($("#impact-mode")) $("#impact-mode").disabled = false;
    $("#analysis-id").textContent = `Mã phân tích ${state.impact.analysis_id.slice(0, 8)}`;
    const missing = state.impact.missing_inputs?.length ? ` Thiếu: ${state.impact.missing_inputs.join(", ")}.` : "";
    setStatus(`${state.impact.affected_entities.length} thực thể ảnh hưởng · ${state.impact.impact_state || "HEALTHY"} · ${state.impact.analysis_status || "COMPLETE"}.${missing}`);
    setMode("impact");
    showAnimationStep(0);
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) playAnimation();
  } catch (error) {
    setStatus(error.message, true);
  }
}

function setupControls() {
  $("#master-mode")?.addEventListener("click", () => setMode("master"));
  $("#impact-mode")?.addEventListener("click", () => setMode(state.blastRadius ? "blast" : "impact"));
  $("#reset-view")?.addEventListener("click", () => {
    state.blastRequest += 1;
    state.selectedCrId = null;
    state.blastRadius = null;
    document.querySelectorAll(".cr-card.selected").forEach((card) => card.classList.remove("selected"));
    pauseAnimation();
    state.impact = null;
    state.animation.steps = [];
    state.animation.pathEdges = [];
    state.animation.currentStep = -1;
    const impactBtn = $("#impact-mode");
    if (impactBtn) impactBtn.disabled = true;
    const analysisId = $("#analysis-id");
    if (analysisId) analysisId.textContent = "";
    setStatus("Đã xóa lớp phủ giả lập; đồ thị gốc giữ nguyên không bị thay đổi.");
    setMode("master");
  });
  $("#step-previous")?.addEventListener("click", () => {
    pauseAnimation();
    showAnimationStep(state.animation.currentStep - 1);
  });
  $("#step-next")?.addEventListener("click", () => {
    pauseAnimation();
    showAnimationStep(state.animation.currentStep + 1);
  });
  $("#animation-play")?.addEventListener("click", () => {
    if (state.animation.playing) pauseAnimation();
    else playAnimation();
    renderAnimationPanel();
  });
  $("#animation-finish")?.addEventListener("click", () => {
    pauseAnimation();
    showAnimationStep(state.animation.steps.length - 1);
    setStatus(`Hoàn tất lan truyền: ${state.impact?.affected_entities?.length || 0} thực thể bị ảnh hưởng.`);
  });
  $("#animation-speed")?.addEventListener("change", (event) => {
    state.animation.speed = Number(event.target.value);
    if (state.animation.playing) scheduleAnimationStep();
  });
  $("#seed-graph")?.addEventListener("click", async () => {
    setStatus("Đang nạp dữ liệu đồ thị chuẩn hóa…");
    try {
      const result = await api("/api/graph/seed", { method: "POST" });
      await loadMaster();
      state.crs = await api("/api/cr").catch(() => state.crs);
      state.reviewQueue = await api("/api/review-queue").catch(() => null);
      renderKpiBar(state.reviewQueue);
      renderQueueCards(state.reviewQueue);
      renderConflictGroups(state.reviewQueue);
      setStatus(result.messages ? result.messages.at(-1) : "Nạp đồ thị thành công.");
    } catch (error) {
      setStatus(error.message, true);
    }
  });
}

async function checkHealth() {
  console.log("[AutoCAB] Checking service health...");
  const healthEl = $("#health");

  try {
    const health = await api("/api/health");
    if (healthEl) {
      const graphStatus = health.neo4j || health.graph || (health.graph_available ? "connected" : "offline");
      healthEl.innerHTML = `<span class="health-dot" aria-hidden="true"></span>API online · Neo4j ${escapeHtml(graphStatus)}`;
      healthEl.classList.add("online");
    }
  } catch (error) {
    console.error("[AutoCAB] Health check failed:", error);
    if (healthEl) {
      healthEl.innerHTML = `<span class="health-dot" aria-hidden="true"></span>Dịch vụ gián đoạn`;
      healthEl.classList.remove("online");
    }
    setStatus(`Không thể kết nối API Health: ${error.message}`, true);
  }
}

function setupHyperscaleLab() {
  const btnContingency = $("#btn-run-contingency");
  const contingencyBox = $("#contingency-result-box");
  if (btnContingency && contingencyBox) {
    btnContingency.addEventListener("click", async () => {
      btnContingency.disabled = true;
      btnContingency.textContent = "Đang mô phỏng N-1...";
      try {
        const payload = {
          cr: {
            id: "CR-HYPER-SFP-01",
            action: "DISABLE",
            target_type: "STORAGE_PORT",
            target_id: "storage-port:oceanstor-ctl-a-fc0",
            start_time: new Date().toISOString(),
            end_time: new Date(Date.now() + 1800000).toISOString(),
            requested_by: "sre.core@viettel.vn",
            owner_team: "SRE-Core",
            reason: "Bảo dưỡng cổng quang Fabric A",
            rollback_plan: "portenable 1/12",
            parameters: { fabric: "A" }
          }
        };
        const data = await api("/api/impact/contingency-analysis", {
          method: "POST",
          body: JSON.stringify(payload)
        });
        const verdictBadge = data.is_n_minus_one_safe 
          ? `<span class="tag-pill green">${escapeHtml(data.fragility_verdict)}</span>`
          : `<span class="tag-pill red">🚨 ${escapeHtml(data.fragility_verdict)}</span>`;
        
        let scenHtml = (data.vulnerable_scenarios || []).map(s => `
          <div class="mop-finding-item error" style="margin-top:8px;">
            <strong>${escapeHtml(s.description)}</strong>
            <p style="margin:4px 0;">${escapeHtml(s.fragility_details)}</p>
          </div>
        `).join("");

        let mitigHtml = (data.mitigation_advice || []).map(m => `<li>${escapeHtml(m)}</li>`).join("");

        contingencyBox.innerHTML = `
          <div style="margin-bottom:8px;"><strong>Kết luận N-1:</strong> ${verdictBadge} (Đã thử nghiệm ${escapeHtml(data.total_scenarios_evaluated)} kịch bản sự cố kép)</div>
          ${scenHtml}
          <div style="margin-top:8px;"><strong>Khuyến nghị SRE:</strong><ul>${mitigHtml}</ul></div>
        `;
        contingencyBox.hidden = false;
      } catch (err) {
        contingencyBox.innerHTML = `<p class="danger">Lỗi: ${escapeHtml(err.message)}</p>`;
        contingencyBox.hidden = false;
      } finally {
        btnContingency.disabled = false;
        btnContingency.textContent = "Chạy Phân Tích N-1 Contingency";
      }
    });
  }

  const btnPass = $("#btn-telemetry-pass");
  const btnFail = $("#btn-telemetry-fail");
  const telemBox = $("#telemetry-result-box");

  const runTelem = async (rxPower, crcDelta, label) => {
    if (!telemBox) return;
    telemBox.innerHTML = "Đang kiểm tra chốt chặn telemetry...";
    telemBox.hidden = false;
    try {
      const payload = {
        cr_id: "CR-HYPER-TELEM",
        target_id: "storage-port:oceanstor-ctl-a-fc0",
        redundant_port_id: "storage-port:oceanstor-ctl-b-fc0",
        telemetry: [{
          port_id: "storage-port:oceanstor-ctl-b-fc0",
          rx_power_dbm: rxPower,
          tx_power_dbm: -2.4,
          temperature_celsius: 42.0,
          crc_errors_delta: crcDelta,
          link_state: "UP"
        }]
      };
      const data = await api("/api/impact/preflight-check", {
        method: "POST",
        body: JSON.stringify(payload)
      });
      const badge = data.gate_passed 
        ? `<span class="tag-pill green">✅ CHO PHÉP THI CÔNG</span>`
        : `<span class="tag-pill red">⛔ CHẶN LỆNH: BẢO VỆ MẠNG</span>`;
      
      const reasons = (data.reasons || []).map(r => `<li>${escapeHtml(r)}</li>`).join("");
      telemBox.innerHTML = `
        <div style="margin-bottom:8px;">Kết quả Pre-flight: ${badge}</div>
        <ul>${reasons}</ul>
      `;
    } catch (err) {
      telemBox.innerHTML = `<p class="danger">Lỗi: ${escapeHtml(err.message)}</p>`;
    }
  };

  if (btnPass) btnPass.addEventListener("click", () => runTelem(-7.8, 0, "Chuẩn"));
  if (btnFail) btnFail.addEventListener("click", () => runTelem(-18.5, 12, "Suy hao"));

  const btnWebhook = $("#btn-trigger-netbox-webhook");
  const syncBox = $("#netbox-sync-result-box");
  if (btnWebhook && syncBox) {
    btnWebhook.addEventListener("click", async () => {
      btnWebhook.disabled = true;
      try {
        const payload = {
          event: "updated",
          model: "virtualmachine",
          data: {
            id: 101,
            name: "payment-vm-01",
            host: { name: "compute-22" },
            cluster: { name: "payment-cluster" }
          }
        };
        const data = await api("/api/webhooks/netbox", {
          method: "POST",
          body: JSON.stringify(payload)
        });
        syncBox.innerHTML = `
          <div style="margin-bottom:6px;"><strong>Trạng thái:</strong> <span class="tag-pill green">ĐÃ ĐỒNG BỘ &lt; 0.1s</span></div>
          <p style="margin:4px 0; font-size:13px;">${escapeHtml(data.details)}</p>
        `;
        syncBox.hidden = false;
        await loadMaster();
      } catch (err) {
        syncBox.innerHTML = `<p class="danger">Lỗi webhook: ${escapeHtml(err.message)}</p>`;
        syncBox.hidden = false;
      } finally {
        btnWebhook.disabled = false;
      }
    });
  }

  const inputRag = $("#input-graphrag");
  const btnSubmitRag = $("#btn-submit-graphrag");
  const ragBox = $("#graphrag-result-box");
  const btnPreset1 = $("#btn-rag-preset-1");
  const btnPreset2 = $("#btn-rag-preset-2");

  const runGraphRag = async (question) => {
    if (!question || !ragBox) return;
    ragBox.hidden = false;
    ragBox.innerHTML = "Đang truy vấn GraphRAG trên đồ thị Neo4j & tổng hợp câu trả lời...";
    if (btnSubmitRag) btnSubmitRag.disabled = true;
    try {
      const data = await api("/api/graphrag/query", {
        method: "POST",
        body: JSON.stringify({ question })
      });
      const triplesHtml = (data.evidence_triples || []).slice(0, 5).map(t => `<li style="font-family:monospace; font-size:10px;">${escapeHtml(t)}</li>`).join("");
      ragBox.innerHTML = `
        <div style="margin-bottom:8px; white-space:pre-wrap; line-height:1.5;">${escapeHtml(data.answer_vi)}</div>
        ${triplesHtml ? `<div style="margin-top:8px; border-top:1px dashed #334b6e; padding-top:6px;"><strong>Bằng chứng Đồ thị (Evidence Triples):</strong><ul>${triplesHtml}</ul></div>` : ""}
      `;
    } catch (err) {
      ragBox.innerHTML = `<p class="danger">Lỗi truy vấn GraphRAG: ${escapeHtml(err.message)}</p>`;
    } finally {
      if (btnSubmitRag) btnSubmitRag.disabled = false;
    }
  };

  if (btnSubmitRag && inputRag) {
    btnSubmitRag.addEventListener("click", () => runGraphRag(inputRag.value.trim()));
    inputRag.addEventListener("keydown", (e) => {
      if (e.key === "Enter") runGraphRag(inputRag.value.trim());
    });
  }

  if (btnPreset1 && inputRag) {
    btnPreset1.addEventListener("click", () => {
      inputRag.value = "Nếu duyệt CR-001 và CR-002 cùng lúc lúc 01:15 thì chuyện gì sẽ xảy ra?";
      runGraphRag(inputRag.value);
    });
  }

  if (btnPreset2 && inputRag) {
    btnPreset2.addEventListener("click", () => {
      inputRag.value = "Thay SFP cổng quang tủ đĩa Fabric A có an toàn không?";
      runGraphRag(inputRag.value);
    });
  }
}

function setupOcsChecklist() {
  const btnPresetTh1Pass = $("#btn-ocs-preset-th1-pass");
  const btnPresetTh1Fail = $("#btn-ocs-preset-th1-fail");
  const btnPresetTh2Mig = $("#btn-ocs-preset-th2-mig");
  const btnScenarioTh1 = $("#btn-scenario-th1");
  const btnScenarioTh2 = $("#btn-scenario-th2");
  const panelTh1 = $("#ocs-scenario-th1-panel");
  const panelTh2 = $("#ocs-scenario-th2-panel");
  const btnRunEval = $("#btn-run-ocs-eval");
  const resultBox = $("#ocs-evaluation-result");
  const btnCopyMinutes = $("#btn-copy-ocs-minutes");

  let currentScenario = "TH1_RATING_CONFIG";

  function setScenario(sc) {
    currentScenario = sc;
    if (sc === "TH1_RATING_CONFIG") {
      btnScenarioTh1?.classList.add("active");
      btnScenarioTh2?.classList.remove("active");
      if (panelTh1) panelTh1.style.display = "flex";
      if (panelTh2) panelTh2.style.display = "none";
    } else {
      btnScenarioTh2?.classList.add("active");
      btnScenarioTh1?.classList.remove("active");
      if (panelTh2) panelTh2.style.display = "flex";
      if (panelTh1) panelTh1.style.display = "none";
    }
  }

  if (btnScenarioTh1) btnScenarioTh1.addEventListener("click", () => setScenario("TH1_RATING_CONFIG"));
  if (btnScenarioTh2) btnScenarioTh2.addEventListener("click", () => setScenario("TH2_TRAFFIC_MIGRATION"));

  function updateTimelineIndicator() {
    const t1Val = $("#ocs-t1")?.value;
    const t2Val = $("#ocs-t2")?.value;
    const t3Val = $("#ocs-t3")?.value;
    if (!t1Val || !t2Val || !t3Val) return;
    const t1 = new Date(t1Val);
    const t2 = new Date(t2Val);
    const t3 = new Date(t3Val);
    const winMin = Math.round((t3 - t1) / 60000);
    const execMin = Math.round((t2 - t1) / 60000);
    const rbMin = Math.round((t3 - t2) / 60000);

    const spanWin = $("#ocs-span-window");
    const spanExec = $("#ocs-span-exec");
    const spanRb = $("#ocs-span-rollback");

    if (spanWin) spanWin.textContent = `Cửa sổ: ${winMin}p`;
    if (spanExec) spanExec.textContent = `Thực thi: ${execMin}p`;
    if (spanRb) {
      spanRb.textContent = `Rollback: ${rbMin}p ${rbMin >= 10 ? '(>= 10p)' : '(< 10p Nguy hiểm!)'}`;
      spanRb.style.color = rbMin >= 10 ? "#81c784" : "#ef5350";
    }
  }

  ["#ocs-t0", "#ocs-t1", "#ocs-t2", "#ocs-t3"].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener("change", updateTimelineIndicator);
  });

  async function applyPreset(key) {
    try {
      const presets = await api("/api/cab/ocs/presets");
      const p = presets[key];
      if (!p) return;

      if ($("#ocs-cr-id")) $("#ocs-cr-id").value = p.cr_id || "";
      if ($("#ocs-title")) $("#ocs-title").value = p.title || "";
      if (p.time_window) {
        if ($("#ocs-t0")) $("#ocs-t0").value = p.time_window.t0_schedulable?.slice(0, 16) || "2026-09-10T00:30";
        if ($("#ocs-t1")) $("#ocs-t1").value = p.time_window.t1_execution_start?.slice(0, 16) || "2026-09-10T01:00";
        if ($("#ocs-t2")) $("#ocs-t2").value = p.time_window.t2_post_check_done?.slice(0, 16) || "2026-09-10T01:40";
        if ($("#ocs-t3")) $("#ocs-t3").value = p.time_window.t3_work_end?.slice(0, 16) || "2026-09-10T02:00";
        updateTimelineIndicator();
      }

      setScenario(p.scenario);

      if (p.scenario === "TH1_RATING_CONFIG" && p.rating_checklist) {
        const rc = p.rating_checklist;
        if ($("#ocs-th1-affects-other")) $("#ocs-th1-affects-other").checked = !!rc.affects_other_packages;
        if ($("#ocs-th1-shared-objs")) $("#ocs-th1-shared-objs").value = (rc.shared_objects || []).join(", ");
        if ($("#ocs-th1-logic-req")) $("#ocs-th1-logic-req").checked = !!rc.logic_meets_requirement;
        if ($("#ocs-th1-biz-notified")) $("#ocs-th1-biz-notified").checked = !!rc.business_test_notified;
        if ($("#ocs-th1-guideline")) $("#ocs-th1-guideline").checked = !!rc.followed_guideline;
        if ($("#ocs-th1-rollback-ready")) $("#ocs-th1-rollback-ready").checked = !!rc.rollback_ready_under_10min;
        if ($("#ocs-th1-rollback-min")) $("#ocs-th1-rollback-min").value = rc.rollback_duration_minutes ?? 8;
      } else if (p.scenario === "TH2_TRAFFIC_MIGRATION" && p.migration_checklist) {
        const mc = p.migration_checklist;
        if ($("#ocs-th2-has-rollback")) $("#ocs-th2-has-rollback").checked = !!mc.has_rollback_plan;
        if ($("#ocs-th2-is-piloted")) $("#ocs-th2-is-piloted").checked = !!mc.is_piloted;
        if ($("#ocs-th2-tested-testbed")) $("#ocs-th2-tested-testbed").checked = !!mc.tested_on_testbed;
        if ($("#ocs-th2-testbed-url")) $("#ocs-th2-testbed-url").value = mc.testbed_report_url || "";
        if ($("#ocs-th2-has-runbook")) $("#ocs-th2-has-runbook").checked = !!mc.has_cross_system_runbook;
        if ($("#ocs-th2-runbook-crs")) $("#ocs-th2-runbook-crs").value = (mc.cross_system_cr_ids || []).join(", ");
        if ($("#ocs-th2-impact-prevented")) $("#ocs-th2-impact-prevented").checked = !!mc.service_impact_prevented;
        if ($("#ocs-th2-lead-approved")) $("#ocs-th2-lead-approved").checked = !!mc.room_lead_cab_approved;
      }

      if (p.quality_checklist) {
        const qe = p.quality_checklist;
        if ($("#ocs-q-error-code")) $("#ocs-q-error-code").checked = !!qe.has_error_code_baseline;
        if ($("#ocs-q-error-baseline")) $("#ocs-q-error-baseline").value = qe.diameter_baseline_error_rate ?? 0.08;
        if ($("#ocs-q-service-impact")) $("#ocs-q-service-impact").checked = !!qe.service_impact_identified;
        if ($("#ocs-q-impact-detail")) $("#ocs-q-impact-detail").value = qe.service_impact_detail || "";
        if ($("#ocs-q-sizing-affected")) $("#ocs-q-sizing-affected").checked = !!qe.sizing_capacity_affected;
        if ($("#ocs-q-sizing-proven")) $("#ocs-q-sizing-proven").checked = !!qe.sizing_proven_by_test;
        if ($("#ocs-q-sizing-summary")) $("#ocs-q-sizing-summary").value = qe.sizing_evidence_summary || "";
        if ($("#ocs-q-kpi-monitoring")) $("#ocs-q-kpi-monitoring").checked = !!qe.ops_kpi_monitoring_assured;
        if ($("#ocs-q-testcase-coverage")) $("#ocs-q-testcase-coverage").value = qe.test_scenario_coverage || "DAM_BAO";
      }

      evaluateOcsChecklist();
    } catch (err) {
      console.error("[AutoCAB] Load OCS preset failed:", err);
    }
  }

  if (btnPresetTh1Pass) btnPresetTh1Pass.addEventListener("click", () => applyPreset("th1_pass"));
  if (btnPresetTh1Fail) btnPresetTh1Fail.addEventListener("click", () => applyPreset("th1_violation"));
  if (btnPresetTh2Mig) btnPresetTh2Mig.addEventListener("click", () => applyPreset("th2_migration"));

  async function evaluateOcsChecklist() {
    const crId = $("#ocs-cr-id")?.value.trim() || "CR-OCS-TEMP";
    const title = $("#ocs-title")?.value.trim() || "Tác động OCS";
    const t0 = new Date($("#ocs-t0")?.value || Date.now()).toISOString();
    const t1 = new Date($("#ocs-t1")?.value || Date.now()).toISOString();
    const t2 = new Date($("#ocs-t2")?.value || Date.now()).toISOString();
    const t3 = new Date($("#ocs-t3")?.value || Date.now()).toISOString();

    const sharedObjsRaw = $("#ocs-th1-shared-objs")?.value.trim() || "";
    const sharedObjs = sharedObjsRaw ? sharedObjsRaw.split(",").map((s) => s.trim()).filter(Boolean) : [];

    const runbookCrsRaw = $("#ocs-th2-runbook-crs")?.value.trim() || "";
    const runbookCrs = runbookCrsRaw ? runbookCrsRaw.split(",").map((s) => s.trim()).filter(Boolean) : [];

    const payload = {
      cr_id: crId,
      title: title,
      subsystem: "6.1. OCS triển khai mới",
      scenario: currentScenario,
      time_window: {
        t0_schedulable: t0,
        t1_execution_start: t1,
        t2_post_check_done: t2,
        t3_work_end: t3,
      },
      quality_checklist: {
        has_error_code_baseline: $("#ocs-q-error-code")?.checked ?? true,
        diameter_baseline_error_rate: parseFloat($("#ocs-q-error-baseline")?.value) || 0.0,
        service_impact_identified: $("#ocs-q-service-impact")?.checked ?? false,
        service_impact_detail: $("#ocs-q-impact-detail")?.value.trim() || null,
        sizing_capacity_affected: $("#ocs-q-sizing-affected")?.checked ?? false,
        sizing_proven_by_test: $("#ocs-q-sizing-proven")?.checked ?? true,
        sizing_evidence_summary: $("#ocs-q-sizing-summary")?.value.trim() || null,
        ops_kpi_monitoring_assured: $("#ocs-q-kpi-monitoring")?.checked ?? true,
        test_scenario_coverage: $("#ocs-q-testcase-coverage")?.value || "DAM_BAO",
      },
    };

    if (currentScenario === "TH1_RATING_CONFIG") {
      payload.rating_checklist = {
        affects_other_packages: $("#ocs-th1-affects-other")?.checked ?? false,
        shared_objects: sharedObjs,
        logic_meets_requirement: $("#ocs-th1-logic-req")?.checked ?? true,
        business_test_notified: $("#ocs-th1-biz-notified")?.checked ?? true,
        followed_guideline: $("#ocs-th1-guideline")?.checked ?? true,
        rollback_ready_under_10min: $("#ocs-th1-rollback-ready")?.checked ?? true,
        rollback_duration_minutes: parseInt($("#ocs-th1-rollback-min")?.value, 10) || 8,
      };
    } else {
      payload.migration_checklist = {
        has_rollback_plan: $("#ocs-th2-has-rollback")?.checked ?? true,
        is_piloted: $("#ocs-th2-is-piloted")?.checked ?? true,
        tested_on_testbed: $("#ocs-th2-tested-testbed")?.checked ?? true,
        testbed_report_url: $("#ocs-th2-testbed-url")?.value.trim() || null,
        has_cross_system_runbook: $("#ocs-th2-has-runbook")?.checked ?? true,
        cross_system_cr_ids: runbookCrs,
        service_impact_prevented: $("#ocs-th2-impact-prevented")?.checked ?? true,
        room_lead_cab_approved: $("#ocs-th2-lead-approved")?.checked ?? false,
      };
    }

    try {
      if (btnRunEval) {
        btnRunEval.disabled = true;
        btnRunEval.textContent = "⏳ Đang thẩm định đối soát CAB...";
      }

      const res = await api("/api/cab/ocs/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      renderOcsResult(res);
    } catch (err) {
      alert("Lỗi thẩm định OCS: " + err.message);
    } finally {
      if (btnRunEval) {
        btnRunEval.disabled = false;
        btnRunEval.textContent = "🔍 ĐÁNH GIÁ CHECKLIST CAB OCS (TỰ ĐỘNG)";
      }
    }
  }

  function renderOcsResult(res) {
    if (!resultBox) return;
    resultBox.hidden = false;

    const badge = $("#ocs-result-badge");
    if (badge) {
      badge.className = "ocs-badge-status";
      if (res.conclusion === "APPROVED") {
        badge.classList.add("approved");
        badge.textContent = `✅ ${res.conclusion_label}`;
      } else if (res.conclusion === "REQUIRES_ROOM_LEAD_APPROVAL") {
        badge.classList.add("lead-approval");
        badge.textContent = `⚠️ ${res.conclusion_label}`;
      } else {
        badge.classList.add("rejected");
        badge.textContent = `❌ ${res.conclusion_label}`;
      }
    }

    const summaryEl = $("#ocs-result-summary");
    if (summaryEl) {
      summaryEl.textContent = `${res.summary_reason} (Cửa sổ: ${res.delta_window_minutes}p, Thực thi: ${res.delta_exec_minutes}p, Rollback: ${res.delta_rollback_minutes}p)`;
    }

    const tbody = $("#ocs-findings-tbody");
    if (tbody) {
      tbody.innerHTML = (res.audit_findings || [])
        .map((f) => {
          let tagClass = "pass";
          let icon = "✅";
          if (f.status === "FAIL") {
            tagClass = "fail";
            icon = "❌";
          } else if (f.status === "WARNING") {
            tagClass = "warning";
            icon = "⚠️";
          }
          return `
            <tr>
              <td><strong>${escapeHtml(f.item)}</strong></td>
              <td><span class="ocs-audit-tag ${tagClass}">${icon} ${f.status}</span></td>
              <td>
                <div>${escapeHtml(f.message)}</div>
                ${f.evidence ? `<div style="color:#90a4ae; font-size:9px; margin-top:2px;">Minh chứng: ${escapeHtml(f.evidence)}</div>` : ""}
              </td>
            </tr>
          `;
        })
        .join("");
    }

    const minutesEl = $("#ocs-minutes-text");
    if (minutesEl) {
      minutesEl.textContent = res.cab_minutes_text || "";
    }

    resultBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  if (btnRunEval) btnRunEval.addEventListener("click", evaluateOcsChecklist);

  if (btnCopyMinutes) {
    btnCopyMinutes.addEventListener("click", () => {
      const text = $("#ocs-minutes-text")?.textContent || "";
      if (text) {
        navigator.clipboard.writeText(text).then(() => {
          btnCopyMinutes.textContent = "✅ Đã chép!";
          setTimeout(() => { btnCopyMinutes.textContent = "📋 Sao chép biên bản"; }, 2000);
        });
      }
    });
  }
}

async function initialize() {
  console.log("[AutoCAB] Initializing app...");
  const cyContainer = $("#cy");
  if (!cyContainer) {
    console.error("[AutoCAB] #cy container not found");
    return;
  }

  // Kiểm tra trạng thái dịch vụ và kết nối Neo4j
  checkHealth();

  try {
    setupControls();
    setupTabs();
    setupIngestionTab();
    setupMopLinter();
    setupHyperscaleLab();
    setupOcsChecklist();
  } catch (e) {
    console.warn("[AutoCAB] UI control binding warning:", e);
  }

  try {
    const [crs, master, reviewQueue, processedPackages] = await Promise.all([
      api("/api/cr").catch((err) => { console.warn("Load /api/cr failed", err); return []; }),
      api("/api/graph/master").catch((err) => { console.warn("Load /api/graph/master failed", err); return { nodes: [], relationships: [] }; }),
      api("/api/review-queue").catch((err) => { console.warn("Load /api/review-queue failed", err); return null; }),
      api("/api/v1/cr-packages").catch((err) => { console.warn("Load /api/v1/cr-packages failed", err); return []; }),
    ]);

    state.crs = crs || [];
    state.master = master || { nodes: [], relationships: [] };
    state.reviewQueue = reviewQueue;
    state.processedPackages = processedPackages || [];

    renderKpiBar(state.reviewQueue);
    renderQueueCards(state.reviewQueue);
    renderConflictGroups(state.reviewQueue);
    renderGraph();

    const nodeCount = state.master.nodes?.length || 0;
    const relCount = state.master.relationships?.length || 0;
    setStatus(nodeCount ? `Đã nạp Master Graph (${nodeCount} nút, ${relCount} liên kết) & Hàng đợi BO.` : "Đồ thị trống. Nhấn Nạp Lại Dữ Liệu.");
  } catch (error) {
    console.error("[AutoCAB] Data loading error:", error);
    setStatus(`Lỗi nạp dữ liệu: ${error.message}`, true);
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initialize);
} else {
  initialize();
}
