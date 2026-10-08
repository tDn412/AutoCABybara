"use strict";
// Overview: action-first CR queue built from /api/overview (CAB Studio registry + advisor results).
(function () {
  const $ = (selector) => document.querySelector(selector);
  const state = { data: null, bucket: "ACTION", showAll: false };

  const TONE = { BLOCKED: "red", JOB_FAILED: "red", INCOMPLETE: "amber", STALE: "amber", NOT_EVALUATED: "grey", RUNNING: "blue", READY: "green", RETURNED: "blue", CLOSED: "grey" };
  const GATE_LABEL = { LINT: "Lint", CAB_RULES: "Quy tắc", IMPACT: "Ảnh hưởng", COORDINATION: "Phối hợp", POLICY: "Điều khoản", LLM: "Tóm tắt" };
  const GATE_TONE = { COMPLETE: "green", PARTIAL: "amber", NOT_EVALUABLE: "grey", FAILED: "red", DISABLED: "grey" };
  const GATE_TEXT = { COMPLETE: "Hoàn tất", PARTIAL: "Một phần", NOT_EVALUABLE: "Thiếu dữ liệu", FAILED: "Lỗi", DISABLED: "Tắt" };

  function el(tag, props = {}, children = []) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === "class") node.className = value;
      else if (key === "text") node.textContent = value;
      else node.setAttribute(key, value);
    }
    children.forEach((child) => node.append(child));
    return node;
  }

  async function api(path) {
    const response = await fetch(path, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    return response.json();
  }

  function visibleItems() {
    const items = state.data.items;
    if (state.bucket === "ACTION") return state.showAll ? items : items.filter((i) => state.actionSet.has(i.bucket));
    return items.filter((i) => i.bucket === state.bucket);
  }

  function syncUrl() {
    const url = new URL(window.location.href);
    if (state.bucket === "ACTION") url.searchParams.delete("filter");
    else url.searchParams.set("filter", state.bucket.toLowerCase());
    window.history.replaceState(null, "", url);
  }

  function renderBuckets() {
    const bar = $("#bucket-bar");
    bar.replaceChildren();
    const make = (key, label, count, tone) => {
      const active = state.bucket === key;
      const button = el("button", { type: "button", class: `db-bucket ${tone}${active ? " active" : ""}`, "aria-pressed": String(active), "data-bucket": key }, [
        el("b", { text: String(count) }), el("span", { text: label }),
      ]);
      button.addEventListener("click", () => { state.bucket = key; syncUrl(); render(); });
      bar.append(button);
    };
    make("ACTION", "Tất cả cần xử lý", state.data.needs_action, "dark");
    state.data.buckets.filter((b) => b.bucket !== "CLOSED" && b.count > 0)
      .forEach((b) => make(b.bucket, b.label, b.count, TONE[b.bucket]));
    $("#action-total").textContent = state.data.needs_action;
  }

  function gateCell(item) {
    const wrap = el("div", { class: "db-gates" });
    if (!item.gates.length) { wrap.append(el("span", { class: "db-muted", text: "Chưa đánh giá" })); return wrap; }
    item.gates.forEach((gate) => wrap.append(el("span", {
      class: `db-chip ${GATE_TONE[gate.status] || "grey"}`,
      title: `${gate.stage}: ${GATE_TEXT[gate.status] || gate.status}`,
      text: `${GATE_LABEL[gate.stage] || gate.stage} · ${GATE_TEXT[gate.status] || gate.status}`,
    })));
    return wrap;
  }

  function reasonCell(item) {
    const wrap = el("div", {});
    if (item.reason) wrap.append(el("div", { text: item.reason }));
    if (item.high_findings) wrap.append(el("small", { class: "db-muted", text: `${item.high_findings} HIGH / ${item.findings_count} phát hiện` }));
    return wrap;
  }

  function renderQueue() {
    const body = $("#queue-body");
    body.replaceChildren();
    const items = visibleItems();
    $("#queue-hint").textContent = `${items.length} CR`;
    if (!items.length) {
      body.append(el("tr", {}, [el("td", { colspan: "6", class: "db-empty", text: "Không có CR nào trong mục này." })]));
      return;
    }
    items.forEach((item) => {
      const crId = encodeURIComponent(item.cr_id);
      body.append(el("tr", {}, [
        el("td", {}, [el("div", { class: "db-mono", text: item.cr_id }), el("small", { class: "db-muted", text: item.title })]),
        el("td", { text: item.start_at ? `${item.start_at} → ${item.end_at || "?"}` : "Chưa có trong hồ sơ" }),
        el("td", {}, [el("span", { class: `db-chip ${TONE[item.bucket]}`, text: item.bucket_label })]),
        el("td", {}, [gateCell(item)]),
        el("td", {}, [reasonCell(item)]),
        el("td", { class: "db-actions" }, [el("a", { href: `/cab/?cr=${crId}`, text: "Mở CR →" })]),
      ]));
    });
  }

  function render() {
    renderBuckets();
    renderQueue();
  }

  async function checkHealth() {
    const host = $("#health");
    try {
      const health = await api("/api/health");
      host.textContent = `Hệ thống: ${health.status} · Graph: ${health.graph}`;
      host.classList.add(health.status === "ok" ? "ok" : "bad");
    } catch (err) {
      host.textContent = "Không kết nối được API";
      host.classList.add("bad");
    }
  }

  async function init() {
    $("#show-all").addEventListener("change", (event) => { state.showAll = event.target.checked; render(); });
    checkHealth();
    try {
      state.data = await api("/api/overview");
      state.actionSet = new Set(state.data.buckets.filter((b) => b.bucket !== "CLOSED" && b.bucket !== "RETURNED" && b.bucket !== "RUNNING").map((b) => b.bucket));
      const wanted = (new URLSearchParams(window.location.search).get("filter") || "").toUpperCase();
      if (state.data.buckets.some((b) => b.bucket === wanted)) state.bucket = wanted;
      render();
    } catch (err) {
      $("#queue-body").replaceChildren(el("tr", {}, [el("td", { colspan: "6", class: "db-empty", text: `Lỗi nạp dữ liệu: ${err.message}` })]));
      $("#status").textContent = err.message;
    }
  }

  init();
})();
