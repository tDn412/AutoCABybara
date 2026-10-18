'use strict';
// Impact map: scheduled CRs by night on the DCIM topology (Cytoscape). Live inventory changes arrive by SSE and
// update the graph in place; blast radius of every CR is recomputed on the server.
(function () {
  const $ = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const fmt = n => Number(n || 0).toLocaleString('vi-VN');
  const PALETTE = ['#0284c7', '#7c3aed', '#db2777', '#059669', '#d97706', '#0891b2', '#e11d48', '#9333ea'];
  const SITE_ORDER = ['DC Hòa Lạc', 'DC Hòa Lạc A', 'DC Pháp Vân', 'Trạm Phạm Văn Nghị', 'Trạm Hà Nội trung tâm', 'POP Singapore', 'Khác'];
  const TIER = {PE: 0, POP_ROUTER: 0, BORDER_GATEWAY: 0, CGNAT: 0, AGG: 0, CORE_SWITCH: 1, DIST_SWITCH: 1, INTRANET_ROUTER: 1, VPN_ROUTER: 1,
                FIREWALL: 2, GATEWAY_SWITCH: 2, BYPASS_SWITCH: 2, ROUTER: 2, VAS_SWITCH: 3, ACCESS_SWITCH: 3, ACCESS_RING: 3, OOB_SWITCH: 4, LEAF: 5};
  const SHAPE = {PE: 'diamond', POP_ROUTER: 'diamond', BORDER_GATEWAY: 'diamond', FIREWALL: 'hexagon', CGNAT: 'hexagon', AGG: 'octagon',
                 CORE_SWITCH: 'round-rectangle', DIST_SWITCH: 'round-rectangle', INTRANET_ROUTER: 'round-triangle', VPN_ROUTER: 'round-triangle'};
  const DISRUPTIVE = new Set(['NODE_UNAVAILABLE', 'SERVICE_DEGRADATION']);
  const EFFECT_CLASS = {NODE_UNAVAILABLE: 'hit-down', SERVICE_DEGRADATION: 'hit-degr', CONFIG_CHANGE: 'hit-cfg'};
  const RANK = {CONFIG_CHANGE: 1, SERVICE_DEGRADATION: 2, NODE_UNAVAILABLE: 3};
  const AGG_ROLES = new Set(['LEAF']);
  const AGG_MIN = 12;

  let data = null, cy = null, night = null, selected = null, aggOf = {}, positions = {}, timers = [], flowTimer = null, blinkTimer = null, liveVersion = 0;

  // ------------------------------------------------------------------ model -> elements
  function buildElements(d) {
    aggOf = {};
    const bySite = {};
    d.devices.forEach(dev => (bySite[dev.site] = bySite[dev.site] || []).push(dev));
    const els = [];
    const sites = Object.keys(bySite).sort((a, b) => (SITE_ORDER.indexOf(a) + 99 * (SITE_ORDER.indexOf(a) < 0)) - (SITE_ORDER.indexOf(b) + 99 * (SITE_ORDER.indexOf(b) < 0)));
    let x0 = 0, y0 = 0, rowH = 0;
    const MAXW = 1500;
    sites.forEach(site => {
      const devs = bySite[site];
      const groups = {};
      devs.forEach(dev => { if (AGG_ROLES.has(dev.role)) (groups[dev.role] = groups[dev.role] || []).push(dev); });
      const nodes = [];
      devs.forEach(dev => {
        const group = groups[dev.role];
        if (group && group.length >= AGG_MIN) { aggOf[dev.id] = `agg:${site}:${dev.role}`; return; }
        nodes.push({id: dev.id, label: dev.name, role: dev.role, kind: 'device', status: dev.status, vendor: dev.vendor, site});
      });
      Object.entries(groups).forEach(([role, list]) => {
        if (list.length >= AGG_MIN) nodes.push({id: `agg:${site}:${role}`, label: `Leaf ×${list.length}`, role, kind: 'agg', count: list.length, site,
                                                status: list.some(x => x.status === 'DOWN') ? 'DOWN' : 'UP'});
      });
      nodes.sort((a, b) => (TIER[a.role] ?? 3) - (TIER[b.role] ?? 3) || a.label.localeCompare(b.label));
      const cols = Math.max(3, Math.ceil(Math.sqrt(nodes.length) * 1.5));
      const w = cols * 96, h = Math.ceil(nodes.length / cols) * 72;
      if (x0 > 0 && x0 + w > MAXW) { x0 = 0; y0 += rowH + 120; rowH = 0; }
      els.push({data: {id: `site:${site}`, label: site, kind: 'site'}});
      nodes.forEach((n, i) => {
        const pos = positions[n.id] || {x: x0 + (i % cols) * 96, y: y0 + Math.floor(i / cols) * 72};
        positions[n.id] = pos;
        els.push({data: {...n, parent: `site:${site}`}, position: {...pos}});
      });
      x0 += w + 140; rowH = Math.max(rowH, h);
    });
    const right = Math.max(...Object.values(positions).map(p => p.x), 0) + 300;
    els.push({data: {id: 'site:services', label: 'Dịch vụ & khách hàng', kind: 'site'}});
    [...d.services].sort((a, b) => (b.customers || 0) - (a.customers || 0)).forEach((s, i) => {
      const pos = positions[s.id] || {x: right, y: i * 70};
      positions[s.id] = pos;
      const size = 26 + Math.min(34, Math.log10((s.customers || 1) + 1) * 6);
      els.push({data: {id: s.id, label: s.name, kind: 'service', customers: s.customers, criticality: s.criticality, size, parent: 'site:services'}, position: {...pos}});
    });
    const seen = new Set();
    d.links.forEach(l => {
      const s = node(l.from), t = node(l.to);
      if (!s || !t || s === t) return;
      const id = `${s}->${t}`;
      if (seen.has(id)) return;
      seen.add(id);
      els.push({data: {id, source: s, target: t, confirmed: l.confirmed ? 1 : 0}, classes: l.confirmed ? '' : 'unverified'});
    });
    return els;
  }
  const node = id => aggOf[id] || id;

  // ------------------------------------------------------------------ style
  const STYLE = [
    {selector: 'node', style: {'label': 'data(label)', 'color': '#475569', 'font-size': 8, 'text-valign': 'bottom', 'text-margin-y': 4, 'min-zoomed-font-size': 7,
      'background-color': '#ffffff', 'border-width': 1.5, 'border-color': '#94a3b8', 'width': 22, 'height': 22, 'font-family': 'JetBrains Mono, monospace',
      'transition-property': 'background-color, border-color, border-width, opacity, underlay-opacity', 'transition-duration': '350ms'}},
    {selector: 'node[kind="device"]', style: {'shape': ele => SHAPE[ele.data('role')] || 'ellipse'}},
    {selector: 'node[kind="agg"]', style: {'width': 40, 'height': 40, 'shape': 'ellipse', 'background-color': '#f1f5f9', 'border-style': 'double', 'border-width': 4,
      'font-size': 10, 'color': '#334155', 'text-valign': 'center', 'text-margin-y': 0, 'font-family': 'Inter, sans-serif'}},
    {selector: 'node[kind="site"]', style: {'shape': 'round-rectangle', 'background-color': '#ffffff', 'background-opacity': .9, 'border-width': 1, 'border-color': '#e2e8f0',
      'label': 'data(label)', 'text-valign': 'top', 'text-halign': 'center', 'text-margin-y': -6, 'color': '#64748b', 'font-size': 13, 'font-weight': 700,
      'font-family': 'Inter, sans-serif', 'padding': 26, 'text-transform': 'uppercase'}},
    {selector: 'node[kind="service"]', style: {'shape': 'round-rectangle', 'width': 'data(size)', 'height': 'data(size)', 'background-color': '#f5f3ff', 'border-color': '#8b5cf6',
      'text-valign': 'center', 'text-halign': 'right', 'text-margin-x': 8, 'text-margin-y': 0, 'font-size': 11, 'color': '#4c1d95', 'font-family': 'Inter, sans-serif',
      'text-max-width': 210, 'text-wrap': 'ellipsis'}},
    {selector: 'edge', style: {'width': 1, 'line-color': '#94a3b8', 'curve-style': 'bezier', 'opacity': .22, 'target-arrow-shape': 'none',
      'transition-property': 'line-color, width, opacity', 'transition-duration': '350ms'}},
    {selector: 'edge.unverified', style: {'line-style': 'dashed', 'line-dash-pattern': [3, 4], 'line-color': '#64748b'}},
    {selector: '.dim', style: {'opacity': .18}},
    {selector: 'node.touched', style: {'width': 34, 'height': 34, 'border-color': 'data(color)', 'border-width': 4, 'background-color': '#ffffff', 'underlay-color': 'data(color)',
      'underlay-padding': 9, 'underlay-opacity': .3, 'underlay-shape': 'ellipse', 'color': '#0f172a', 'font-size': 9, 'z-index': 20}},
    {selector: 'node.touched.pulse', style: {'underlay-opacity': .1, 'underlay-padding': 15}},
    {selector: 'node.hit-cfg', style: {'background-color': '#fef3c7', 'border-color': '#d97706', 'color': '#92400e'}},
    {selector: 'node.hit-degr', style: {'background-color': '#ffedd5', 'border-color': '#ea580c', 'color': '#9a3412', 'border-width': 3}},
    {selector: 'node[kind="device"].hit-down, node[kind="device"].hit-degr', style: {'width': 28, 'height': 28}},
    {selector: 'node.hit-down', style: {'background-color': '#ffe4e6', 'border-color': '#e11d48', 'color': '#9f1239', 'border-width': 3,
      'underlay-color': '#f43f5e', 'underlay-opacity': .25, 'underlay-padding': 8}},
    {selector: 'node.protected', style: {'border-color': '#059669', 'border-style': 'dashed', 'border-width': 3, 'background-color': '#d1fae5', 'color': '#065f46'}},
    {selector: 'node[status="DOWN"]', style: {'background-color': '#fecdd3', 'border-color': '#e11d48', 'border-width': 3, 'label': ele => `${ele.data('label')} · DOWN`,
      'color': '#be123c', 'background-image': 'none'}},
    {selector: 'node.conflict', style: {'border-color': '#ff2d55', 'border-width': 6, 'underlay-color': '#ff2d55', 'underlay-opacity': .45, 'underlay-padding': 12}},
    {selector: 'node.conflict.blink', style: {'underlay-opacity': .05, 'border-width': 3}},
    {selector: 'node.fresh', style: {'underlay-color': '#fbbf24', 'underlay-opacity': .6, 'underlay-padding': 18}},
    {selector: 'edge.flow', style: {'width': 2.6, 'line-color': 'data(color)', 'opacity': 1, 'line-style': 'dashed', 'line-dash-pattern': [7, 6], 'z-index': 10,
      'target-arrow-shape': 'triangle', 'target-arrow-color': 'data(color)', 'arrow-scale': .8}},
    {selector: 'edge.flow-down', style: {'line-color': '#e11d48', 'target-arrow-color': '#e11d48'}},
    {selector: 'edge.flow-prot', style: {'line-color': '#059669', 'target-arrow-color': '#059669', 'opacity': .8}},
    {selector: 'node:selected', style: {'overlay-color': '#38bdf8', 'overlay-opacity': .15}},
  ];

  // ------------------------------------------------------------------ highlights
  function crsInView() {
    if (!data) return [];
    return night === 'all' ? data.crs : data.crs.filter(c => c.night === night);
  }

  function colorOf(cr) {
    const list = crsInView();
    return PALETTE[Math.max(0, list.findIndex(c => c.cr_id === cr.cr_id)) % PALETTE.length];
  }

  function depthMap(cr) {
    const depth = {};
    cr.touched.forEach(id => { depth[id] = 0; });
    for (let pass = 0; pass < 10; pass++) {
      cr.affected.forEach(id => {
        const via = (cr.via[id] || []).filter(v => depth[v] !== undefined);
        if (via.length) depth[id] = Math.min(depth[id] ?? 99, 1 + Math.min(...via.map(v => depth[v])));
      });
    }
    return depth;
  }

  function clearTimers() { timers.forEach(clearTimeout); timers = []; }

  function highlight(animate = true) {
    if (!cy) return;
    clearTimers();
    const list = selected ? crsInView().filter(c => c.cr_id === selected) : crsInView();
    cy.batch(() => {
      cy.elements().removeClass('touched pulse hit-cfg hit-degr hit-down protected conflict blink flow flow-down flow-prot dim');
      cy.edges().removeData('color');
    });
    const touchedBy = {}, worst = {}, protectedIds = new Set();
    list.forEach(cr => {
      cr.touched.forEach(id => (touchedBy[node(id)] = touchedBy[node(id)] || new Set()).add(cr.cr_id));
      cr.affected.forEach(id => { const e = cr.affected_effects[id]; if (!worst[node(id)] || RANK[e] > RANK[worst[node(id)]]) worst[node(id)] = e; });
      cr.protected.forEach(id => protectedIds.add(node(id)));
    });
    // conflicts: an element reached by two CRs that the schedule says overlap
    const conflictIds = new Set();
    list.forEach(a => list.forEach(b => {
      if (a.cr_id >= b.cr_id || !a.conflicts.includes(b.cr_id)) return;
      const setA = new Set([...a.touched, ...a.affected].map(node));
      [...b.touched, ...b.affected].map(node).forEach(id => { if (setA.has(id)) conflictIds.add(id); });
    }));
    if (selected) {
      const cr = list[0];
      const keep = new Set([...(cr?.touched || []), ...(cr?.affected || []), ...(cr?.protected || []), ...Object.values(cr?.via || {}).flat()].map(node));
      cy.batch(() => cy.nodes('[kind!="site"]').forEach(n => { if (!keep.has(n.id())) n.addClass('dim'); }));
      cy.edges().forEach(e => { if (!keep.has(e.source().id()) || !keep.has(e.target().id())) e.addClass('dim'); });
    }
    const steps = [];
    list.forEach(cr => {
      const color = colorOf(cr), depth = depthMap(cr);
      cr.touched.forEach(id => steps.push({at: 0, fn: () => cy.getElementById(node(id)).data('color', color).addClass('touched')}));
      cr.affected.forEach(id => {
        const d = depth[id] ?? 1, effect = cr.affected_effects[id];
        steps.push({at: d, fn: () => {
          const target = cy.getElementById(node(id));
          if (!target.hasClass('touched')) target.addClass(EFFECT_CLASS[worst[node(id)] || effect] || 'hit-cfg');
          (cr.via[id] || []).forEach(v => cy.getElementById(`${node(v)}->${node(id)}`).data('color', color).addClass('flow' + (DISRUPTIVE.has(effect) ? ' flow-down' : '')));
        }});
      });
      cr.protected.forEach(id => steps.push({at: 2, fn: () => {
        const target = cy.getElementById(node(id));
        target.addClass('protected');
        cy.edges().filter(e => e.target().id() === node(id) && e.source().hasClass('touched')).data('color', color).addClass('flow flow-prot');
      }}));
    });
    steps.push({at: 3, fn: () => conflictIds.forEach(id => cy.getElementById(id).addClass('conflict'))});
    const delay = animate ? 520 : 0;
    steps.forEach(s => timers.push(setTimeout(() => cy.batch(s.fn), s.at * delay)));
    renderStats(list, worst, conflictIds);
  }

  // ------------------------------------------------------------------ panels
  function renderStats(list, worst, conflictIds) {
    const services = new Map();
    list.forEach(cr => cr.affected.forEach(id => {
      const s = data.services.find(x => x.id === id);
      if (s && DISRUPTIVE.has(cr.affected_effects[id])) services.set(id, s);
    }));
    const customers = [...services.values()].reduce((sum, s) => sum + (s.customers || 0), 0);
    const down = data.devices.filter(d => d.status === 'DOWN').length;
    const conflicts = new Set(list.flatMap(c => c.conflicts.filter(x => list.some(y => y.cr_id === x)).map(x => [c.cr_id, x].sort().join('|')))).size;
    $('#im-stats').innerHTML = [['CR', list.length], ['Dịch vụ có thể gián đoạn', services.size, services.size], ['Khách hàng', fmt(customers), customers],
      ['Cặp CR trùng', conflicts, conflicts], ['Thiết bị DOWN', down, down]]
      .map(([k, v, hot]) => `<div class="${hot ? 'hot' : ''}"><strong>${v}</strong><small>${esc(k)}</small></div>`).join('');
  }

  function renderNights() {
    const nights = data.nights;
    const conflictNight = new Set(data.crs.filter(c => c.conflicts.length).map(c => c.night));
    $('#im-nights').innerHTML = nights.map(n => {
      const [y, m, d] = n.date.split('-');
      return `<button type="button" class="im-night ${night === n.date ? 'active' : ''} ${conflictNight.has(n.date) ? 'has-conflict' : ''}" data-night="${n.date}">
        <strong>${d}/${m}</strong><small>${n.crs.length} CR${conflictNight.has(n.date) ? ' · trùng' : ''}</small></button>`;
    }).join('') + `<button type="button" class="im-night all ${night === 'all' ? 'active' : ''}" data-night="all"><small>Tất cả ${data.crs.length} CR (17–27/10)</small></button>`;
  }

  function renderCrs() {
    const list = crsInView();
    $('#im-crs-title').textContent = night === 'all' ? `Tất cả CR (${list.length})` : `CR trong đêm ${night.split('-').reverse().slice(0, 2).join('/')} (${list.length})`;
    $('#im-cr-list').innerHTML = list.map(cr => {
      const s = cr.summary, high = cr.warnings.filter(w => w.severity === 'HIGH').length;
      const tags = [
        s.services_disrupted ? `<span class="im-tag red">${s.services_disrupted} dịch vụ có thể gián đoạn</span>` : '',
        s.customers ? `<span class="im-tag orange">${fmt(s.customers)} KH</span>` : '',
        s.protected ? `<span class="im-tag green">${s.protected} còn dự phòng</span>` : '',
        cr.conflicts.length ? `<span class="im-tag red">Trùng ${cr.conflicts.map(x => x.slice(-6)).join(', ')}</span>` : '',
        cr.peers_down.length ? `<span class="im-tag red">Dự phòng DOWN</span>` : '',
        cr.not_found.length ? `<span class="im-tag violet">${cr.not_found.length} node không có DCIM</span>` : '',
        !high && !s.services ? '<span class="im-tag">Ảnh hưởng thấp</span>' : '',
      ].join('');
      return `<button type="button" class="im-cr ${selected === cr.cr_id ? 'active' : ''}" style="--c:${colorOf(cr)}" data-cr="${esc(cr.cr_id)}">
        <div class="im-cr-head"><b>${esc(cr.cr_id.replace('CR_NORMAL_IP_', '…'))}</b><span>${esc(cr.start_at.slice(11))}–${esc(cr.end_at.slice(11))}</span></div>
        <p>${esc(cr.title)}</p><div class="im-tags">${tags}</div></button>`;
    }).join('') || '<p class="im-muted">Không có CR trong đêm này.</p>';
  }

  function renderDetail() {
    const box = $('#im-detail');
    const cr = data.crs.find(c => c.cr_id === selected);
    if (!cr) {
      const list = crsInView();
      const pairs = list.flatMap(c => c.conflicts.filter(x => list.some(y => y.cr_id === x) && c.cr_id < x).map(x => [c.cr_id, x]));
      box.innerHTML = `<h2>${night === 'all' ? 'Toàn kỳ' : 'Đêm ' + esc(night.split('-').reverse().slice(0, 2).join('/'))}</h2>
        <p class="im-muted">Chọn một CR bên trái để phóng to vùng ảnh hưởng. Di chuột lên node để xem chi tiết.</p>
        ${pairs.length ? `<ul class="im-warn">${pairs.map(([a, b]) => `<li class="HIGH">${esc(a)} trùng giờ và cùng vùng ảnh hưởng với ${esc(b)}.</li>`).join('')}</ul>` : ''}`;
      return;
    }
    const s = cr.summary;
    box.innerHTML = `<h2>CR đang xem</h2><h3>${esc(cr.title)}</h3><div class="mono">${esc(cr.cr_id)} · ${esc(cr.start_at.replace('T', ' '))} → ${esc(cr.end_at.slice(11))}</div>
      <div class="im-kpis"><div class="${s.services_disrupted ? 'red' : ''}"><strong>${s.services}</strong><small>dịch vụ</small></div>
        <div class="${s.customers ? 'red' : ''}"><strong>${fmt(s.customers)}</strong><small>khách hàng</small></div>
        <div><strong>${s.resolved}/${s.nodes}</strong><small>node khớp DCIM</small></div></div>
      <ul class="im-warn">${cr.warnings.slice(0, 6).map(w => `<li class="${esc(w.severity)}">${esc(w.message)}</li>`).join('') || '<li>Không có cảnh báo ảnh hưởng.</li>'}</ul>
      <p><a href="/cab/?cr=${encodeURIComponent(cr.cr_id)}">Mở CR trong CAB Studio ›</a></p>`;
  }

  function focus() {
    if (!cy) return;
    const cr = data.crs.find(c => c.cr_id === selected);
    const ids = cr ? [...cr.touched, ...cr.affected, ...cr.protected].map(node) : crsInView().flatMap(c => [...c.touched, ...c.affected]).map(node);
    const eles = cy.collection(ids.map(id => cy.getElementById(id)).filter(e => e.nonempty()));
    cy.animate({fit: {eles: eles.nonempty() ? eles : cy.elements(), padding: cr ? 90 : 50}, duration: 700, easing: 'ease-in-out-cubic'});
  }

  function refresh(animate = true) {
    renderNights(); renderCrs(); renderDetail(); highlight(animate);
  }

  // ------------------------------------------------------------------ tooltip
  function tip(evt) {
    const n = evt.target, d = n.data(), box = $('#im-tip');
    if (d.kind === 'site') { box.hidden = true; return; }
    const list = crsInView();
    const ids = d.kind === 'agg' ? Object.entries(aggOf).filter(([, a]) => a === d.id).map(([id]) => id) : [d.id];
    const hits = list.filter(c => ids.some(id => c.touched.includes(id) || c.affected.includes(id) || c.protected.includes(id)));
    const dev = data.devices.find(x => x.id === d.id);
    const ha = dev ? data.ha_groups.find(g => g.members.includes(dev.id)) : null;
    box.innerHTML = `<b>${esc(d.label)}</b>
      ${d.kind === 'service' ? `<small>Dịch vụ · ${fmt(d.customers)} khách hàng · mức ${esc(d.criticality)}</small>` :
        d.kind === 'agg' ? `<small>${d.count} leaf được gom · ${esc(d.site)}</small>` :
        `<small>${esc(dev?.role || '')} · ${esc(dev?.vendor || '')} · ${esc(dev?.site || '')}${dev?.status === 'DOWN' ? ' · DOWN: ' + esc(dev.status_reason) : ''}</small>`}
      ${ha ? `<small>Cặp dự phòng: ${esc(ha.name)} (${esc(ha.members.join(', '))})</small>` : ''}
      ${hits.map(c => {
        const id = ids.find(x => c.touched.includes(x) || c.affected.includes(x) || c.protected.includes(x));
        const how = c.touched.includes(id) ? 'bị tác động trực tiếp' : c.protected.includes(id) ? 'còn dự phòng gánh' : ({NODE_UNAVAILABLE: 'gián đoạn', SERVICE_DEGRADATION: 'có thể gián đoạn', CONFIG_CHANGE: 'rủi ro cấu hình'})[c.affected_effects[id]];
        return `<small style="color:${colorOf(c)}">● ${esc(c.cr_id)}: ${esc(how)}</small>`;
      }).join('')}`;
    const p = evt.renderedPosition;
    box.style.left = `${Math.min(p.x + 16, $('.im-stage').clientWidth - 310)}px`;
    box.style.top = `${p.y + 16}px`;
    box.hidden = false;
  }

  // ------------------------------------------------------------------ live updates
  function feed(event, fresh) {
    const li = document.createElement('li');
    if (fresh) li.className = 'new';
    li.innerHTML = `<time>${new Date(event.at).toLocaleTimeString('vi-VN')} · v${event.version}</time>${esc(event.message)}`;
    $('#im-feed').prepend(li);
  }

  async function reload(event) {
    const next = await (await fetch('/api/impact-map')).json();
    const known = new Set(data.devices.map(d => d.id));
    data = next;
    const els = buildElements(data);
    cy.batch(() => {
      els.forEach(el => {
        const existing = cy.getElementById(el.data.id);
        if (existing.nonempty()) { existing.data(el.data); return; }
        const added = cy.add(el);
        if (added.isNode() && !known.has(el.data.id) && el.data.kind === 'device') {
          added.addClass('fresh');
          setTimeout(() => added.removeClass('fresh'), 4000);
        }
      });
      const keepIds = new Set(els.map(el => el.data.id));
      cy.elements().filter(e => !keepIds.has(e.id())).remove();
    });
    if (event?.device) {
      const target = cy.getElementById(node(event.device));
      if (target.nonempty() && event.kind !== 'RESET') cy.animate({center: {eles: target}, zoom: Math.max(cy.zoom(), .9), duration: 600});
    }
    refresh(false);
  }

  function connect() {
    const live = $('#im-live');
    const source = new EventSource(`/api/impact-map/stream?after=${liveVersion}`);
    source.onopen = () => { live.classList.add('on'); live.querySelector('span').textContent = 'DCIM/NMS · trực tiếp'; };
    source.onerror = () => { live.classList.remove('on'); live.querySelector('span').textContent = 'Mất kết nối, đang thử lại…'; };
    source.addEventListener('change', async msg => {
      const event = JSON.parse(msg.data);
      liveVersion = event.version;
      feed(event, true);
      live.classList.add('flash');
      setTimeout(() => live.classList.remove('flash'), 1500);
      try { await reload(event); } catch (_) { /* next event retries */ }
    });
  }

  // ------------------------------------------------------------------ boot
  async function boot() {
    let tries = 0;
    for (;;) {
      data = await (await fetch('/api/impact-map')).json();
      if (!data.available) { $('#im-loading').textContent = 'Chưa có nguồn DCIM/NIMS (AUTOCAB_DCIM_SOURCE=off).'; return; }
      if (data.crs.length || tries++ > 20) break;
      await new Promise(r => setTimeout(r, 3000));
    }
    liveVersion = data.live_version;
    const conflictNight = data.nights.find(n => data.crs.some(c => c.night === n.date && c.conflicts.length));
    const params = new URLSearchParams(location.search);
    night = params.get('night') || (conflictNight || data.nights[0] || {date: 'all'}).date;
    selected = params.get('cr') || null;
    cy = cytoscape({container: $('#im-cy'), elements: buildElements(data), style: STYLE, layout: {name: 'preset'},
                    minZoom: .15, maxZoom: 3, wheelSensitivity: .25, boxSelectionEnabled: false});
    $('#im-loading').hidden = true;
    cy.fit(cy.elements(), 40);
    cy.on('mouseover', 'node', tip);
    cy.on('mouseout', 'node', () => { $('#im-tip').hidden = true; });
    cy.on('tap', 'node[kind!="site"]', evt => {
      const id = evt.target.id();
      const raw = Object.entries(aggOf).filter(([, a]) => a === id).map(([x]) => x).concat(id);
      const cr = crsInView().find(c => raw.some(x => c.touched.includes(x)));
      if (cr) { selected = cr.cr_id; refresh(); focus(); }
    });
    cy.on('tap', evt => { if (evt.target === cy && selected) { selected = null; refresh(false); focus(); } });
    data.events.forEach(e => feed(e, false));
    refresh();
    setTimeout(focus, 400);
    let offset = 0;
    flowTimer = setInterval(() => { offset = (offset + 1.5) % 26; cy.edges('.flow').style('line-dash-offset', -offset); }, 50);
    blinkTimer = setInterval(() => { cy.nodes('.conflict').toggleClass('blink'); cy.nodes('.touched').toggleClass('pulse'); }, 650);
    if (!params.has('static')) connect();   // static=1: no live stream (screenshots, printing)
  }

  document.addEventListener('click', async ev => {
    const n = ev.target.closest('[data-night]')?.dataset.night;
    if (n) { night = n; selected = null; refresh(); focus(); return; }
    const c = ev.target.closest('[data-cr]')?.dataset.cr;
    if (c) { selected = selected === c ? null : c; refresh(); focus(); return; }
    if (ev.target.closest('[data-fit]')) { cy?.animate({fit: {eles: cy.elements(), padding: 40}, duration: 600}); return; }
    if (ev.target.closest('[data-replay]')) { highlight(true); return; }
    const sim = ev.target.closest('[data-sim]');
    if (sim) {
      sim.disabled = true;
      try {
        const res = await fetch('/api/impact-map/simulate', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CAB-Demo': '1'},
                                                             body: JSON.stringify({action: sim.dataset.sim, device: sim.dataset.device || ''})});
        if (!res.ok) feed({at: new Date().toISOString(), version: liveVersion, message: (await res.json()).detail}, true);
      } finally { sim.disabled = false; }
    }
  });
  window.addEventListener('load', () => boot().catch(err => { $('#im-loading').textContent = 'Không dựng được bản đồ: ' + err.message; }));
})();
