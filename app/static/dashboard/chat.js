"use strict";
// Tổng quan: workspace chat over all CRs, DCIM, the GNOC schedule and QĐ 1703 (POST /api/chat/stream).
// Threads live in localStorage; the server is stateless and gets the visible history on every turn.
(function () {
  const $ = (s) => document.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const STORE = "autocab.workspace-chat.v1";
  const SUGGESTIONS = [
    "Đêm 24/10 có những CR nào, CR nào rủi ro nhất?",
    "Những CR nào tác động tới PDL9103DCS01?",
    "CR nào chạm cả hai thiết bị của một cặp HA?",
    "QĐ 1703 quy định gì về CR khẩn và thời gian thực hiện?",
    "Có CR nào trùng lịch và cùng ảnh hưởng một dịch vụ không?",
    "Tóm tắt rủi ro của CR 603307 cho buổi họp CAB",
  ];
  const TOOL = {
    list_crs: "Danh sách CR", find_crs_by_device: "CR theo thiết bị", search_knowledge: "Tìm hồ sơ & QĐ 1703",
    get_cr_overview: "Tổng quan CR", get_blast_radius: "Tô-pô DCIM", get_scenario_review: "Rà soát kịch bản", get_mop_steps: "Bước MOP",
    vipa_get_node_info: "VIPA · node", vipa_run_show: "VIPA · show", vipa_get_running_config: "VIPA · cấu hình", vipa_get_last_backup: "VIPA · backup",
  };
  const KIND = { POLICY: "QĐ 1703", GNOC: "GNOC", MOP: "MOP", GUIDE: "Guide", DCIM: "DCIM", AutoCAB: "AutoCAB", VIPA: "VIPA" };

  let threads = load();
  let current = null;
  let busy = false;

  function load() {
    try { return JSON.parse(localStorage.getItem(STORE)) || []; } catch { return []; }
  }
  function save() {
    try { localStorage.setItem(STORE, JSON.stringify(threads.slice(0, 40))); } catch { /* quota: keep in memory */ }
  }
  const thread = () => threads.find((t) => t.id === current);

  // ---------- markdown with source chips ----------
  function chip(part, refs) {
    const info = refs.get(part);
    if (!info && !/[:!/]/.test(part) && !["DCIM", "AutoCAB"].includes(part)) return `[${esc(part)}]`;   // [Manual] in a title
    const kind = info ? (KIND[info.kind] || info.kind) : "?";
    const tip = info ? `${info.title}${info.text ? " — " + info.text : ""}` : "Không có trong kết quả tra cứu";
    return `<button type="button" class="wc-ref ${info && info.verified ? "ok" : "bad"}" data-ref="${esc(part)}" title="${esc(tip)}">` +
      `${kind === part ? "" : `<span>${esc(kind)}</span>`}${esc(label(part, kind))}</button>`;
  }
  function label(part, kind) {
    const short = part.replace(/^(\d{6}|CR_[A-Z0-9_]+)\//, "");
    return short.startsWith(kind + ":") ? short.slice(kind.length + 1) : short.replace(/^(QĐ1703|GNOC|MOP|GUIDE):/, "");
  }
  function inline(text, refs) {
    const crs = [];
    let html = esc(text)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
      .replace(/\b(CR_[A-Z0-9_]+)\b(?!\/)/g, (m) => { crs.push(m); return `\u0000${crs.length - 1}\u0000`; });
    html = html.replace(/\[([^\[\]\n]{2,90})\]/g, (_, group) => {
      let sheet = null;
      return group.split(/\s*[,;]\s*/).filter(Boolean).map((part) => {
        part = part.replace(/&amp;/g, "&");
        if (/^(dcim|nims|tô-pô)/i.test(part)) part = "DCIM";
        else if (/^autocab/i.test(part)) part = "AutoCAB";
        const cell = part.match(/^(?:\d{6}\/)?([^!\s]+)!([A-Z]+\d+)$/);
        if (cell) sheet = cell[1]; else if (sheet && /^[A-Z]+\d+$/.test(part)) part = `${sheet}!${part}`;
        return chip(part, refs);
      }).join("");
    });
    return html.replace(/\u0000(\d+)\u0000/g, (_, i) => `<a class="wc-cr" href="/cab/?cr=${encodeURIComponent(crs[i])}" target="_blank" rel="noopener">${crs[i]}</a>`);
  }
  function markdown(text, citations) {
    const refs = new Map((citations || []).map((c) => [c.ref, c]));
    const lines = String(text || "").split("\n");
    const out = [];
    let list = null;
    const close = () => { if (list) { out.push(`</${list}>`); list = null; } };
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trimEnd();
      let m;
      if (!line.trim()) { close(); continue; }
      if (/^\s*\|.*\|\s*$/.test(line) && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1] || "")) {
        close();
        const cells = (row) => row.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        const head = cells(line);
        const rows = [];
        i += 2;
        while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(cells(lines[i++]));
        i--;
        out.push(`<div class="wc-table"><table><thead><tr>${head.map((h) => `<th>${inline(h, refs)}</th>`).join("")}</tr></thead><tbody>` +
          rows.map((r) => `<tr>${r.map((c) => `<td>${inline(c, refs)}</td>`).join("")}</tr>`).join("") + "</tbody></table></div>");
        continue;
      }
      if ((m = line.match(/^#{1,4}\s+(.*)$/))) { close(); out.push(`<h3>${inline(m[1], refs)}</h3>`); continue; }
      if (/^-{3,}$/.test(line.trim())) { close(); out.push("<hr>"); continue; }
      if ((m = line.match(/^\s*>\s?(.*)$/))) { close(); out.push(`<blockquote>${inline(m[1], refs)}</blockquote>`); continue; }
      if ((m = line.match(/^\s*[-*•]\s+(.*)$/))) { if (list !== "ul") { close(); out.push("<ul>"); list = "ul"; } out.push(`<li>${inline(m[1], refs)}</li>`); continue; }
      if ((m = line.match(/^\s*\d+[.)]\s+(.*)$/))) { if (list !== "ol") { close(); out.push("<ol>"); list = "ol"; } out.push(`<li>${inline(m[1], refs)}</li>`); continue; }
      close();
      out.push(`<p>${inline(line, refs)}</p>`);
    }
    close();
    return out.join("");
  }

  // ---------- rendering ----------
  function toolLabel(t) {
    const a = t.arguments || {};
    const detail = a.cr_id || a.night || a.device || a.node || (a.query ? `“${a.query}”` : "");
    return `${esc(TOOL[t.name] || t.name)}${detail ? ` <em>${esc(String(detail).replace(/^CR_[A-Z]+_IP_\d{5}/, "…"))}</em>` : ""}`;
  }
  function steps(m, live) {
    const tools = m.tools || [];
    if (!tools.length && !live) return "";
    const items = tools.map((t, i) => `<li class="${t.ok === false ? "bad" : ""}${live && i === tools.length - 1 ? " run" : ""}">${toolLabel(t)}</li>`).join("");
    const head = live ? (tools.length ? `Đang tra cứu · ${toolLabel(tools[tools.length - 1])}` : "Đang suy nghĩ…") : `Đã tra cứu ${tools.length} bước`;
    return `<details class="wc-steps${live ? " live" : ""}"${live ? " open" : ""}><summary><span class="wc-dot"></span>${head}</summary><ol>${items}</ol></details>`;
  }
  function sources(m) {
    const cites = m.citations || [];
    if (!cites.length) return "";
    const bad = cites.filter((c) => !c.verified).length;
    const items = cites.map((c) => `<li class="${c.verified ? "" : "bad"}"><b>${esc(KIND[c.kind] || c.kind)}</b> <code>${esc(c.ref)}</code> · ${esc(c.title)}` +
      `${c.text ? `<blockquote>${esc(c.text)}</blockquote>` : ""}</li>`).join("");
    return `<details class="wc-sources"><summary>${cites.length} nguồn${bad ? ` · <span class="bad">${bad} chưa xác minh</span>` : " · đều đã xác minh"}</summary><ol>${items}</ol></details>`;
  }
  function message(m, i, live) {
    if (m.role === "user") return `<div class="wc-msg user"><div class="wc-bubble">${esc(m.content).replace(/\n/g, "<br>")}</div></div>`;
    const body = m.content ? markdown(m.typed ?? m.content, m.citations) : "";
    const actions = !live && m.content ? `<div class="wc-actions"><button type="button" data-copy="${i}">Sao chép</button>` +
      `${m.failed ? `<button type="button" data-retry="${i}">Thử lại</button>` : ""}${m.seconds ? `<span>${m.seconds}s</span>` : ""}</div>` : "";
    return `<div class="wc-msg bot${m.failed ? " failed" : ""}"><div class="wc-avatar" aria-hidden="true">✦</div><div class="wc-content">` +
      `${steps(m, live)}<div class="wc-answer">${body}</div>${live ? "" : sources(m)}${actions}</div></div>`;
  }
  function paint(stick = true) {
    const t = thread();
    const msgs = t ? t.messages : [];
    $("#wc-welcome").hidden = msgs.length > 0;
    $("#wc-suggest").hidden = msgs.length > 0;
    $("#wc-messages").innerHTML = msgs.map((m, i) => message(m, i, busy && i === msgs.length - 1 && m.role === "assistant" && m.pending)).join("");
    $("#wc-thread-title").textContent = t ? t.title : "Cuộc trò chuyện mới";
    $("#wc-send").disabled = busy;
    document.body.classList.toggle("wc-chatting", msgs.length > 0);
    if (stick) $("#wc-scroll").scrollTop = $("#wc-scroll").scrollHeight;
    paintThreads();
  }
  function paintThreads() {
    $("#wc-thread-list").innerHTML = threads.map((t) => `<li><button type="button" class="${t.id === current ? "active" : ""}" data-thread="${t.id}">` +
      `<span>${esc(t.title)}</span></button><button type="button" class="wc-del" data-del="${t.id}" title="Xoá cuộc trò chuyện" aria-label="Xoá">×</button></li>`).join("") ||
      '<li class="wc-none">Chưa có cuộc trò chuyện</li>';
  }

  // ---------- server ----------
  async function stream(messages, onEvent) {
    const res = await fetch("/api/chat/stream", {
      method: "POST", headers: { "Content-Type": "application/json", "X-CAB-Demo": "1" },
      body: JSON.stringify({ messages }),
    });
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch { /* not JSON */ }
      throw new Error(detail);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let cut;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        const data = block.split("\n").filter((l) => l.startsWith("data: ")).map((l) => l.slice(6)).join("\n");
        if (data) onEvent(JSON.parse(data));
      }
    }
  }

  function typeOut(m) {
    // reveal the answer progressively so it reads like a live reply
    const full = m.content;
    const step = Math.max(6, Math.ceil(full.length / 90));
    let shown = 0;
    return new Promise((resolve) => {
      const tick = () => {
        shown = Math.min(full.length, shown + step);
        m.typed = full.slice(0, shown);
        paint();
        if (shown < full.length) setTimeout(tick, 16); else { delete m.typed; resolve(); }
      };
      tick();
    });
  }

  async function ask(question) {
    question = question.trim();
    if (!question || busy) return;
    if (!thread()) {
      current = `t${Date.now()}`;
      threads.unshift({ id: current, title: question.slice(0, 60), messages: [] });
    }
    const t = thread();
    t.messages.push({ role: "user", content: question });
    const history = t.messages.filter((m) => !m.failed).map((m) => ({ role: m.role, content: m.content }));
    const reply = { role: "assistant", content: "", tools: [], pending: true };
    t.messages.push(reply);
    busy = true;
    $("#wc-input").value = "";
    autosize();
    paint();
    const started = Date.now();
    try {
      await stream(history, (event) => {
        if (event.type === "tool") { reply.tools.push({ name: event.name, arguments: event.arguments }); paint(); }
        if (event.type === "answer") {
          Object.assign(reply, { content: event.answer, citations: event.citations, tools: event.tools, failed: event.status !== "COMPLETE" });
        }
      });
      if (!reply.content) throw new Error("Máy chủ không trả lời.");
    } catch (error) {
      Object.assign(reply, { content: `Không nhận được câu trả lời: ${error.message}`, failed: true });
    }
    reply.seconds = Math.round((Date.now() - started) / 1000);
    delete reply.pending;
    busy = false;
    if (!reply.failed) await typeOut(reply);
    save();
    paint();
    $("#wc-input").focus();
  }

  // ---------- page ----------
  function autosize() {
    const box = $("#wc-input");
    box.style.height = "auto";
    box.style.height = Math.min(220, box.scrollHeight) + "px";
  }
  async function loadStats() {
    try {
      const [overview, health] = await Promise.all([
        fetch("/api/overview").then((r) => r.json()),
        fetch("/api/health/llm").then((r) => r.json()).catch(() => null),
      ]);
      const bucket = (key) => (overview.buckets || []).find((b) => b.bucket === key)?.count || 0;
      $("#wc-stats").innerHTML =
        `<a href="/queue"><b>${overview.total}</b><span>CR trong hệ thống</span></a>` +
        `<a href="/queue"><b>${overview.needs_action}</b><span>cần BO xử lý</span></a>` +
        `<a href="/queue" class="red"><b>${bucket("BLOCKED")}</b><span>lỗi nghiêm trọng</span></a>` +
        `<a href="/cab/impact-map.html"><b>↗</b><span>Bản đồ tác động</span></a>`;
      $("#wc-health").textContent = health && health.configured ? `● ${health.model}` : "○ Chưa cấu hình LLM";
      $("#wc-health").className = `wc-health ${health && health.configured ? "ok" : "bad"}`;
    } catch { /* the chat still works without stats */ }
  }

  $("#wc-suggest").innerHTML = SUGGESTIONS.map((s) => `<button type="button" data-ask="${esc(s)}">${esc(s)}</button>`).join("");
  const hour = new Date().getHours();
  $("#wc-greeting").textContent = `${hour < 11 ? "Chào buổi sáng" : hour < 18 ? "Chào buổi chiều" : "Chào buổi tối"}, hôm nay cần thẩm định gì?`;

  $("#wc-form").addEventListener("submit", (e) => { e.preventDefault(); ask($("#wc-input").value); });
  $("#wc-input").addEventListener("input", autosize);
  $("#wc-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask($("#wc-input").value); }
  });
  $("#wc-new").addEventListener("click", () => { if (busy) return; current = null; paint(); $("#wc-input").focus(); });
  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-ask],[data-thread],[data-del],[data-copy],[data-retry],[data-ref]");
    if (!el) return;
    if (el.dataset.ask) ask(el.dataset.ask);
    else if (el.dataset.thread && !busy) { current = el.dataset.thread; paint(); }
    else if (el.dataset.del && !busy) {
      threads = threads.filter((t) => t.id !== el.dataset.del);
      if (current === el.dataset.del) current = null;
      save(); paint();
    } else if (el.dataset.copy) {
      navigator.clipboard?.writeText(thread().messages[+el.dataset.copy].content);
      el.textContent = "Đã chép";
    } else if (el.dataset.retry && !busy) {
      const t = thread();
      const question = t.messages[+el.dataset.retry - 1]?.content;
      t.messages.splice(+el.dataset.retry - 1, 2);
      ask(question || "");
    } else if (el.dataset.ref) {
      const details = el.closest(".wc-content")?.querySelector(".wc-sources");
      if (details) { details.open = true; details.scrollIntoView({ behavior: "smooth", block: "nearest" }); }
    }
  });

  const params = new URLSearchParams(location.search);
  if (threads.some((t) => t.id === params.get("thread"))) current = params.get("thread");
  paint();
  loadStats();
  if (params.get("q")) ask(params.get("q"));
  else $("#wc-input").focus();
})();
