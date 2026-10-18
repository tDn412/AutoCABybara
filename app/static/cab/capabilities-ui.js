'use strict';
// Tabs "Tổng quan & QĐ 1703", "Rà soát kịch bản" and "Node & ảnh hưởng" over the capability endpoints.
// Every view reads one GET endpoint; the AI review is started with POST and polled while units are pending.
(function () {
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const base = cr => `/api/crs/${encodeURIComponent(cr)}`;
  const fmt = n => Number(n || 0).toLocaleString('vi-VN');
  const QD_TONE = {PASS: 'pass', FAIL: 'fail', NOT_EVALUABLE: 'ask', NOT_APPLICABLE: 'na'};
  const SEV_TONE = {HIGH: 'fail', MEDIUM: 'warn', LOW: 'info', INFO: 'info', OK: 'pass'};
  const VERDICT = {FAIL: ['fail', 'Cần sửa'], WARN: ['warn', 'Cần xem'], OK: ['pass', 'Ổn']};
  const KIND = {TASK: 'Đầu việc', PRECHECK: 'Kiểm tra trước', POSTCHECK: 'Kiểm tra sau', NODE_GROUP: 'Theo node'};
  const EFFECT = {NODE_UNAVAILABLE: ['fail', 'Mất dịch vụ node'], SERVICE_DEGRADATION: ['warn', 'Có thể gián đoạn'],
                  CONFIG_CHANGE: ['info', 'Đổi cấu hình'], OBSERVABILITY_ONLY: ['na', 'Chỉ đọc']};
  const RESOLUTION = {MATCHED: ['pass', 'Khớp tên'], MATCHED_BY_IP: ['warn', 'Khớp theo IP'], NOT_FOUND: ['fail', 'Không có trên DCIM'], AMBIGUOUS: ['fail', 'Trùng IP trên DCIM']};
  const REDUNDANCY = {SPOF: ['fail', 'Không dự phòng'], PEER_ALSO_TOUCHED: ['warn', 'Tác động cả cặp'], PEER_AVAILABLE: ['pass', 'Còn node dự phòng']};
  const ISSUE = {COMPLETENESS: 'Thiếu bước', FIT: 'Không phù hợp', SYNTAX: 'Cú pháp', RISK: 'Rủi ro'};
  const pill = (tone, text) => `<span class="cap-pill ${esc(tone)}">${esc(text)}</span>`;
  const loading = text => `<p class="cap-loading">${esc(text)}</p>`;
  let reviewTimer = null;

  async function load(target, cr, url, render, label) {
    target.innerHTML = loading(label);
    try {
      const data = await api(url);
      if (state.active === cr && target.isConnected) render(target, data);
    } catch (err) {
      if (target.isConnected) target.innerHTML = `<div class="error-box">${esc(err.message)}</div>`;
    }
  }

  // ------------------------------------------------------------------ Tổng quan
  function overview(target, o) {
    const c = o.counts, ph = c.phases || {}, risk = c.change_commands || {};
    const q = o.qd1703, qs = q.summary;
    const tiles = [
      ['Kịch bản', c.scenarios, `${o.scenarios.length > 1 ? 'MOP riêng' : 'MOP'}`],
      ['Đầu việc', c.tasks, `${c.units} nhóm rà soát`],
      ['Bước', fmt(c.steps), `trước ${ph.before || 0} · đổi ${ph.change || 0} · sau ${ph.after || 0} · rollback ${ph.rollback || 0}`],
      ['Node', c.nodes, o.impact ? `${o.impact.summary.resolved}/${o.impact.summary.nodes} khớp DCIM` : 'theo MOP'],
      ['Lệnh rủi ro', (risk.REBOOT || 0) + (risk.DESTRUCTIVE || 0) + (risk.SERVICE_IMPACT || 0), `reload ${risk.REBOOT || 0} · gián đoạn ${risk.SERVICE_IMPACT || 0} · cấu hình ${risk.CONFIG || 0}`],
    ];
    const groups = q.groups.map(g => `<details class="cap-qd ${QD_TONE[g.status]}">
      <summary><span class="cap-qd-name">${esc(g.label)}</span>${pill(QD_TONE[g.status], g.status_label)}
        <span class="cap-qd-hint">${esc(g.violations[0]?.message || g.questions[0] || (g.passed[0] || ''))}</span></summary>
      <div class="cap-qd-body">
        ${g.violations.map(v => `<p class="cap-line fail"><strong>${esc(v.rule_id)}</strong> ${esc(v.message)}<small>${esc(v.evidence)} · ${esc(v.ref)}</small></p>`).join('')}
        ${g.questions.map(x => `<p class="cap-line ask">Cần BO xác nhận: ${esc(x)}</p>`).join('')}
        ${g.passed.map(x => `<p class="cap-line pass">${esc(x)}</p>`).join('')}
        ${g.recommendations.map(x => `<p class="cap-line info">${esc(x)}</p>`).join('')}
        ${g.evidence_refs.length ? `<p class="cap-refs">Nguồn dữ kiện: ${g.evidence_refs.map(r => `<code>${esc(r)}</code>`).join(' ')}</p>` : ''}
      </div></details>`).join('');
    const impact = o.impact ? `<section class="cap-card">
        <header><h4>Ảnh hưởng mạng</h4><button type="button" class="cap-link" data-goto="nodes">Xem sơ đồ ›</button></header>
        <div class="cap-mini-stats"><span><strong>${o.impact.summary.services}</strong> dịch vụ chịu ảnh hưởng</span>
          <span><strong>${o.impact.summary.services_disrupted}</strong> có thể gián đoạn</span>
          <span><strong>${fmt(o.impact.summary.customers)}</strong> khách hàng</span>
          <span><strong>${o.impact.summary.conflicts}</strong> CR trùng lịch</span></div>
        <ul class="cap-list">${o.impact.warnings.map(w => `<li class="${SEV_TONE[w.severity]}">${esc(w.message)}</li>`).join('') || '<li class="pass">Không có cảnh báo ảnh hưởng.</li>'}</ul>
      </section>` : '';
    target.innerHTML = `
      <div class="section-heading"><div><h3>Tổng quan CR</h3><p>${esc(o.title)}</p></div>${badge('file', 'TÍNH BẰNG CODE · KHÔNG DÙNG AI')}</div>
      <p class="cap-facts">${[['Thời gian', o.facts.window], ['Mức ảnh hưởng', o.facts.impact], ['Ảnh hưởng dịch vụ', o.facts.service_impact], ['Thực hiện', o.facts.executor]]
        .filter(([, v]) => v).map(([k, v]) => `<span><small>${esc(k)}</small>${esc(v)}</span>`).join('')}</p>
      <div class="cap-tiles">${tiles.map(([k, v, s]) => `<div><small>${esc(k)}</small><strong>${esc(v)}</strong><span>${esc(s)}</span></div>`).join('')}</div>
      <div class="cap-grid">
        <section class="cap-card cap-wide">
          <header><h4>Tiêu chí QĐ 1703</h4><span class="cap-score">${pill('pass', qs.pass + ' đạt')} ${pill('fail', qs.fail + ' vi phạm')} ${pill('ask', qs.ask + ' cần BO trả lời')} <small>/ ${qs.applicable} nhóm áp dụng</small></span></header>
          <div class="cap-qd-list">${groups}</div>
        </section>
        <section class="cap-card">
          <header><h4>Đối chiếu GNOC · MOP · Guide</h4></header>
          <ul class="cap-list">${o.cross_checks.map(x => `<li class="${SEV_TONE[x.severity] || 'info'}">${esc(x.message)}</li>`).join('')}</ul>
        </section>
        ${impact}
        <section class="cap-card cap-wide">
          <header><h4>Kịch bản và đầu việc</h4><button type="button" class="cap-link" data-goto="review">Rà soát từng đầu việc ›</button></header>
          <div class="table-wrap"><table class="cap-table"><thead><tr><th>#</th><th>Đầu việc</th><th>Loại</th><th>Kịch bản</th><th>Node</th><th>Trước</th><th>Đổi</th><th>Sau</th><th>Rollback</th></tr></thead>
          <tbody>${o.units.map(u => `<tr data-unit="${esc(u.id)}"><td>${u.number}</td><td><button type="button" class="cap-link" data-unit-open="${esc(u.id)}">${esc(u.name)}</button></td><td>${esc(KIND[u.kind] || u.kind)}</td>
            <td class="mono">${esc(u.scenario_name)}</td><td>${u.nodes}</td><td>${u.phases.before}</td><td>${u.phases.change}</td><td>${u.phases.after}</td><td>${u.phases.rollback}</td></tr>`).join('')}</tbody></table></div>
        </section>
      </div>`;
    target.onclick = ev => {
      const go = ev.target.closest('[data-goto]')?.dataset.goto;
      const unit = ev.target.closest('[data-unit-open]')?.dataset.unitOpen;
      if (go || unit) { openUnit = unit || null; switchTab(go || 'review'); }
    };
  }

  function switchTab(tab) {
    state.tab = tab;
    document.querySelectorAll('[data-tab]').forEach(t => { t.classList.toggle('active', t.dataset.tab === tab); t.setAttribute('aria-current', t.dataset.tab === tab ? 'page' : 'false'); });
    renderTab();
  }

  // ------------------------------------------------------------------ Rà soát kịch bản
  let openUnit = new URLSearchParams(location.search).get('unit');
  const refChip = r => r ? `<code class="cap-ref">${esc(r)}</code>` : '';

  function unitCard(u) {
    const [tone, label] = VERDICT[u.verdict] || ['info', u.verdict];
    const llm = u.llm || {};
    const ai = llm.status === 'COMPLETE' ? `<div class="cap-ai">
        <h5>Nhận định AI ${pill(llm.verdict === 'OK' ? 'pass' : llm.verdict === 'CAN_SUA' ? 'warn' : 'ask', {OK: 'Ổn', CAN_SUA: 'Nên sửa', THIEU_THONG_TIN: 'Thiếu thông tin'}[llm.verdict] || llm.verdict)}
          ${llm.dropped ? `<small>đã loại ${llm.dropped} nhận định không trích được nguồn</small>` : ''}
          ${llm.contradicted ? `<small>đã loại ${llm.contradicted} nhận định mâu thuẫn với dữ liệu MOP</small>` : ''}</h5>
        ${llm.summary && !llm.contradicted ? `<p>${esc(llm.summary)}</p>` : ''}
        ${(llm.issues || []).map(i => `<div class="cap-issue ${SEV_TONE[i.severity]}">
          <p>${pill(SEV_TONE[i.severity], ISSUE[i.type] || i.type)} ${esc(i.problem)}</p>
          ${i.source ? `<p class="cap-issue-src">${refChip(i.source)} <span>${esc(i.node || '')}</span> <code>${esc(i.quote)}</code></p>` : ''}
          ${i.suggestion ? `<p class="cap-suggest">Gợi ý: ${esc(i.suggestion)}</p>` : ''}</div>`).join('') || '<p class="cap-muted">AI không nêu thêm vấn đề.</p>'}
      </div>` : `<p class="cap-muted">${esc({PENDING: 'AI đang rà soát…', FAILED: 'AI chưa rà soát được: ' + (llm.reason || ''), UNAVAILABLE: 'Chưa cấu hình AI.',
                                                NOT_REQUESTED: 'Chưa rà soát bằng AI.'}[llm.status] || '')}</p>`;
    return `<details class="cap-unit ${tone}" data-unit="${esc(u.id)}" ${openUnit === u.id ? 'open' : ''}>
      <summary><span class="cap-unit-no">${u.number}</span><span class="cap-unit-name">${esc(u.name)}<small>${esc(KIND[u.kind] || u.kind)} · ${u.nodes.length} node · ${esc(u.scenario_name)}</small></span>
        <span class="cap-phases"><i title="Kiểm tra trước">${u.phases.before}</i><i title="Thay đổi">${u.phases.change}</i><i title="Kiểm tra sau">${u.phases.after}</i><i title="Rollback">${u.phases.rollback}</i></span>
        ${llm.status === 'PENDING' ? pill('ask', 'AI…') : llm.status === 'COMPLETE' ? pill('info', 'AI ✓') : ''}${pill(tone, label)}</summary>
      <div class="cap-unit-body">
        <h5>Kiểm tra bằng code</h5>
        ${u.code_findings.map(f => `<p class="cap-line ${SEV_TONE[f.severity]}">${esc(f.message)} ${f.refs.slice(0, 4).map(refChip).join(' ')}</p>`).join('') || '<p class="cap-line pass">Không phát hiện vấn đề bằng luật.</p>'}
        ${u.kind === 'TASK' || u.kind === 'NODE_GROUP' ? ai : ''}
      </div></details>`;
  }

  function review(target, r, cr) {
    clearTimeout(reviewTimer);
    const s = r.summary;
    const pending = s.llm_pending > 0;
    target.innerHTML = `
      <div class="section-heading"><div><h3>Rà soát kịch bản theo đầu việc</h3>
        <p>Đủ bước chưa, lệnh có phù hợp và đúng cú pháp theo hãng của node không, nên sửa gì. Mỗi nhận định của AI phải trích đúng lệnh và ô nguồn trong MOP.</p></div>
        <div class="cap-actions">${pill('fail', s.fail + ' cần sửa')} ${pill('warn', s.warn + ' cần xem')} ${pill('pass', s.ok + ' ổn')}
          <button type="button" class="button primary" data-review-ai ${pending ? 'disabled' : ''}>${pending ? `AI đang rà soát ${s.llm_pending} đầu việc…` : s.llm_complete ? 'Rà soát lại bằng AI' : `Rà soát bằng AI (${s.llm_total} đầu việc)`}</button></div></div>
      ${s.llm_total ? `<div class="cap-progress"><span style="width:${Math.round(100 * s.llm_complete / s.llm_total)}%"></span></div><p class="cap-muted">${s.llm_complete}/${s.llm_total} đầu việc đã có nhận định AI.</p>` : ''}
      <div class="cap-units">${r.units.map(unitCard).join('')}</div>`;
    target.onclick = async ev => {
      const btn = ev.target.closest('[data-review-ai]');
      if (!btn) return;
      btn.disabled = true;
      try {
        const res = await api(`${base(cr)}/scenario-review`, {refresh: s.llm_complete > 0 && !pending});
        review(target, res, cr);
        toast(res.started ? `Đã bắt đầu rà soát AI ${res.started} đầu việc.` : 'Các đầu việc đã có kết quả AI.');
      } catch (err) { toast(err.message); btn.disabled = false; }
    };
    target.ontoggle = null;
    target.querySelectorAll('details.cap-unit').forEach(d => d.addEventListener('toggle', () => { if (d.open) openUnit = d.dataset.unit; }));
    if (openUnit) target.querySelector(`details[data-unit="${CSS.escape(openUnit)}"]`)?.scrollIntoView({block: 'center'});
    if (pending) reviewTimer = setTimeout(async () => {
      if (state.active !== cr || state.tab !== 'review' || !target.isConnected) return;
      try { review(target, await api(`${base(cr)}/scenario-review`), cr); } catch (_) { /* keep the last view */ }
    }, 4000);
  }

  // ------------------------------------------------------------------ Node & ảnh hưởng
  function graph(g) {
    if (!g.nodes.length) return '<p class="cap-muted">Không có node nào khớp DCIM để vẽ.</p>';
    const depth = {};
    g.nodes.filter(n => n.state === 'TOUCHED').forEach(n => { depth[n.id] = 0; });
    for (let pass = 0; pass < 8; pass++) g.edges.forEach(e => { if (depth[e.from] !== undefined) depth[e.to] = Math.max(depth[e.to] ?? 0, depth[e.from] + 1); });
    const cols = {};
    g.nodes.forEach(n => { const d = n.kind === 'SERVICE' ? 99 : (depth[n.id] ?? 0); (cols[d] = cols[d] || []).push(n); });
    const keys = Object.keys(cols).map(Number).sort((a, b) => a - b);
    const LIMIT = 24, W = 230, H = 34, GAP = 70;
    const pos = {};
    let hidden = 0;
    keys.forEach((k, ci) => {
      const list = cols[k].sort((a, b) => (a.ha_group || a.id).localeCompare(b.ha_group || b.id));
      list.forEach((n, ri) => { if (ri < LIMIT) pos[n.id] = {x: 10 + ci * (W + GAP), y: 30 + ri * (H + 10), n}; else hidden++; });
    });
    const height = 40 + Math.max(...keys.map(k => Math.min(cols[k].length, LIMIT))) * (H + 10);
    const width = 20 + keys.length * (W + GAP) - GAP;
    const edges = g.edges.filter(e => pos[e.from] && pos[e.to]).map(e => {
      const a = pos[e.from], b = pos[e.to], x1 = a.x + W, y1 = a.y + H / 2, x2 = b.x, y2 = b.y + H / 2, mx = (x1 + x2) / 2;
      return `<path class="cap-edge ${e.confirmed ? '' : 'unverified'} ${b.n.state.toLowerCase()}" d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}"/>`;
    }).join('');
    const boxes = Object.values(pos).map(({x, y, n}) => {
      const tone = n.state === 'PROTECTED' ? 'protected' : n.effect === 'NODE_UNAVAILABLE' ? 'down' : n.effect === 'SERVICE_DEGRADATION' ? 'degraded' : 'config';
      return `<g class="cap-node ${n.kind.toLowerCase()} ${tone} ${n.state.toLowerCase()}" transform="translate(${x},${y})"><title>${esc(n.label)} · ${esc(n.role || n.kind)} · ${esc(n.state)}</title>
        <rect width="${W}" height="${H}" rx="6"/><text x="10" y="21">${esc(n.label.length > 30 ? n.label.slice(0, 29) + '…' : n.label)}</text></g>`;
    }).join('');
    const heads = keys.map((k, ci) => `<text class="cap-col" x="${10 + ci * (W + GAP)}" y="16">${k === 0 ? 'Node bị tác động' : k === 99 ? 'Dịch vụ' : 'Phụ thuộc tầng ' + k}</text>`).join('');
    return `<div class="cap-graph-wrap"><svg class="cap-graph" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}" role="img" aria-label="Sơ đồ lan truyền ảnh hưởng">${heads}${edges}${boxes}</svg></div>
      <p class="cap-legend"><i class="down"></i>Mất dịch vụ <i class="degraded"></i>Có thể gián đoạn <i class="config"></i>Đổi cấu hình <i class="protected"></i>Còn dự phòng gánh <i class="dash"></i>Liên kết chưa xác minh${hidden ? ` · ẩn ${hidden} node để sơ đồ gọn` : ''}</p>`;
  }

  function blast(target, b) {
    const s = b.summary;
    const conflicts = (b.coordination?.conflicts || []);
    target.innerHTML = `
      <div class="section-heading"><div><h3>Node tác động & ảnh hưởng mạng</h3><p>Tô-pô từ ${esc(b.source)}. Loại tác động suy ra từ lệnh trong MOP (không phải xác nhận của BO).</p></div>${badge('file', 'DCIM/NIMS · DEMO')}</div>
      <div class="cap-tiles">
        <div><small>Node</small><strong>${s.nodes}</strong><span>${s.resolved} khớp DCIM · ${s.name_mismatch} lệch tên · ${s.not_found} không xác định</span></div>
        <div><small>Node tác động mạnh</small><strong>${s.disruptive_nodes}</strong><span>reload / shutdown / clear</span></div>
        <div><small>Dịch vụ ảnh hưởng</small><strong>${s.services}</strong><span>${s.services_disrupted} có thể gián đoạn</span></div>
        <div><small>Khách hàng</small><strong>${fmt(s.customers)}</strong><span>thuộc dịch vụ có thể gián đoạn</span></div>
        <div><small>Còn dự phòng gánh</small><strong>${s.protected}</strong><span>${conflicts.length} CR trùng lịch</span></div>
      </div>
      ${b.warnings.length ? `<section class="cap-card"><header><h4>Ca cần chú ý (${b.warnings.length})</h4></header>
        <ul class="cap-list">${b.warnings.map(w => `<li class="${SEV_TONE[w.severity]}">${esc(w.message)}</li>`).join('')}</ul></section>` : ''}
      <section class="cap-card"><header><h4>Sơ đồ lan truyền</h4></header>${graph(b.graph)}</section>
      <div class="cap-grid">
        <section class="cap-card"><header><h4>Dịch vụ và thiết bị phía sau</h4></header>
          <div class="table-wrap"><table class="cap-table"><thead><tr><th>Tên</th><th>Ảnh hưởng</th><th>Khách hàng</th><th>Qua</th></tr></thead><tbody>
          ${b.downstream.slice(0, 60).map(d => `<tr><td>${d.kind === 'SERVICE' ? '<strong>' + esc(d.name) + '</strong>' : esc(d.name)}<small>${esc(d.kind === 'SERVICE' ? 'Dịch vụ · ' + (d.criticality || '') : d.role || '')}</small></td>
            <td>${pill(EFFECT[d.effect]?.[0] || 'info', d.impact)}</td><td>${d.customers != null ? fmt(d.customers) : '—'}</td><td class="mono">${esc(d.via.join(', '))}</td></tr>`).join('') || '<tr><td colspan="4">Không có ảnh hưởng lan ra phía sau.</td></tr>'}
          ${b.protected.map(p => `<tr class="cap-protected"><td>${esc(p.name)}<small>${p.kind === 'SERVICE' ? 'Dịch vụ' : esc(p.role || '')}</small></td><td>${pill('pass', 'Còn dự phòng gánh')}</td><td>${p.customers != null ? fmt(p.customers) : '—'}</td><td class="mono">${esc(p.via.join(', '))}</td></tr>`).join('')}
          </tbody></table></div></section>
        <section class="cap-card"><header><h4>Lịch trùng với CR khác</h4></header>
          ${conflicts.map(c => `<p class="cap-line fail"><strong>${esc(c.cr_id)}</strong> trùng ${esc(c.start_at.slice(11, 16))}–${esc(c.end_at.slice(11, 16))} ngày ${esc(c.start_at.slice(8, 10) + '/' + c.start_at.slice(5, 7))}
            <small>Cùng ảnh hưởng: ${esc([...c.targets, ...c.shared_dependencies].join(', '))}</small></p>`).join('') || `<p class="cap-line pass">Không trùng lịch với CR nào trong ${esc(b.coordination?.evaluated_records ?? 0)} CR trên GNOC.</p>`}
        </section>
      </div>
      <section class="cap-card"><header><h4>Node trong MOP (${b.nodes.length})</h4></header>
        <div class="table-wrap"><table class="cap-table"><thead><tr><th>Node trong MOP</th><th>DCIM/NIMS</th><th>Vai trò · hãng</th><th>Tác động suy ra</th><th>Dự phòng</th><th>Lệnh căn cứ</th></tr></thead><tbody>
        ${b.nodes.map(n => `<tr><td><strong>${esc(n.node)}</strong><small class="mono">${esc(n.ip || '')}</small></td>
          <td>${pill(RESOLUTION[n.resolution]?.[0] || 'info', RESOLUTION[n.resolution]?.[1] || n.resolution)}<small class="mono">${esc(n.asset_id || (n.candidates || []).join(', '))}</small></td>
          <td>${esc(n.role || '—')}<small>${esc(n.vendor || '')}</small></td>
          <td>${pill(EFFECT[n.effect]?.[0] || 'info', EFFECT[n.effect]?.[1] || n.effect)}<small>${n.change_steps} lệnh thay đổi</small></td>
          <td>${n.asset_id ? pill(REDUNDANCY[n.redundancy]?.[0] || 'info', REDUNDANCY[n.redundancy]?.[1] || n.redundancy) : '—'}</td>
          <td>${n.basis.map(x => `<code title="${esc(x.source)}">${esc(x.command.slice(0, 50))}</code>`).join('<br>')}</td></tr>`).join('')}
        </tbody></table></div></section>`;
  }

  window.renderCapOverview = (target, d) => load(target, d.cr.id, `${base(d.cr.id)}/overview`, overview, 'Đang tổng hợp CR…');
  window.renderScenarioReview = (target, d) => load(target, d.cr.id, `${base(d.cr.id)}/scenario-review`, (t, r) => review(t, r, d.cr.id), 'Đang rà soát kịch bản…');
  window.renderBlastRadius = (target, d) => load(target, d.cr.id, `${base(d.cr.id)}/blast-radius`, blast, 'Đang phân tích ảnh hưởng trên tô-pô…');
})();
