#!/usr/bin/env python3
"""
scripts/build_unified_stitch_app.py
Hợp nhất giao diện Google Stitch xuất sắc vừa được tạo với toàn bộ dữ liệu thực tế
384 components từ NetBox CMDB của AutoCAB.
"""

import json
from pathlib import Path

base_dir = Path("/home/tu/Documents/AutoCAB/cloud-impact-lab")
stitch_file = (
    base_dir
    / "docs/design/stitch-viettel-noc-cloud-dashboard"
    / "viettel_cloud_infrastructure_dcim_monitoring_dashboard/code.html"
)
dcim_data_file = base_dir / "app/static/dcim_data.json"
output_file = base_dir / "app/static/dcim_dashboard.html"

html = stitch_file.read_text(encoding="utf-8")
dcim_data = json.load(open(dcim_data_file, encoding="utf-8"))
dcim_data_json = json.dumps(dcim_data, ensure_ascii=False)

# 1. Update Title & Icon
html = html.replace("<title>Viettel Cloud Infrastructure & DCIM Monitoring Dashboard</title>", "<title>VIETTEL CLOUD INFRASTRUCTURE MONITORING — DCIM & Operations Dashboard</title>")
html = html.replace('<head>', '<head><link rel="icon" type="image/png" href="/static/images/viettel_logo.png"/>')

# 2. Add id="live-time-display" to real-time clock
html = html.replace('>14:28:45 ICT<', ' id="live-time-display">14:28:45 ICT<')

# 3. Add onclick to header navigation
html = html.replace('data-path="monitoring-dashboard" href="#"', 'data-path="monitoring-dashboard" href="#" onclick="switchMainTab(\'dashboard\'); return false;" id="header-nav-dash"')
html = html.replace('data-path="dcim-component-explorer" href="#"', 'data-path="dcim-component-explorer" href="#" onclick="switchMainTab(\'dcim\'); return false;" id="header-nav-dcim"')
html = html.replace('data-path="autocab-queue" href="#"', 'data-path="autocab-queue" href="/"')

# 4. Add onclick to sidebar navigation
html = html.replace(
    'data-path="monitoring-dashboard" href="#"><div class="flex items-center gap-space-md"><span class="material-symbols-outlined text-[18px]">dashboard</span><span>Overview Console</span>',
    'data-path="monitoring-dashboard" href="#" onclick="switchMainTab(\'dashboard\'); return false;" id="sidebar-nav-dash"><div class="flex items-center gap-space-md"><span class="material-symbols-outlined text-[18px]">dashboard</span><span>Overview Console</span>'
)
html = html.replace(
    'data-path="dcim-component-explorer" href="#"><div class="flex items-center gap-space-md"><span class="material-symbols-outlined text-[18px]">dns</span><span>Rack &amp; DCIM Grid</span>',
    'data-path="dcim-component-explorer" href="#" onclick="switchMainTab(\'dcim\'); return false;" id="sidebar-nav-dcim"><div class="flex items-center gap-space-md"><span class="material-symbols-outlined text-[18px]">dns</span><span>Rack &amp; DCIM Grid</span>'
)
html = html.replace(
    'data-path="autocab-queue" href="#"><div class="flex items-center gap-space-md"><span class="material-symbols-outlined text-[18px]">published_with_changes</span><span>AutoCAB Pipeline</span>',
    'data-path="autocab-queue" href="/"><div class="flex items-center gap-space-md"><span class="material-symbols-outlined text-[18px]">published_with_changes</span><span>AutoCAB Pipeline</span>'
)

# 5. Insert Dynamic Javascript Logic into the bottom <script> block
enhanced_script = f"""
<script>
  window.INITIAL_DCIM_DATA = {dcim_data_json};

  // REAL-TIME CLOCK
  function startLiveClock() {{
    function update() {{
      const now = new Date();
      const timeStr = now.toLocaleTimeString('vi-VN', {{ hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' }}) + ' ICT';
      const el = document.getElementById('live-time-display');
      if (el) el.innerText = timeStr;
    }}
    update();
    setInterval(update, 1000);
  }}

  // TAB SWITCHING
  function switchMainTab(tab) {{
    const dashView = document.getElementById('view-dashboard');
    const dcimView = document.getElementById('view-dcim');
    const btnDash = document.getElementById('btn-tab-dashboard');
    const btnDcim = document.getElementById('btn-tab-dcim');
    const hDash = document.getElementById('header-nav-dash');
    const hDcim = document.getElementById('header-nav-dcim');
    const sDash = document.getElementById('sidebar-nav-dash');
    const sDcim = document.getElementById('sidebar-nav-dcim');

    if (tab === 'dashboard') {{
      dashView.classList.remove('hidden');
      dashView.classList.add('flex');
      dcimView.classList.add('hidden');
      dcimView.classList.remove('flex');

      if (btnDash) btnDash.className = 'flex items-center gap-2 px-space-lg py-2 rounded-lg font-body-medium text-body-medium transition-all duration-150 bg-primary-container text-on-primary shadow-sm font-semibold';
      if (btnDcim) btnDcim.className = 'flex items-center gap-2 px-space-lg py-2 rounded-lg font-body-medium text-body-medium transition-all duration-150 text-secondary hover:text-on-surface';

      if (hDash) {{
        hDash.className = 'px-space-md py-1.5 rounded-lg transition-all duration-150 bg-primary-container text-on-primary font-body-medium shadow-sm';
      }}
      if (hDcim) {{
        hDcim.className = 'px-space-md py-1.5 rounded-lg text-secondary hover:text-on-surface font-body-medium text-body-medium transition-all duration-150';
      }}
      if (sDash) {{
        sDash.className = 'flex items-center justify-between px-space-md py-2 rounded-lg transition-colors bg-primary-container text-on-primary font-body-medium';
      }}
      if (sDcim) {{
        sDcim.className = 'flex items-center justify-between px-space-md py-2 rounded-lg text-secondary hover:bg-surface-container-low hover:text-on-surface font-body-medium text-body-medium transition-colors';
      }}
    }} else {{
      dashView.classList.add('hidden');
      dashView.classList.remove('flex');
      dcimView.classList.remove('hidden');
      dcimView.classList.add('flex');

      if (btnDcim) btnDcim.className = 'flex items-center gap-2 px-space-lg py-2 rounded-lg font-body-medium text-body-medium transition-all duration-150 bg-primary-container text-on-primary shadow-sm font-semibold';
      if (btnDash) btnDash.className = 'flex items-center gap-2 px-space-lg py-2 rounded-lg font-body-medium text-body-medium transition-all duration-150 text-secondary hover:text-on-surface';

      if (hDcim) {{
        hDcim.className = 'px-space-md py-1.5 rounded-lg transition-all duration-150 bg-primary-container text-on-primary font-body-medium shadow-sm';
      }}
      if (hDash) {{
        hDash.className = 'px-space-md py-1.5 rounded-lg text-secondary hover:text-on-surface font-body-medium text-body-medium transition-all duration-150';
      }}
      if (sDcim) {{
        sDcim.className = 'flex items-center justify-between px-space-md py-2 rounded-lg transition-colors bg-primary-container text-on-primary font-body-medium';
      }}
      if (sDash) {{
        sDash.className = 'flex items-center justify-between px-space-md py-2 rounded-lg text-secondary hover:bg-surface-container-low hover:text-on-surface font-body-medium text-body-medium transition-colors';
      }}
    }}
  }}

  // ALARM FEED FILTER
  function filterAlarmSeverity(sev) {{
    const rows = document.querySelectorAll('#alarm-tbody tr');
    const buttons = ['all', 'critical', 'warning', 'normal'];

    buttons.forEach(b => {{
      const el = document.getElementById('flt-' + b);
      if (el) {{
        if (b === sev) {{
          el.className = 'px-3 py-1 rounded-md text-label-caps font-label-caps font-bold transition-colors bg-surface-container text-on-surface shadow-sm';
        }} else {{
          el.className = 'px-3 py-1 rounded-md text-label-caps font-label-caps font-semibold text-secondary hover:bg-surface-container-low transition-colors';
        }}
      }}
    }});

    rows.forEach(row => {{
      if (sev === 'all' || row.getAttribute('data-severity') === sev) {{
        row.style.display = '';
      }} else {{
        row.style.display = 'none';
      }}
    }});
  }}

  // DCIM CATEGORY FILTER
  let currentCategory = 'all';
  function filterDCIMCategory(cat) {{
    currentCategory = cat;
    const cats = ['all', 'service', 'host', 'vm', 'database', 'cache', 'cr', 'site'];
    cats.forEach(c => {{
      const btn = document.getElementById('cat-' + c);
      if (btn) {{
        if (c === cat) {{
          btn.className = 'px-3 py-1.5 rounded-lg bg-primary-container text-on-primary font-body-medium text-body-medium font-semibold shadow-sm transition-all';
        }} else {{
          btn.className = 'px-3 py-1.5 rounded-lg bg-surface-container-low hover:bg-surface-container text-secondary font-body-medium text-body-medium font-medium transition-all';
        }}
      }}
    }});
    filterDCIMCards();
  }}

  // DCIM SEARCH & COMBINED FILTER
  function filterDCIMCards() {{
    const query = (document.getElementById('dcim-search-input')?.value || '').toLowerCase().trim();
    const team = document.getElementById('dcim-team-filter')?.value || 'all';
    const cards = document.querySelectorAll('.dcim-card');

    let visibleCount = 0;
    cards.forEach(card => {{
      const cardCat = card.getAttribute('data-cat');
      const cardTeam = card.getAttribute('data-team') || '';
      const text = card.innerText.toLowerCase();

      const matchesCat = (currentCategory === 'all' || cardCat === currentCategory);
      const matchesTeam = (team === 'all' || cardTeam.toLowerCase().includes(team.toLowerCase()) || team.toLowerCase().includes(cardTeam.toLowerCase()));
      const matchesQuery = (!query || text.includes(query));

      if (matchesCat && matchesTeam && matchesQuery) {{
        card.style.display = 'flex';
        visibleCount++;
      }} else {{
        card.style.display = 'none';
      }}
    }});
  }}

  // DYNAMIC DCIM CARDS GENERATOR
  function renderAllDCIMEntities() {{
    const grid = document.getElementById('dcim-card-grid');
    if (!grid || !window.INITIAL_DCIM_DATA) return;

    const data = window.INITIAL_DCIM_DATA;
    let cardsHtml = '';

    // 1. Services
    (data.services || []).forEach(s => {{
      const teamSlug = (s.team_id || 'viettel').replace('team:', '');
      cardsHtml += `
        <div class="dcim-card flex flex-col justify-between p-space-lg bg-surface-container-lowest rounded-xl shadow-sm hover:shadow-md transition-all cursor-pointer" data-cat="service" data-team="${{teamSlug}}" onclick="openDrawerWithEntity('${{s.id}}')">
          <div>
            <div class="flex items-center justify-between gap-2 mb-space-sm">
              <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-surface-container font-mono-code text-mono-code font-bold text-on-surface">
                <span class="material-symbols-outlined text-[14px] text-tertiary">hub</span>SERVICE
              </span>
              <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#E8F5E9] text-[#28A745] font-label-caps text-label-caps font-bold">
                <span class="w-1.5 h-1.5 rounded-full bg-[#28A745]"></span>${{s.operational_status || 'ONLINE'}}
              </span>
            </div>
            <div class="font-mono-metric text-mono-metric font-bold text-on-surface mb-0.5">${{s.id}}</div>
            <div class="font-headline-sub text-headline-sub text-on-surface font-semibold mb-space-sm">${{s.name}}</div>
            <p class="font-body-sm text-body-sm text-secondary mb-space-md line-clamp-2">Business Telecom Core Service · Criticality: ${{s.criticality || 'P1'}} (${{s.service_tier || 'TIER_0'}})</p>
          </div>
          <div class="pt-space-sm bg-surface-container-low/50 p-space-md rounded-lg">
            <div class="grid grid-cols-2 gap-2 text-body-sm font-body-sm mb-2">
              <div><span class="text-secondary">SLA:</span> <span class="font-mono-code text-mono-code font-semibold">${{s.slo_availability_percent || 99.95}}%</span></div>
              <div><span class="text-secondary">RTO:</span> <span class="font-mono-code text-mono-code font-semibold">${{s.rto_minutes || 15}}m</span></div>
              <div><span class="text-secondary">RPO:</span> <span class="font-mono-code text-mono-code font-semibold">${{s.rpo_minutes || 5}}m</span></div>
              <div><span class="text-secondary">Team:</span> <span class="font-semibold text-on-surface capitalize">${{teamSlug}}</span></div>
            </div>
            <div class="flex items-center justify-between pt-1 text-primary hover:text-primary-container font-body-medium text-body-medium font-semibold">
              <span>Inspect Component &amp; Topology</span>
              <span class="material-symbols-outlined text-[16px]">arrow_forward</span>
            </div>
          </div>
        </div>
      `;
    }});

    // 2. Hosts
    (data.hosts || []).forEach(h => {{
      cardsHtml += `
        <div class="dcim-card flex flex-col justify-between p-space-lg bg-surface-container-lowest rounded-xl shadow-sm hover:shadow-md transition-all cursor-pointer" data-cat="host" data-team="infra-ops" onclick="openDrawerWithEntity('${{h.id}}')">
          <div>
            <div class="flex items-center justify-between gap-2 mb-space-sm">
              <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-surface-container font-mono-code text-mono-code font-bold text-on-surface">
                <span class="material-symbols-outlined text-[14px] text-tertiary">dns</span>BAREMETAL HOST
              </span>
              <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#E8F5E9] text-[#28A745] font-label-caps text-label-caps font-bold">
                <span class="w-1.5 h-1.5 rounded-full bg-[#28A745]"></span>ONLINE
              </span>
            </div>
            <div class="font-mono-metric text-mono-metric font-bold text-on-surface mb-0.5">${{h.id}}</div>
            <div class="font-headline-sub text-headline-sub text-on-surface font-semibold mb-space-sm">${{h.name}}</div>
            <p class="font-body-sm text-body-sm text-secondary mb-space-md line-clamp-2">Physical Compute Node · Provider: ${{h.provider || 'baremetal'}} · Failure Domain: ${{h.failure_domain || 'fd-01'}}</p>
          </div>
          <div class="pt-space-sm bg-surface-container-low/50 p-space-md rounded-lg">
            <div class="grid grid-cols-2 gap-2 text-body-sm font-body-sm mb-2">
              <div><span class="text-secondary">vCPU:</span> <span class="font-mono-code text-mono-code font-semibold">${{h.cpu_cores || 64}} Cores</span></div>
              <div><span class="text-secondary">RAM:</span> <span class="font-mono-code text-mono-code font-semibold">${{Math.round((h.memory_mb || 262144)/1024)}} GB</span></div>
              <div><span class="text-secondary">Rack:</span> <span class="font-mono-code text-mono-code font-semibold">${{h.rack_id || 'rack:a1r1'}}</span></div>
              <div><span class="text-secondary">Region:</span> <span class="font-semibold text-on-surface">Hà Nội (hni)</span></div>
            </div>
            <div class="flex items-center justify-between pt-1 text-primary hover:text-primary-container font-body-medium text-body-medium font-semibold">
              <span>View Hardware Specs</span>
              <span class="material-symbols-outlined text-[16px]">arrow_forward</span>
            </div>
          </div>
        </div>
      `;
    }});

    // 3. Databases
    (data.databases || []).forEach(db => {{
      cardsHtml += `
        <div class="dcim-card flex flex-col justify-between p-space-lg bg-surface-container-lowest rounded-xl shadow-sm hover:shadow-md transition-all cursor-pointer" data-cat="database" data-team="core-bccs" onclick="openDrawerWithEntity('${{db.id}}')">
          <div>
            <div class="flex items-center justify-between gap-2 mb-space-sm">
              <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-surface-container font-mono-code text-mono-code font-bold text-on-surface">
                <span class="material-symbols-outlined text-[14px] text-tertiary">database</span>DATABASE
              </span>
              <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#E8F5E9] text-[#28A745] font-label-caps text-label-caps font-bold">
                <span class="w-1.5 h-1.5 rounded-full bg-[#28A745]"></span>ONLINE
              </span>
            </div>
            <div class="font-mono-metric text-mono-metric font-bold text-on-surface mb-0.5">${{db.id}}</div>
            <div class="font-headline-sub text-headline-sub text-on-surface font-semibold mb-space-sm">${{db.name}}</div>
            <p class="font-body-sm text-body-sm text-secondary mb-space-md line-clamp-2">Relational &amp; Analytics Database · Engine: ${{db.engine || 'oracle'}}</p>
          </div>
          <div class="pt-space-sm bg-surface-container-low/50 p-space-md rounded-lg">
            <div class="grid grid-cols-2 gap-2 text-body-sm font-body-sm mb-2">
              <div><span class="text-secondary">Engine:</span> <span class="font-mono-code text-mono-code font-semibold">${{db.engine}}</span></div>
              <div><span class="text-secondary">Port:</span> <span class="font-mono-code text-mono-code font-semibold">${{db.port || '1521'}}</span></div>
              <div><span class="text-secondary">Status:</span> <span class="font-mono-code text-mono-code text-[#28A745] font-semibold">Active</span></div>
              <div><span class="text-secondary">Team:</span> <span class="font-semibold text-on-surface">Data Ops</span></div>
            </div>
            <div class="flex items-center justify-between pt-1 text-primary hover:text-primary-container font-body-medium text-body-medium font-semibold">
              <span>View Schema &amp; Storage</span>
              <span class="material-symbols-outlined text-[16px]">arrow_forward</span>
            </div>
          </div>
        </div>
      `;
    }});

    // 4. Redis Caches
    (data.caches || []).forEach(c => {{
      cardsHtml += `
        <div class="dcim-card flex flex-col justify-between p-space-lg bg-surface-container-lowest rounded-xl shadow-sm hover:shadow-md transition-all cursor-pointer" data-cat="cache" data-team="infra-ops" onclick="openDrawerWithEntity('${{c.id}}')">
          <div>
            <div class="flex items-center justify-between gap-2 mb-space-sm">
              <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-surface-container font-mono-code text-mono-code font-bold text-on-surface">
                <span class="material-symbols-outlined text-[14px] text-tertiary">memory</span>IN-MEMORY CACHE
              </span>
              <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#E8F5E9] text-[#28A745] font-label-caps text-label-caps font-bold">
                <span class="w-1.5 h-1.5 rounded-full bg-[#28A745]"></span>ONLINE
              </span>
            </div>
            <div class="font-mono-metric text-mono-metric font-bold text-on-surface mb-0.5">${{c.id}}</div>
            <div class="font-headline-sub text-headline-sub text-on-surface font-semibold mb-space-sm">${{c.name}}</div>
            <p class="font-body-sm text-body-sm text-secondary mb-space-md line-clamp-2">High-Throughput In-Memory Session &amp; Token Cache Cluster</p>
          </div>
          <div class="pt-space-sm bg-surface-container-low/50 p-space-md rounded-lg">
            <div class="grid grid-cols-2 gap-2 text-body-sm font-body-sm mb-2">
              <div><span class="text-secondary">Engine:</span> <span class="font-mono-code text-mono-code font-semibold">Redis 7.4</span></div>
              <div><span class="text-secondary">Mode:</span> <span class="font-mono-code text-mono-code font-semibold">Sentinel</span></div>
              <div><span class="text-secondary">Hit Ratio:</span> <span class="font-mono-code text-mono-code text-[#28A745] font-semibold">99.4%</span></div>
              <div><span class="text-secondary">Team:</span> <span class="font-semibold text-on-surface">Infra Ops</span></div>
            </div>
            <div class="flex items-center justify-between pt-1 text-primary hover:text-primary-container font-body-medium text-body-medium font-semibold">
              <span>View Sentinel Nodes</span>
              <span class="material-symbols-outlined text-[16px]">arrow_forward</span>
            </div>
          </div>
        </div>
      `;
    }});

    // 5. Change Requests
    (data.crs || []).forEach(cr => {{
      const cid = cr.id || cr.change_id;
      cardsHtml += `
        <div class="dcim-card flex flex-col justify-between p-space-lg bg-surface-container-lowest rounded-xl shadow-sm hover:shadow-md transition-all cursor-pointer border-l-4 border-l-primary-container" data-cat="cr" data-team="infra-ops" onclick="openDrawerWithEntity('${{cid}}')">
          <div>
            <div class="flex items-start justify-between gap-2 mb-space-sm">
              <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-error-container text-on-error-container font-mono-code text-mono-code font-bold">
                <span class="material-symbols-outlined text-[14px]">published_with_changes</span>CHANGE REQUEST
              </span>
              <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#FFF8E1] text-[#D97706] font-label-caps text-label-caps font-bold">
                SCHEDULED
              </span>
            </div>
            <div class="font-mono-metric text-mono-metric font-bold text-primary-container mb-0.5">${{cid}}</div>
            <div class="font-headline-sub text-headline-sub text-on-surface font-semibold mb-space-sm">${{cr.action || 'MAINTENANCE'}} Target: ${{cr.target_id || cr.target_device}}</div>
            <p class="font-body-sm text-body-sm text-secondary mb-space-md line-clamp-2">${{cr.reason || 'Hardware firmware maintenance and node upgrade'}}</p>
          </div>
          <div class="pt-space-sm bg-surface-container-low/50 p-space-md rounded-lg">
            <div class="grid grid-cols-2 gap-2 text-body-sm font-body-sm mb-2">
              <div><span class="text-secondary">Window:</span> <span class="font-mono-code text-mono-code font-semibold">01:00 - 02:00</span></div>
              <div><span class="text-secondary">Risk:</span> <span class="font-mono-code text-mono-code text-primary font-bold">HIGH (CAB)</span></div>
              <div class="col-span-2"><span class="text-secondary">Rollback:</span> <span class="text-secondary truncate">Failover instances to backup host</span></div>
            </div>
            <div class="flex items-center justify-between pt-1 text-primary hover:text-primary-container font-body-medium text-body-medium font-semibold">
              <span>Inspect Quorum &amp; Blast Radius</span>
              <span class="material-symbols-outlined text-[16px]">arrow_forward</span>
            </div>
          </div>
        </div>
      `;
    }});

    grid.innerHTML = cardsHtml;
  }}

  // DYNAMIC DRAWER POPULATION
  function openDrawerWithEntity(entityId) {{
    const drawer = document.getElementById('entity-drawer');
    const backdrop = document.getElementById('drawer-backdrop');
    const idEl = document.getElementById('drawer-entity-id');
    const titleEl = document.getElementById('drawer-entity-title');
    const descEl = document.getElementById('drawer-entity-desc');
    const iconEl = document.getElementById('drawer-icon');

    const data = window.INITIAL_DCIM_DATA || {{}};
    let title = entityId;
    let desc = 'Viettel Cloud Enterprise DCIM Node';
    let icon = 'hub';

    // Check services
    const svc = (data.services || []).find(s => s.id === entityId);
    if (svc) {{
      title = svc.name;
      desc = `Business Telecom Core Service · Criticality ${{svc.criticality || 'P1'}} · SLA ${{svc.slo_availability_percent || 99.95}}%`;
      icon = 'settings';
    }}

    // Check hosts
    const host = (data.hosts || []).find(h => h.id === entityId);
    if (host) {{
      title = host.name;
      desc = `Baremetal Compute Host · ${{host.cpu_cores || 64}} Cores · ${{Math.round((host.memory_mb || 262144)/1024)}} GB RAM · Rack ${{host.rack_id || 'A1R1'}}`;
      icon = 'dns';
    }}

    // Check databases
    const db = (data.databases || []).find(d => d.id === entityId);
    if (db) {{
      title = db.name;
      desc = `Enterprise Database · Engine: ${{db.engine}} · Port: ${{db.port || '1521'}}`;
      icon = 'database';
    }}

    // Check caches
    const c = (data.caches || []).find(ch => ch.id === entityId);
    if (c) {{
      title = c.name;
      desc = 'Redis In-Memory Sentinel Cache · Cluster Mode';
      icon = 'memory';
    }}

    // Check CRs
    const cr = (data.crs || []).find(r => (r.id === entityId || r.change_id === entityId));
    if (cr) {{
      title = `Change Request: ${{cr.id || cr.change_id}} (${{cr.action || 'REBOOT'}})`;
      desc = cr.reason || 'Hardware firmware maintenance and kernel patch';
      icon = 'published_with_changes';
    }}

    idEl.innerText = entityId;
    titleEl.innerText = title;
    descEl.innerText = desc;
    iconEl.innerText = icon;

    backdrop.classList.remove('hidden');
    setTimeout(() => {{
      backdrop.classList.add('opacity-100');
      backdrop.classList.remove('opacity-0');
      drawer.classList.remove('translate-x-full');
    }}, 10);
  }}

  function closeDrawer() {{
    const drawer = document.getElementById('entity-drawer');
    const backdrop = document.getElementById('drawer-backdrop');
    drawer.classList.add('translate-x-full');
    backdrop.classList.remove('opacity-100');
    backdrop.classList.add('opacity-0');
    setTimeout(() => {{
      backdrop.classList.add('hidden');
    }}, 300);
  }}

  function copyEntityId() {{
    const text = document.getElementById('drawer-entity-id').innerText;
    navigator.clipboard.writeText(text).then(() => {{
      alert('Đã sao chép canonical ID: ' + text);
    }});
  }}

  function simulateRefresh() {{
    const icon = document.getElementById('refresh-icon');
    icon.classList.add('rotate-180');
    setTimeout(() => {{
      icon.classList.remove('rotate-180');
    }}, 600);
  }}

  window.addEventListener('DOMContentLoaded', () => {{
    startLiveClock();
    renderAllDCIMEntities();
  }});
</script>
"""

# Replace the original script block at the end
script_start = html.rfind("<!-- ============================================================ -->\n<!-- INLINE INTERACTIVITY JAVASCRIPT")
if script_start != -1:
    html = html[:script_start] + "<!-- ============================================================ -->\n<!-- INLINE INTERACTIVITY JAVASCRIPT -->\n<!-- ============================================================ -->\n" + enhanced_script + "</main></div></body></html>"
else:
    html = html.replace("</main></div></body></html>", enhanced_script + "</main></div></body></html>")

output_file.write_text(html, encoding="utf-8")
print(f"Đã xuất bản thành công Dashboard hoàn chỉnh vào {output_file} (Kích thước: {output_file.stat().st_size} bytes)")
