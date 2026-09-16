const state = {
  master: { nodes: [], relationships: [] },
  crs: [],
  capabilities: [],
  impact: null,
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

const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `${response.status} ${response.statusText}`);
  }
  return response.json();
}

function setStatus(message, error = false) {
  const target = $("#status");
  target.textContent = message;
  target.classList.toggle("error", error);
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

function renderGraph() {
  const container = $("#cy");
  if (!container) return;
  if (typeof cytoscape === "undefined") {
    console.error("[AutoCAB] Cytoscape library not loaded");
    setStatus("Lỗi: Thư viện đồ thị Cytoscape chưa sẵn sàng.", true);
    return;
  }

  const elements = cyElements();
  if (state.cy) {
    try { state.cy.destroy(); } catch (e) { console.warn(e); }
  }

  try {
    state.cy = cytoscape({
      container,
      elements,
    style: [
      {
        selector: "node",
        style: {
          "background-color": "data(color)",
          label: "data(label)",
          color: "#0f172a",
          "font-size": 11,
          "font-weight": "600",
          "text-valign": "bottom",
          "text-margin-y": 8,
          width: 38,
          height: 38,
          "border-width": 2,
          "border-color": "#ffffff",
          "text-outline-color": "#ffffff",
          "text-outline-width": 3,
        },
      },
      {
        selector: 'node[impact = "UNAVAILABLE"]',
        style: { "background-color": "#ef5350", "border-color": "#ffffff", width: 48, height: 48 },
      },
      {
        selector: 'node[impact = "DEGRADED"]',
        style: { "background-color": "#f6ad3c", "border-color": "#ffffff", width: 46, height: 46 },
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
      name: state.mode === "impact" ? "breadthfirst" : "cose",
      directed: true,
      padding: 34,
      animate: false,
      spacingFactor: 1.25,
    },
    minZoom: 0.3,
    maxZoom: 2.4,
  });
    state.cy.on("tap", "node", (event) => showDetails(event.target.data()));
    if (state.mode === "impact" && state.animation.currentStep >= 0) {
      focusAnimationStep(false);
    }
    setTimeout(() => {
      if (state.cy) {
        state.cy.resize();
        state.cy.fit(undefined, 30);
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
      ([key]) => !["label", "color", "path", "evidence", "reason", "finalImpact", "impactStep"].includes(key),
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
  if (mode === "impact" && !state.impact) return;
  if (mode === "master") pauseAnimation();
  state.mode = mode;
  $("#master-mode").classList.toggle("active", mode === "master");
  $("#impact-mode").classList.toggle("active", mode === "impact");
  $("#graph-title").textContent = mode === "master" ? "Master Knowledge Graph" : "Calculated Impact Graph";
  $("#mode-label").textContent = mode === "master" ? "Source-of-truth topology" : "Ephemeral simulation overlay";
  const showAnimation = mode === "impact" && state.animation.steps.length > 0;
  $("#animation-panel").hidden = !showAnimation;
  $(".graph-shell").classList.toggle("animation-visible", showAnimation);
  renderGraph();
  if (showAnimation) renderAnimationPanel();
}

function renderKpiBar(queue) {
  if (!queue) return;
  $("#kpi-total").textContent = queue.total_count;
  $("#kpi-green").textContent = queue.green_count;
  $("#kpi-yellow").textContent = queue.yellow_count;
  $("#kpi-red").textContent = queue.red_count;
  $("#conflict-count-pill").textContent = queue.conflict_groups.length;
}

function renderQueueCards(queue, filter = "REVIEW") {
  const container = $("#queue-cards-container");
  if (!container || !queue) return;

  let items = queue.items || [];
  if (filter === "REVIEW") {
    items = items.filter((it) => it.triage_status === "RED" || it.triage_status === "YELLOW");
  } else if (filter === "GREEN") {
    items = items.filter((it) => it.triage_status === "GREEN");
  }

  if (!items.length) {
    container.innerHTML = `<p class="loading-text">Không có CR nào trong bộ lọc này.</p>`;
    return;
  }

  container.innerHTML = items
    .map((it) => {
      const statusClass = `status-${it.triage_status.toLowerCase()}`;
      const pillClass = it.triage_status.toLowerCase();
      const mopPillClass = it.mop_status === "PASS" ? "green" : (it.mop_status === "WARNING" ? "yellow" : "red");
      const timeStr = it.start_time ? `${new Date(it.start_time).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})} - ${new Date(it.end_time).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}` : "00:00 - 06:00";

      return `
        <div class="cr-card ${statusClass}">
          <div class="cr-card-header">
            <span class="cr-id-badge">${it.cr_id}</span>
            <span class="tag-pill ${pillClass}">${it.triage_status}</span>
          </div>
          <div class="cr-card-action">${it.action} ${it.target_id.replace(/^[^:]+:/, '')}</div>
          <div class="cr-card-meta">
            <span>🕒 ${timeStr}</span>
            <span class="tag-pill ${mopPillClass}">MOP: ${it.mop_status}</span>
          </div>
          <div class="cr-card-meta">
            <span>Đơn lẻ: <strong>${it.single_impact}</strong></span>
            <span>Ưu tiên: ${it.priority}</span>
          </div>
          <div class="cr-card-footer">
            <button type="button" class="btn-card-action" data-cr-id="${it.cr_id}">🔍 Phân tích lan truyền</button>
          </div>
        </div>
      `;
    })
    .join("");

  container.querySelectorAll(".btn-card-action").forEach((btn) => {
    btn.addEventListener("click", () => {
      const crId = btn.dataset.crId;
      const targetCr = state.crs.find((c) => c.id === crId);
      if (targetCr) runAnalysis([targetCr], false);
      else setStatus(`Không tìm thấy dữ liệu CR ${crId}`, true);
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
      const crTags = g.cr_ids.map((id) => `<span class="conflict-cr-tag">${id}</span>`).join(" ");
      const singleList = Object.entries(g.single_states)
        .map(([id, st]) => `<span>${id}: <b>${st}</b></span>`)
        .join(" · ");
      const reasons = g.conflict_reasons.map((r) => `<li>${r}</li>`).join("");

      return `
        <div class="conflict-card" data-group-id="${g.group_id}">
          <div class="conflict-card-header">
            <span class="conflict-title">⚠️ ${g.title}</span>
            <span class="tag-pill red">${g.risk_level}</span>
          </div>
          <div class="conflict-cr-tags">${crTags}</div>
          <div class="conflict-diff">
            <div class="conflict-diff-row">
              <span>Tác động đơn lẻ:</span>
              <span>${singleList}</span>
            </div>
            <div class="conflict-diff-row">
              <span>Tác động gộp đồng thời:</span>
              <strong class="danger">🚨 ${g.combined_state} (Outage)</strong>
            </div>
          </div>
          <ul class="conflict-reasons">${reasons}</ul>
          <div id="stagger-box-${g.group_id}" class="stagger-schedule-box" hidden></div>
          <div class="cr-card-footer">
            <button type="button" class="btn-card-action btn-view-combined" data-group-id="${g.group_id}">🎬 Xem lan truyền gộp</button>
            <button type="button" class="btn-card-action btn-toggle-stagger" data-group-id="${g.group_id}">⚡ Tự động giãn lịch 15p</button>
          </div>
        </div>
      `;
    })
    .join("");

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
            const start = new Date(s.start_time).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
            const end = new Date(s.end_time).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
            return `• <strong>${cid}</strong>: ${start} → ${end} (đệm hồi phục +${s.buffer_minutes}p)`;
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
    { btn: $("#tab-btn-queue"), pane: $("#tab-pane-queue") },
    { btn: $("#tab-btn-conflicts"), pane: $("#tab-pane-conflicts") },
    { btn: $("#tab-btn-mop"), pane: $("#tab-pane-mop") },
    { btn: $("#tab-btn-hyperscale"), pane: $("#tab-pane-hyperscale") },
    { btn: $("#tab-btn-ocs"), pane: $("#tab-pane-ocs") },
  ];

  tabs.forEach(({ btn, pane }) => {
    if (!btn || !pane) return;
    btn.addEventListener("click", () => {
      tabs.forEach((t) => {
        t.btn.classList.remove("active");
        t.btn.setAttribute("aria-selected", "false");
        t.pane.classList.remove("active");
        t.pane.hidden = true;
      });
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      pane.classList.add("active");
      pane.hidden = false;
    });
  });

  const filterSelect = $("#queue-filter");
  if (filterSelect) {
    filterSelect.addEventListener("change", (e) => {
      renderQueueCards(state.reviewQueue, e.target.value);
    });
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
      summaryBox.innerHTML = `Kết quả: <strong>${res.recommendation}</strong> (Lỗi: ${res.error_count} · Cảnh báo: ${res.warning_count})`;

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
  renderGraph();
}

async function runAnalysis(crs, combined = false) {
  setStatus("Đang thực thi lan truyền xác định (BFS Multi-source)…");
  try {
    const path = combined ? "/api/impact/analyze-combined" : "/api/impact/analyze";
    const body = combined ? { crs } : crs[0];
    state.impact = await api(path, { method: "POST", body: JSON.stringify(body) });
    prepareImpactAnimation();
    $("#impact-mode").disabled = false;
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
  $("#impact-mode")?.addEventListener("click", () => setMode("impact"));
  $("#reset-view")?.addEventListener("click", () => {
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
      state.reviewQueue = await api("/api/review-queue").catch(() => null);
      renderKpiBar(state.reviewQueue);
      renderQueueCards(state.reviewQueue, "REVIEW");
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
      healthEl.textContent = `API online · Neo4j ${health.neo4j}`;
      healthEl.classList.add("online");
    }
  } catch (error) {
    console.error("[AutoCAB] Health check failed:", error);
    if (healthEl) {
      healthEl.textContent = "Dịch vụ gián đoạn";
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
        const res = await fetch("/api/impact/contingency-analysis", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        const verdictBadge = data.is_n_minus_one_safe 
          ? `<span class="tag-pill green">${data.fragility_verdict}</span>`
          : `<span class="tag-pill red">🚨 ${data.fragility_verdict}</span>`;
        
        let scenHtml = (data.vulnerable_scenarios || []).map(s => `
          <div class="mop-finding-item error" style="margin-top:8px;">
            <strong>${s.description}</strong>
            <p style="margin:4px 0;">${s.fragility_details}</p>
          </div>
        `).join("");

        let mitigHtml = (data.mitigation_advice || []).map(m => `<li>${m}</li>`).join("");

        contingencyBox.innerHTML = `
          <div style="margin-bottom:8px;"><strong>Kết luận N-1:</strong> ${verdictBadge} (Đã thử nghiệm ${data.total_scenarios_evaluated} kịch bản sự cố kép)</div>
          ${scenHtml}
          <div style="margin-top:8px;"><strong>Khuyến nghị SRE:</strong><ul>${mitigHtml}</ul></div>
        `;
        contingencyBox.hidden = false;
      } catch (err) {
        contingencyBox.innerHTML = `<p class="danger">Lỗi: ${err.message}</p>`;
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
      const res = await fetch("/api/impact/preflight-check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      const badge = data.gate_passed 
        ? `<span class="tag-pill green">✅ CHO PHÉP THI CÔNG</span>`
        : `<span class="tag-pill red">⛔ CHẶN LỆNH: BẢO VỆ MẠNG</span>`;
      
      const reasons = (data.reasons || []).map(r => `<li>${r}</li>`).join("");
      telemBox.innerHTML = `
        <div style="margin-bottom:8px;">Kết quả Pre-flight: ${badge}</div>
        <ul>${reasons}</ul>
      `;
    } catch (err) {
      telemBox.innerHTML = `<p class="danger">Lỗi: ${err.message}</p>`;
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
        const res = await fetch("/api/webhooks/netbox", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        syncBox.innerHTML = `
          <div style="margin-bottom:6px;"><strong>Trạng thái:</strong> <span class="tag-pill green">ĐÃ ĐỒNG BỘ < 0.1s</span></div>
          <p style="margin:4px 0; font-size:13px;">${data.details}</p>
        `;
        syncBox.hidden = false;
        loadData();
      } catch (err) {
        syncBox.innerHTML = `<p class="danger">Lỗi webhook: ${err.message}</p>`;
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
      const res = await fetch("/api/graphrag/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question })
      });
      const data = await res.json();
      const triplesHtml = (data.evidence_triples || []).slice(0, 5).map(t => `<li style="font-family:monospace; font-size:10px;">${t}</li>`).join("");
      ragBox.innerHTML = `
        <div style="margin-bottom:8px; white-space:pre-wrap; line-height:1.5;">${data.answer_vi}</div>
        ${triplesHtml ? `<div style="margin-top:8px; border-top:1px dashed #334b6e; padding-top:6px;"><strong>Bằng chứng Đồ thị (Evidence Triples):</strong><ul>${triplesHtml}</ul></div>` : ""}
      `;
    } catch (err) {
      ragBox.innerHTML = `<p class="danger">Lỗi truy vấn GraphRAG: ${err.message}</p>`;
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
    setupMopLinter();
    setupHyperscaleLab();
    setupOcsChecklist();
  } catch (e) {
    console.warn("[AutoCAB] UI control binding warning:", e);
  }

  try {
    const [crs, master, reviewQueue] = await Promise.all([
      api("/api/cr").catch((err) => { console.warn("Load /api/cr failed", err); return []; }),
      api("/api/graph/master").catch((err) => { console.warn("Load /api/graph/master failed", err); return { nodes: [], relationships: [] }; }),
      api("/api/review-queue").catch((err) => { console.warn("Load /api/review-queue failed", err); return null; }),
    ]);

    state.crs = crs || [];
    state.master = master || { nodes: [], relationships: [] };
    state.reviewQueue = reviewQueue;

    renderKpiBar(state.reviewQueue);
    renderQueueCards(state.reviewQueue, "REVIEW");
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

