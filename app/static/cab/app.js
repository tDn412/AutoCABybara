'use strict';
const $ = (s) => document.querySelector(s);
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const e = escapeHtml;
const state = {crs: [], active: null, data: null, tab: 'overview', scenario: 'normal', phase: 'all', node: 'all', query: '', mopScenario: 'all', findingLimit: 100, busy: false, loading: false, request: 0};
const phaseNames = {before:'Check trước',change:'Thay đổi',rollback:'Rollback',after:'Check sau',manual:'Thủ công',unknown:'Chưa phân loại'};
const kindNames = {WRITE:'Lệnh ghi', READ_CANDIDATE:'Lệnh đọc cần kiểm tra', SESSION:'Thiết lập phiên', MANUAL:'Thủ công'};
const actionNames = {PRECHECK:'Precheck',HEALTHCHECK:'Healthcheck',AFTERCHECK:'Aftercheck',CHANGE:'Change',ROLLBACK:'Rollback',SESSION:'Thiết lập phiên',UNCLASSIFIED:'Chưa có tiền tố'};
const evidenceNames = {
  STANDARD_PREFIX:'Khớp tiền tố mô tả',
  RULE_SHEET:'Theo sheet MOP',
  RULE_ROLLBACK_COLUMN:'Theo cột Rollback',
  RULE_TASK:'Theo đầu việc',
  RULE_COMMAND_WRITE:'Fallback: lệnh ghi',
  RULE_SEQUENCE:'Fallback: vị trí trước/sau lệnh ghi',
  RULE_FALLBACK_UNRESOLVED:'Fallback: chưa suy ra được',
  MISSING:'Thiếu mô tả',
  UNRECOGNIZED_DESCRIPTION:'Mô tả chưa theo chuẩn',
};
const statusNames = {PASS:'Đạt mô phỏng',FAIL:'Không đạt mô phỏng',UNKNOWN:'Chưa đủ dữ liệu',ERROR:'Lỗi kết nối mẫu',BLOCKED:'Đã chặn',MANUAL_REVIEW:'Kiểm tra thủ công'};
const date = (v) => new Date(v).toLocaleString('vi-VN');
const badge = (name, label) => `<span class="badge ${e(name.toLowerCase())}">${e(label || name)}</span>`;

async function api(path, data) {
  const response = await fetch(path, data ? {method:'POST', headers:{'Content-Type':'application/json','X-CAB-Demo':'1'},body:JSON.stringify(data)} : {});
  const value = await response.json();
  if (!response.ok) {
    const msg = typeof value.detail === 'string' ? value.detail : (Array.isArray(value.detail) ? value.detail.map(d => d.msg || JSON.stringify(d)).join('; ') : (value.error || 'Không xử lý được yêu cầu.'));
    throw new Error(msg);
  }
  return value;
}
function error(message) {$('#global-error').textContent=message; $('#global-error').hidden=!message;}
let toastTimer;
function toast(message) {clearTimeout(toastTimer);$('#toast').textContent=message;$('#toast').hidden=false;toastTimer=setTimeout(()=>$('#toast').hidden=true,4500);}
function sidebar() {
  $('#cr-count').textContent=state.crs.length;
}
async function selectCr(id, retain=false) {
  if(state.busy) return;
  showDetailLayout();
  const request=++state.request;
  state.loading=true;state.active=id;state.data=null;
  if(!retain){state.tab='overview';state.phase='all';state.node='all';state.query='';state.mopScenario='all';state.findingLimit=100;}
  sidebar();error('');$('#export').disabled=true;window.updateReturnButton?.();$('#workspace').innerHTML='<div class="empty">Đang phân tích hồ sơ…</div>';
  try {
    const data=restoreCombinedMop(await api('/api/crs/'+encodeURIComponent(id)));
    if(request!==state.request)return;
    state.data=data;render();$('#export').disabled=false;window.updateReturnButton?.();
  } catch(err){if(request===state.request){error(err.message);$('#workspace').innerHTML='<div class="empty">Không đọc được hồ sơ. Hãy chọn lại hoặc nhập một MOP hợp lệ.</div>';}}
  finally{if(request===state.request){state.loading=false;window.updateReturnButton?.();}}
}

// The server sends the combined MOP without the lists it would repeat from data.mops (large CRs halve in size).
function restoreCombinedMop(data){
  const mop=data&&data.mop;
  if(!mop||!mop.derived_from_mops)return data;
  mop.steps=data.mops.flatMap(m=>m.steps||[]);
  mop.tasks=data.mops.flatMap(m=>m.tasks||[]);
  mop.findings=[...data.mops.flatMap(m=>m.findings||[]),...(mop.extra_findings||[])];
  delete mop.derived_from_mops;delete mop.extra_findings;
  return data;
}

async function renderLogComparisonTab(target, d) {
  target.innerHTML = `<div class="empty">Đang tải dữ liệu đối soát log Check Before…</div>`;
  try {
    const data = await api(`/api/crs/${encodeURIComponent(state.active)}/check-before-evaluations`);
    const total = data.total_steps || 0;
    const passed = data.passed_count || 0;
    const failed = data.failed_count || 0;
    const inconcl = data.inconclusive_count || 0;
    const items = data.items || [];

    const statsBar = `
      <div class="log-comp-summary">
        <div class="log-comp-stats">
          <span><strong>Tiền kiểm tra:</strong> ${total} bước Check Before</span>
          <span class="badge pass">✓ ${passed} khớp</span>
          ${failed ? `<span class="badge fail">✕ ${failed} lệch</span>` : ''}
          ${inconcl ? `<span class="badge partial">◆ ${inconcl} Cần xác nhận</span>` : ''}
        </div>
        <button class="button secondary" id="re-eval-logs">⟳ Đối soát lại bằng LLM</button>
      </div>
    `;

    if (items.length === 0) {
      target.innerHTML = `${statsBar}<div class="empty">Hồ sơ không có bước nào thuộc giai đoạn Check Before Change.</div>`;
      return;
    }

    const cardsHtml = items.map((it, idx) => {
      const v = it.verdict.toLowerCase();
      const verdictBadge = v === 'pass'
        ? '<span class="log-comp-badge pass">✓ Khớp</span>'
        : v === 'fail'
        ? '<span class="log-comp-badge fail">✕ Lệch</span>'
        : '<span class="log-comp-badge inconclusive">? Cần BO xác minh</span>';

      const evaluatorTag = it.evaluated_by ? `<small class="mono">Engine: ${e(it.evaluated_by)} · ${e(it.evaluated_at ? new Date(it.evaluated_at).toLocaleTimeString('vi-VN') : '')}</small>` : '';

      return `
        <article class="log-comp-card verdict-${v}">
          <div class="log-comp-card-head">
            <div class="log-comp-card-title">
              <strong>Bước ${idx + 1}</strong>
              <span class="badge file">${e(it.node)}</span>
              <code>${e(it.command)}</code>
            </div>
            <div>${verdictBadge}</div>
          </div>
          <div class="log-comp-grid">
            <div class="log-comp-col">
              <span class="log-comp-col-label">KẾT QUẢ MONG MUỐN (Trích từ MOP)</span>
              <div class="log-comp-expected">${e(it.expected || 'Chưa khai báo trong MOP')}</div>
            </div>
            <div class="log-comp-col">
              <span class="log-comp-col-label">LOG THỰC TẾ (Thu thập từ thiết bị)</span>
              <pre class="log-comp-output"><code>${e(it.actual_output || 'Không có log trả về.')}</code></pre>
            </div>
          </div>
          <div class="log-comp-ai-box">
            <div class="log-comp-ai-label">Nhận xét của LLM (gợi ý, cần kiểm tra):</div>
            <div class="log-comp-ai-reason">${e(it.reason || 'Chưa có phân tích.')}</div>
            ${it.evidence_quote ? `<div class="log-comp-ai-quote">Bằng chứng trích dẫn: "${e(it.evidence_quote)}"</div>` : ''}
            <div>${evaluatorTag}</div>
          </div>
        </article>
      `;
    }).join('');

    target.innerHTML = `${statsBar}<div class="log-comp-list">${cardsHtml}</div>`;

    $('#re-eval-logs')?.addEventListener('click', async () => {
      target.innerHTML = `<div class="empty">Đang chạy lại đối soát LLM…</div>`;
      try {
        await api(`/api/crs/${encodeURIComponent(state.active)}/check-before-evaluations/evaluate`);
        toast('Đã cập nhật kết quả đối soát log bằng LLM.');
        renderLogComparisonTab(target, d);
      } catch (err) {
        error(err.message);
        renderLogComparisonTab(target, d);
      }
    });
  } catch (err) {
    target.innerHTML = `<div class="empty error-box">Lỗi tải dữ liệu so sánh log: ${e(err.message)}</div>`;
  }
}

function renderAutocabLogsTab(target, d) {
  const r = (typeof autocabProgress !== 'undefined' && autocabProgress.getRun) ? autocabProgress.getRun() : {events: [], job: null};
  const events = r.events || [];
  const job = r.job || (d.autocab?.latest ? {job_id: d.autocab.latest.job_id || 'latest', status: d.autocab.latest.status} : null);
  const filter = state.logFilter || 'ALL';
  const filtered = events.filter(ev => filter === 'ALL' || ev.level === filter);

  target.innerHTML = `
    <div class="section-heading">
      <div>
        <h3>Nhật ký thẩm định AutoCAB (Live Logs)</h3>
        <p>Ghi nhận chi tiết toàn bộ các sự kiện từ các worker xử lý: kiểm tra cấu trúc MOP, quét regex linter, đối soát 10 quy tắc QĐ 1703, lan truyền tô-pô Neo4j và đối soát LLM DeepSeek.</p>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        ${badge('file', events.length + ' SỰ KIỆN')}
        ${job ? `<a class="button secondary" href="/api/crs/${encodeURIComponent(state.active)}/autocab/jobs/${encodeURIComponent(job.job_id)}/log-export" target="_blank" download>↓ Tải log</a>` : ''}
      </div>
    </div>
    <div class="filters scenario-filters" style="margin-bottom:12px;">
      <label for="log-level-filter">Mức log</label>
      <select id="log-level-filter">
        <option value="ALL" ${filter === 'ALL' ? 'selected' : ''}>Tất cả mức độ (${events.length})</option>
        <option value="INFO" ${filter === 'INFO' ? 'selected' : ''}>INFO (${events.filter(e => e.level === 'INFO').length})</option>
        <option value="WARN" ${filter === 'WARN' ? 'selected' : ''}>WARN (${events.filter(e => e.level === 'WARN').length})</option>
        <option value="ERROR" ${filter === 'ERROR' ? 'selected' : ''}>ERROR (${events.filter(e => e.level === 'ERROR').length})</option>
      </select>
    </div>
    <div class="table-wrap">
      <table class="step-table command-table">
        <thead>
          <tr>
            <th style="width:110px;">Thời gian</th>
            <th style="width:150px;">Bước thẩm định</th>
            <th style="width:80px;">Mức</th>
            <th>Nội dung sự kiện</th>
          </tr>
        </thead>
        <tbody>
          ${filtered.length ? filtered.map(ev => {
            const time = new Date(ev.timestamp).toLocaleTimeString('vi-VN');
            const stepName = ({
              INTAKE: 'Kiểm tra hồ sơ',
              POLICY: 'Quy định áp dụng',
              CAB_RULES: 'Đánh giá tuân thủ',
              MOP: 'Kiểm tra MOP',
              IMPACT: 'Phân tích ảnh hưởng',
              COORDINATION: 'Kiểm tra phối hợp',
              SUMMARY: 'Tổng hợp đánh giá',
            })[ev.step] || ev.step;
            const lvlBadge = ev.level === 'ERROR' ? badge('fail', 'ERROR') : (ev.level === 'WARN' ? badge('unknown', 'WARN') : badge('pass', 'INFO'));
            return `<tr>
              <td class="mono">${e(time)}</td>
              <td><strong>${e(stepName)}</strong></td>
              <td>${lvlBadge}</td>
              <td class="mono" style="font-size:12px;">${e(ev.message)}</td>
            </tr>`;
          }).join('') : `<tr><td colspan="4" class="empty">${events.length ? 'Không có sự kiện ở mức lọc này.' : 'Chưa có nhật ký nào. Bấm Đánh giá AutoCAB ở phía trên để chạy.'}</td></tr>`}
        </tbody>
      </table>
    </div>
  `;

  $('#log-level-filter')?.addEventListener('change', ev => {
    state.logFilter = ev.target.value;
    renderAutocabLogsTab(target, d);
  });
}
window.renderAutocabLogsTab = renderAutocabLogsTab;

function render() {
  const {cr, mop, latest} = state.data;
  const high = mop.findings.filter(f => f.severity === 'HIGH').length;
  const gnoc = state.data.gnoc || {};
  const serviceNames = [...new Set(state.data.guides.flatMap(guide => (guide.guide_fields || []).filter(field => field.label === 'Dịch vụ ảnh hưởng' && field.state === 'EXTRACTED').map(field => field.value)))];
  const reference = gnoc.source_request || ((cr.title.match(/\b(?:SR|KH|TT)[_-][A-Za-z0-9_-]+/i) || [])[0]) || 'Chưa có trong nguồn';
  const description = gnoc.description || cr.title || 'Chưa có mô tả CR';
  const cabUser = gnoc.cab_user || cr.cab_user || 'Chưa có trong nguồn';

  const tabList = [
    ['overview', 'Thông tin CR'],
    ['summary', 'Tổng quan & QĐ 1703'],
    ['review', 'Rà soát kịch bản'],
    ['nodes', `Node & ảnh hưởng (${mop.nodes.length})`],
    ['steps', `Kịch bản MOP (${mop.steps.length} bước)`],
    ['documents', `Guide thực hiện (${state.data.guides.length})`],
    ['log_comparison', 'So sánh log Check Before'],
    ['autocab_logs', 'Nhật ký thẩm định (Logs)'],
  ];

  $('#workspace').innerHTML = `
    <div class="ac-full-workspace">
      <!-- Tầng 0: Tên CR & Header Banner -->
      <section class="cr-header-banner">
        <div>
          <div class="cr-header-badge-row">
            <span class="mono cr-code-badge">${e(cr.id)}</span>
            ${badge('manual_review', cr.origin === 'LOCAL_FOLDER' ? 'GNOC: ' + (gnoc.status || cr.status) : 'CHỜ CAB XEM XÉT')}
            <span class="cr-mop-badge">▤ ${e(mop.filename)}</span>
          </div>
          <h2 class="cr-title-headline">${e(cr.title)}</h2>
        </div>
      </section>

      <!-- Tầng 1: Stepper 5 bước & Nút Đánh giá AutoCAB (1-Click) -->
      <section class="autocab-stepper-card">
        <div class="stepper-track" id="autocab-stepper"></div>
        <button class="button primary autocab-run-btn" id="autocab-run-main">
          <span>Đánh giá AutoCAB</span>
        </button>
      </section>

      <!-- Tầng 2: Tiêu chí của bước đang chọn (ẩn cho tới khi bấm một bước ở Tầng 1) -->
      <section class="autocab-stream-box" id="autocab-criteria-box" aria-label="Tiêu chí theo bước" hidden>
        <div class="stream-header-bar">
          <span class="criteria-box-title" id="stream-tab-criteria-label">Tiêu chí bước</span>
          <span class="stream-status" id="stream-status-text">Sẵn sàng đánh giá</span>
          <button class="criteria-box-close" id="autocab-criteria-close" type="button" title="Thu gọn" aria-label="Thu gọn tiêu chí">✕</button>
        </div>
        <div class="criteria-view" id="autocab-criteria-view"></div>
        <div class="ac-vresizer" role="separator" aria-orientation="horizontal" tabindex="0" aria-label="Kéo lên xuống để đổi chiều cao khung tiêu chí" title="Kéo để đổi chiều cao · nhấp đúp để đặt lại"><i></i></div>
      </section>

      <!-- Tầng 3: Tabs Full-Width -->
      <nav class="tabs" aria-label="Chi tiết hồ sơ">
        ${tabList.map(([id, label]) => `<button data-tab="${id}" class="${state.tab === id ? 'active' : ''}" aria-current="${state.tab === id ? 'page' : 'false'}">${label}</button>`).join('')}
      </nav>
      <div id="tab-content"></div>

      <!-- Hidden container for compatibility with headless test runners -->
      <div id="autocab-progress" hidden></div>
    </div>
  `;

  autocabProgress.mount();
  window.mountCrChat?.($('#workspace .ac-full-workspace'));
  $('#autocab-run-main')?.addEventListener('click', runAutocab);
  document.querySelectorAll('[data-tab]').forEach(b => b.addEventListener('click', () => {
    state.tab = b.dataset.tab;
    document.querySelectorAll('[data-tab]').forEach(t => {
      t.classList.toggle('active', t.dataset.tab === state.tab);
      t.setAttribute('aria-current', t.dataset.tab === state.tab ? 'page' : 'false');
    });
    renderTab();
  }));
  renderTab();
}

function renderTab() {
  const d=state.data, target=$('#tab-content');
  if(state.tab==='log_comparison'){renderLogComparisonTab(target,d);return;}
  if(state.tab==='autocab_logs'){renderAutocabLogsTab(target,d);return;}
  if(state.tab==='summary'&&window.renderCapOverview){window.renderCapOverview(target,d);return;}
  if(state.tab==='review'&&window.renderScenarioReview){window.renderScenarioReview(target,d);return;}
  if(state.tab==='nodes'&&window.renderBlastRadius&&d.gnoc){window.renderBlastRadius(target,d);return;}
  if(state.tab==='overview'){
    if(d.gnoc){renderBundleTab(target,d);window.mountCrBrief?.(target,d);return;}
    const mop=d.mop;
    const advisory=d.autocab?.latest;
    const high=mop.findings.filter(f=>f.severity==='HIGH').length;
    target.innerHTML=`
      <section class="cr-summary" aria-label="Thông tin chung CR">
        <div class="cr-summary-heading">
          <h3>Thông tin hồ sơ CR</h3>
          <span class="cr-summary-status">${e(d.cr.status||'Chưa có trạng thái')}</span>
        </div>
        <dl class="cr-summary-grid">
          <div><dt>Mã CR</dt><dd class="mono">${e(d.cr.id)}</dd></div>
          <div><dt>Tên file MOP</dt><dd class="mono">${e(mop.filename)}</dd></div>
          ${d.cr.creator?`<div><dt>Người tạo</dt><dd>${e(d.cr.creator)}</dd></div>`:''}
          ${d.cr.cab_user?`<div><dt>Người CAB</dt><dd>${e(d.cr.cab_user)}</dd></div>`:''}
          <div><dt>Node mạng tác động</dt><dd><strong>${mop.nodes.length}</strong> thiết bị</dd></div>
          <div><dt>Đầu việc / bước</dt><dd>${mop.tasks?.length||0} đầu việc · ${mop.steps.length} bước</dd></div>
          <div class="summary-description"><dt>Tên và mô tả CR</dt><dd><strong>${e(d.cr.title)}</strong></dd></div>
        </dl>
      </section>
      <div class="stats" style="margin-top:12px;">
        <div><span>NODE TRONG MOP</span><strong>${mop.nodes.length}<small>thiết bị</small></strong><p>Trích xuất từ file nguồn</p></div>
        <div><span>ĐẦU VIỆC / BƯỚC</span><strong>${mop.tasks?.length||0}<small>đầu việc · ${mop.steps.length} bước</small></strong><p>Kịch bản Execute</p></div>
        <div class="${high?'stat-warning':''}"><span>PHÁT HIỆN LINTER</span><strong>${mop.findings.length}<small>vấn đề</small></strong><p>${high} mức cao</p></div>
        <div><span>LAN TRUYỀN TÔ-PÔ</span><strong>${mop.nodes.length}<small>thiết bị</small></strong><p>Quorum an toàn</p></div>
      </div>
      ${advisory?`<section class="autocab-panel" style="margin-top:12px;"><div><p class="eyebrow">KẾT QUẢ THẨM ĐỊNH AUTOCAB</p><h3>Trạng thái: ${e(advisory.status)} ${advisory.stale?'· Kết quả đã cũ':''}</h3><p>${e(advisory.message||advisory.summary?.scope||'')}</p></div></section>`:''}`;
    window.mountCrBrief?.(target,d);
    return;
  }
  if(state.tab==='nodes'){
    const nodes=[...d.mop.nodes].sort((a,b)=>a.name.localeCompare(b.name));
    target.innerHTML=`<div class="section-heading"><div><h3>Node mạng tác động</h3><p>Danh sách các thiết bị chịu tác động từ kịch bản MOP.</p></div>${badge('file',nodes.length+' THIẾT BỊ')}</div><div class="table-wrap"><table class="node-table node-status-table"><thead><tr><th>Node mạng</th><th>IP quản trị</th><th>Số bước tác động</th><th>Trạng thái</th></tr></thead><tbody>${nodes.map(node=>{
      const stepCount = d.mop.steps.filter(s=>s.node===node.name).length;
      return `<tr><td><strong>${e(node.name)}</strong></td><td class="mono">${e(node.ip)||'Chưa có IP'}</td><td>${stepCount} bước</td><td>${badge('pass','Sẵn sàng')}</td></tr>`;
    }).join('')||'<tr><td colspan="4" class="empty">Không trích xuất được node từ MOP.</td></tr>'}</tbody></table></div>`;
    return;
  }
  if(state.tab==='findings'){
    const normalizedSheets=new Set((d.mop.sheets||[]).map(sheet=>sheet.trim().toLowerCase()));
    const requiredSheets=['Affected Nodes','Check Before Change','Execute','Check After Change'];
    const missingSheets=requiredSheets.filter(sheet=>!normalizedSheets.has(sheet.toLowerCase()));
    const attachments=[['MOP tác động',Boolean(d.mop.filename),d.mop.filename||'Chưa có file MOP'],['Guide',d.guides.length>0,d.guides.map(file=>file.filename).join(', ')||'Chưa có guide'],['Test dịch vụ',d.tests.length>0,d.tests.map(file=>file.filename).join(', ')||'Chưa có file test'],['Thông tin CR GNOC',Boolean(d.gnoc),d.gnoc?.source_document||'Chưa có tài liệu thông tin CR']];
    const parsed=missingSheets.length===0&&d.mop.nodes.length>0&&d.mop.steps.length>0;
    const legacy=d.mop.steps.filter(step=>String(step.classification_evidence||'').startsWith('RULE_')).length;
    const advisory=d.autocab?.latest;
    const advisoryFindings=(advisory?.findings||[]).filter(f=>f.origin!=='BO_RULE');
    const shownAdvisoryFindings=limitedFindings(advisoryFindings);
    const shownBoFindings=limitedFindings(d.mop.findings);
    const stageText=(advisory?.stages||[]).map(stage=>`${stage.stage}: ${stage.status}`).join(' · ');
    const advisoryPanel=`<section class="autocab-panel"><div><p class="eyebrow">AUTOCAB ADVISOR</p><h3>${advisory?`Kết quả ${e(advisory.status)}${advisory.stale?' · đã cũ':''}`:'Chưa có kết quả bổ sung'}</h3><p>${advisory?e(stageText):(d.autocab?.configured?'Có thể chạy lint và kiểm tra dữ liệu CAB trên đúng phiên bản hồ sơ này.':'Server BO chưa cấu hình kết nối AutoCAB advisor.')}</p></div></section>${shownAdvisoryFindings.length?`<p class="table-count">Hiển thị ${shownAdvisoryFindings.length}/${advisoryFindings.length} phát hiện AutoCAB.</p><div class="findings autocab-findings">${shownAdvisoryFindings.map(f=>`<article class="finding"><span class="finding-icon ${String(f.severity).toLowerCase()}">A</span><div><div class="finding-title"><h4>${e(f.title)}</h4>${badge(f.severity,e(f.origin))}</div><p>${e(f.detail)}</p><div class="finding-source"><code>${e((f.evidence_refs||[]).join(', ')||f.step_uid||'Snapshot')}</code>${f.step_uid?`<button class="evidence-link" data-step-uid="${e(f.step_uid)}">Xem bước nguồn</button>`:''}</div></div></article>`).join('')}</div>`:''}`;
    const allBoFindings=d.mop.findings;
    d.mop.findings=shownBoFindings;
    target.innerHTML=`<div class="section-heading"><div><h3>Kiểm tra tính đầy đủ hồ sơ</h3><p>Tóm tắt file đầu vào và khả năng parser đọc cấu trúc MOP trước khi CAB xem phát hiện chi tiết.</p></div>${badge('file','KIỂM TRA RULE-BASED')}</div><section class="completeness-grid"><article class="completeness-card"><div><h4>File của CR</h4><p>${attachments.filter(([,ok])=>ok).length}/${attachments.length} loại file đã có tại máy</p></div>${attachments.map(([label,ok,detail])=>`<div class="completeness-row"><span>${e(label)}<small>${e(detail)}</small></span>${badge(ok?'pass':'fail',ok?'Đủ':'Thiếu')}</div>`).join('')}</article><article class="completeness-card"><div><h4>Cấu trúc MOP</h4><p>${parsed?'Parser đã đọc được cấu trúc bắt buộc.':'Parser chưa có đủ cấu trúc bắt buộc.'}</p></div><div class="completeness-row"><span>Sheet bắt buộc<small>${missingSheets.length?'Thiếu: '+missingSheets.join(', '):requiredSheets.join(' · ')}</small></span>${badge(missingSheets.length?'fail':'pass',missingSheets.length?'Thiếu sheet':'Đủ sheet')}</div><div class="completeness-row"><span>Dữ liệu parser<small>${d.mop.nodes.length} node · ${d.mop.tasks?.length||0} đầu việc · ${d.mop.steps.length} bước</small></span>${badge(parsed?'pass':'fail',parsed?'Đọc được':'Chưa đọc được')}</div><div class="completeness-row"><span>Phân loại theo mô tả<small>${legacy?legacy+' bước dùng rule fallback do thiếu mô tả chuẩn':'Tất cả bước có nguồn phân loại xác định'}</small></span>${badge(legacy?'unknown':'pass',legacy?'Cần rà soát':'Đủ quy ước')}</div></article></section><div class="section-heading findings-heading"><div><h3>Những điểm cần CAB xác minh</h3><p>Phát hiện trực tiếp từ MOP. Chưa đối chiếu LLD hoặc thiết bị thực tế.</p></div>${badge('file','NGUỒN: FILE THẬT')}</div><div class="findings">${d.mop.findings.length?d.mop.findings.map(f=>`<article class="finding"><span class="finding-icon ${f.severity.toLowerCase()}">${f.severity==='HIGH'?'!':'?'}</span><div><div class="finding-title"><h4>${e(f.title)}</h4>${badge(f.severity,f.severity==='HIGH'?'Mức cao':'Cần xem xét')}</div><p>${e(f.detail)}</p><div class="finding-source"><code>${e(f.source)}</code><span>·</span><span>${e(f.node)}</span></div></div></article>`).join(''):'<div class="empty">Chưa phát hiện theo các quy tắc hiện có. Điều này không đồng nghĩa hồ sơ đã đạt CAB.</div>'}</div><div class="scope-note">Phạm vi hiện tại: lệnh ghi trong check, tham số chưa thay, ngưỡng thiếu nghĩa, node thiếu check trước và một số bất nhất next-hop cùng node/prefix/VRF. Chưa đánh giá đầy đủ cú pháp, dự phòng hoặc rollback.</div>`;
    d.mop.findings=allBoFindings;
    target.insertAdjacentHTML('afterbegin',advisoryPanel);
    if(Math.max(advisoryFindings.length,d.mop.findings.length)>state.findingLimit){
      target.insertAdjacentHTML('beforeend',`<button class="button secondary" id="more-findings">Hiển thị thêm 100 phát hiện · đang xem tối đa ${state.findingLimit}</button>`);
    }
    mountReviewTools(target);
    $('#more-findings')?.addEventListener('click',()=>{state.findingLimit+=100;renderTab();});
    document.querySelectorAll('[data-step-uid]').forEach(button=>button.addEventListener('click',()=>openEvidenceStep(button.dataset.stepUid)));
  } else if(state.tab==='steps') {
    const mops=effectiveMops(d);
    const scopedMops=selectedMops(mops);
    const scopedNodes=[...new Map(scopedMops.flatMap(mop=>mop.nodes).map(node=>[node.name,node])).values()].sort((a,b)=>a.name.localeCompare(b.name));
    target.innerHTML=`<div class="section-heading"><div><h3>Các kịch bản tác động</h3><p>Đọc Guide thực hiện trước để xác định thứ tự tác động, rồi mở từng kịch bản bên dưới.</p></div>${badge('file',mops.length+' MOP')}</div><div class="scope-note">Check Before Change và Check After Change được xác định theo sheet. Trong Execute, hệ thống ưu tiên Mô tả hành động, sau đó dùng đầu việc và rule fallback. Các bước GatePro do VIPA sinh tự động đã được loại khỏi kịch bản.</div><div class="filters scenario-filters"><label class="sr-only" for="mop-scenario">Kịch bản</label><select id="mop-scenario"><option value="all">Tất cả kịch bản theo thứ tự</option>${orderedMops(mops).map((m,index)=>`<option value="${e(m.filename)}">${String(index+1).padStart(2,'0')} · ${e(m.filename)}</option>`).join('')}</select><label class="sr-only" for="phase">Giai đoạn</label><select id="phase"><option value="all">Tất cả giai đoạn</option>${Object.entries(phaseNames).map(([v,t])=>`<option value="${v}">${t}</option>`).join('')}</select><label class="sr-only" for="node">Node</label><select id="node"><option value="all">Tất cả node trong kịch bản</option>${scopedNodes.map(n=>`<option value="${e(n.name)}">${e(n.name)} · ${e(n.ip)||'Chưa có IP'}</option>`).join('')}</select><label class="sr-only" for="search-command">Tìm lệnh</label><input id="search-command" placeholder="Tìm đầu việc, lệnh hoặc kết quả…"></div><div id="steps-table"></div>`;
    $('#phase').value=state.phase;$('#node').value=state.node;$('#search-command').value=state.query;if($('#mop-scenario'))$('#mop-scenario').value=state.mopScenario;
    $('#mop-scenario')?.addEventListener('change',ev=>{state.mopScenario=ev.target.value;state.node='all';renderTab();});
    $('#phase').addEventListener('change',ev=>{state.phase=ev.target.value;stepRows();});
    $('#node').addEventListener('change',ev=>{state.node=ev.target.value;stepRows();});
    $('#search-command').addEventListener('input',ev=>{state.query=ev.target.value;stepRows();});stepRows();
  } else if(state.tab==='realtime') {
    if(!d.latest){target.innerHTML='<div class="empty"><span class="empty-symbol">◈</span><h3>Chưa có lần chạy giả lập</h3><p>Chọn tình huống và bấm “Chạy giả lập” để xem output VIPA và trạng thái IPMS mẫu.</p></div>';return;}
    const r=d.latest;
    target.innerHTML=`<div class="section-heading"><div><h3>Trạng thái trong tình huống “${e(r.scenario_label)}”</h3><p>${e(date(r.created_at))} · Tất cả dữ liệu dưới đây là giả lập, kể cả PASS.</p></div>${badge('mock','100% MOCK')}</div><div class="result-counts">${Object.entries(r.counts).map(([s,c])=>`<div>${badge(s,statusNames[s])}<strong>${c}</strong></div>`).join('')}</div><h4 class="sub-heading">IPMS & backup mô phỏng</h4><div class="table-wrap"><table><thead><tr><th>Node</th><th>CPU</th><th>Memory</th><th>Cảnh báo mẫu</th><th>Backup mẫu</th></tr></thead><tbody>${r.metrics.map(m=>`<tr><td><strong>${e(m.name)}</strong><small>${e(m.ip)} · ${m.status==='ERROR'?'Không có dữ liệu':'MOCK'}</small></td><td>${m.cpu==null?'—':badge(m.cpu>=80?'fail':'pass',m.cpu+'%')}</td><td>${m.memory==null?'—':m.memory+'%'}</td><td>${m.status==='ERROR'?badge('error','Kết nối lỗi'):m.alarms.length?m.alarms.map(a=>`<div class="alarm">${e(a)}</div>`).join(''):'Không có trong mẫu'}</td><td>${badge(m.backup==='STALE'?'fail':'mock',{STALE:'Quá hạn · MOCK',UNKNOWN:'Chưa biết',MOCK_AVAILABLE:'Có bản mẫu'}[m.backup])}</td></tr>`).join('')}</tbody></table></div><h4 class="sub-heading">Output VIPA mô phỏng · check trước</h4><div class="outputs">${r.results.map(s=>`<details class="output"><summary><span>${badge(s.status,statusNames[s.status])}<strong>${e(s.node)}</strong><code>${e(s.command)}</code></span><span class="source-small">${e(s.source)} ▾</span></summary><div class="output-body"><p><b>Điều kiện trong MOP:</b> ${e(s.expected)||'Chưa có'}</p><p>${e(s.reason)}</p><pre>${e(s.output||'Không có output. Bước chưa chạy hoặc đã bị chặn.')}</pre></div></details>`).join('')}</div>`;
  } else if(state.tab==='documents') {
    target.innerHTML=`<div class="section-heading"><div><h3>Thông tin từ Guide</h3><p>Chỉ trích xuất các trường phục vụ CAB từ bảng Guide.</p></div>${badge(d.gnoc?'file':'unknown',d.gnoc?'CÙNG THƯ MỤC CR':'CHƯA XÁC NHẬN LIÊN KẾT')}</div>${d.guides.map(g=>`<article class="guide-card"><h4>${e(g.filename)}</h4><p class="scope-note">${e(g.notice)}</p><dl class="guide-fields">${(g.guide_fields||[]).map(field=>`<div><dt>${e(field.label)}</dt><dd>${field.value?`<p class="preserve-lines">${e(field.value)}</p>`:'<span class="guide-missing">Chưa có trong Guide</span>'}</dd></div>`).join('')}</dl>${(g.parameters||[]).length?`<details><summary>Tham số đầu vào · ${g.parameters.length} dòng</summary><div class="table-wrap"><table><thead><tr><th>Tham số</th><th>Giá trị</th><th>Thiết bị</th><th>Sở cứ</th><th>Cần bổ sung</th></tr></thead><tbody>${g.parameters.map(p=>`<tr><td>${e(p.parameter)}<small>${e(p.source_refs?.parameter||'')}</small></td><td>${e(p.value)}</td><td class="preserve-lines">${e(p.device)}</td><td>${e(p.basis)}</td><td>${p.missing_fields?.length?'Còn trường chưa điền':'Cần BO xác minh'}</td></tr>`).join('')}</tbody></table></div></details>`:''}</article>`).join('')||'<div class="empty">Chưa có guide .docx trong thư mục.</div>'}<div class="scope-note">LLD / SR / thiết kế được phê duyệt: chưa được cung cấp để đối chiếu. Mọi kết luận thiết kế cần CAB xác minh.</div>`;
  } else {
    target.innerHTML=`<div class="section-heading"><div><h3>Lịch sử thử nghiệm</h3><p>Lưu trong SQLite tại máy này; không đồng bộ đến GNOC.</p></div>${badge('mock','LOCAL ONLY')}</div><h4 class="sub-heading">Lần chạy giả lập</h4>${d.history.map(h=>`<article class="history-entry"><span class="history-dot"></span><div><strong>${e(h.scenario_label)}</strong><p>${e(date(h.created_at))} · ${e(h.id.slice(0,10))}</p></div><div>${h.stale?badge('fail','Khác phiên bản file'):badge('mock','Mô phỏng')}<small>PASS ${h.counts.PASS} · FAIL ${h.counts.FAIL} · ERROR ${h.counts.ERROR} · BLOCKED ${h.counts.BLOCKED}</small></div></article>`).join('')||'<p class="scope-note">Chưa có lần chạy.</p>'}<h4 class="sub-heading">Nhận xét CAB tại máy</h4>${d.reviews.map(r=>`<article class="review-entry"><strong>${r.decision==='NEEDS_UPDATE'?'Yêu cầu bổ sung':'Đã xem bản mô phỏng'}</strong><small>${e(date(r.created_at))} · SHA ${e(r.file_hash.slice(0,10))}${r.file_hash!==d.mop.hash?' · KHÁC PHIÊN BẢN HIỆN TẠI':''}</small><p>${e(r.note)}</p></article>`).join('')||'<p class="scope-note">Chưa lưu nhận xét.</p>'}`;
  }
}
function openEvidenceStep(uid){
  const match=effectiveMops(state.data).flatMap(mop=>mop.steps.map(step=>({mop,step}))).find(item=>item.step.uid===uid);
  if(!match)return;
  state.tab='steps';state.mopScenario=match.mop.filename;state.phase=match.step.phase||'all';state.node=match.step.node||'all';state.query=match.step.command||'';
  document.querySelectorAll('[data-tab]').forEach(tab=>{tab.classList.toggle('active',tab.dataset.tab==='steps');tab.setAttribute('aria-current',tab.dataset.tab==='steps'?'page':'false');});
  renderTab();
}
function sheetName(step) {
  if(step.source_phase==='before') return 'Check Before Change';
  if(step.source_phase==='after') return 'Check After Change';
  return 'Execute';
}
function taskName(step, sheet) {
  if(sheet==='Check Before Change') return 'Các lệnh check trước';
  if(sheet==='Check After Change') return 'Các lệnh check sau';
  return step.task_name || 'Chưa xác định đầu việc';
}
function commandTable(steps) {
  const sourceRow=step=>Number((step.source||'').match(/![A-Z]+(\d+)/)?.[1]||Number.MAX_SAFE_INTEGER);
  // execution_order is produced by the parser from the MOP workflow. Do not
  // group by classification here: a task can legitimately be precheck,
  // change, aftercheck in adjacent Excel rows. Rollback is assigned last.
  const ordered=[...steps].sort((left,right)=>(left.execution_order??sourceRow(left))-(right.execution_order??sourceRow(right))||sourceRow(left)-sourceRow(right));
  return `<div class="table-wrap"><table class="step-table command-table"><thead><tr><th>Lệnh thực hiện</th><th>Kết quả mong muốn</th><th>Phân loại</th><th>Mô tả hành động</th><th>Rule áp dụng</th></tr></thead><tbody>${ordered.map(s=>`<tr><td><code>${e(s.command)}</code><small class="${s.kind==='WRITE'?'text-warning':''}">${e(kindNames[s.kind])}</small></td><td><span class="${s.kind==='WRITE'?'text-warning':''}">${e(s.expected)||'—'}</span></td><td>${badge(s.phase||'unknown',phaseNames[s.phase]||'Chưa phân loại')}</td><td>${e(s.action)||'—'}${correctionEvidence(s)}</td><td><strong>${e(evidenceNames[s.classification_evidence]||'Chưa có rule')}</strong><small class="mono">${e(s.classification_evidence||'—')}${s.action_keyword?` · ${e(s.action_keyword)}`:''}</small></td></tr>`).join('')}</tbody></table></div>`;
}
function nodeGroups(steps) {
  const nodes=new Map();
  steps.forEach(step=>{const key=`${step.node}\u001f${step.ip||''}`;if(!nodes.has(key))nodes.set(key,{node:step.node,items:[]});nodes.get(key).items.push(step);});
  return [...nodes.values()].map(group=>[group.node,group.items]);
}
function checkSheet(title, steps) {
  const body=nodeGroups(steps).map(([node,items])=>`<details class="check-node" open><summary><span><strong>${e(node)}</strong><small>${e(items[0].ip)||'Chưa có IP quản trị'}${node==='Chung / chưa xác định'?' · cần CAB xác định node':''}</small></span><span>${items.length} lệnh check</span></summary>${commandTable(items,false)}</details>`).join('')||'<div class="empty">Không có lệnh check phù hợp bộ lọc.</div>';
  return `<details class="scenario-sheet" open><summary><span><strong>${title}</strong><small>Hiển thị cả lệnh chưa xác định node để CAB không bỏ sót bằng chứng.</small></span><span>${steps.length} lệnh</span></summary><div class="check-nodes">${body}</div></details>`;
}
function executeTasks(steps) {
  const tasks=new Map();
  steps.forEach(step=>{const key=step.task_uid||step.task_id||step.task_name||'unknown-task';if(!tasks.has(key))tasks.set(key,{name:step.task_name||'Chưa xác định đầu việc',items:[]});tasks.get(key).items.push(step);});
  const phases=['before','change','after','rollback'];
  return [...tasks.values()].map(({name:task,items:taskSteps})=>{
    const nodeHtml=nodeGroups(taskSteps).map(([node,nodeSteps])=>{
      return `<details class="execute-node" open><summary><span><strong>${e(node)}</strong><small>${e(nodeSteps[0].ip)||'Chưa có IP quản trị'}</small></span><span>${nodeSteps.length} lệnh</span></summary><div class="execute-phases">${commandTable(nodeSteps)}</div></details>`;
    }).join('');
    return `<details class="scenario-task" open><summary><span><strong>${e(task)}</strong><small>${nodeGroups(taskSteps).length} node tác động</small></span><span>${taskSteps.length} lệnh</span></summary><div class="execute-nodes">${nodeHtml}</div></details>`;
  }).join('')||'<div class="empty">Không có đầu việc Execute phù hợp bộ lọc.</div>';
}
function scenarioOrder(mop){const match=mop.filename.match(/_(\d+)_/);return match?Number(match[1]):Number.MAX_SAFE_INTEGER;}
function orderedMops(mops){return [...mops].sort((a,b)=>scenarioOrder(a)-scenarioOrder(b)||a.filename.localeCompare(b.filename));}
function selectedMops(mops){return orderedMops(mops).filter(mop=>state.mopScenario==='all'||mop.filename===state.mopScenario);}
function stepRows() {
  const selected=selectedMops(effectiveMops(state.data));
  if(scenarioIndexRequired(state.mopScenario)){
    const mops=orderedMops(selected);
    $('#steps-table').innerHTML=`<p class="table-count">${mops.length} kịch bản. Chọn một kịch bản để tải chi tiết, tránh dựng hàng nghìn dòng cùng lúc.</p><div class="scenario-index">${mops.map((mop,index)=>`<article class="scenario-card"><header><div><p class="eyebrow">KỊCH BẢN ${String(index+1).padStart(2,'0')} · THEO SỐ THỨ TỰ FILE</p><h4>${e(mop.filename)}</h4><p>${mop.steps.length} bước · ${(mop.tasks||[]).length} đầu việc · ${mop.nodes.length} node</p></div><button class="button secondary" data-open-mop="${e(mop.filename)}">Mở kịch bản</button></header></article>`).join('')}</div>`;
    document.querySelectorAll('[data-open-mop]').forEach(button=>button.addEventListener('click',()=>{state.mopScenario=button.dataset.openMop;renderTab();}));
    return;
  }
  const cards=selected.map((mop,index)=>{
    const steps=mop.steps.filter(s=>(state.phase==='all'||s.phase===state.phase)&&(state.node==='all'||s.node===state.node)&&(`${s.task_name} ${s.action} ${s.command} ${s.expected}`.toLowerCase().includes(state.query.toLowerCase())));
    const before=steps.filter(step=>step.source_phase==='before'),after=steps.filter(step=>step.source_phase==='after'),execute=steps.filter(step=>step.source_phase!=='before'&&step.source_phase!=='after');
    const taskCount=new Set(execute.map(step=>step.task_uid||step.task_id||step.task_name||'unknown-task')).size;
    return `<section class="scenario-card"><header><div><p class="eyebrow">KỊCH BẢN ${String(index+1).padStart(2,'0')} · THEO SỐ THỨ TỰ FILE</p><h4>${e(mop.filename)}</h4><p>${steps.length} bước phù hợp · ${taskCount} đầu việc Execute · ${nodeGroups(steps).length} node. Thứ tự thực hiện cuối cùng theo Guide.</p></div><span>${badge('file','MOP THẬT')}</span></header><div class="scenario-content">${checkSheet('Sheet Check Before Change',before)}<details class="scenario-sheet execute-sheet" open><summary><span><strong>Sheet Execute</strong><small>Đầu việc → node → lệnh kiểm tra trước, tác động, kiểm tra sau và rollback.</small></span><span>${execute.length} lệnh</span></summary><div class="scenario-tasks">${executeTasks(execute)}</div></details>${checkSheet('Sheet Check After Change',after)}</div></section>`;
  }).join('');
  $('#steps-table').innerHTML=`<p class="table-count">${selected.length} kịch bản đang hiển thị. Thứ tự được lấy từ số thứ tự trong tên file; CAB cần đối chiếu Guide trước khi thực hiện.</p>${cards||'<div class="empty">Không có kịch bản phù hợp bộ lọc.</div>'}`;
}
async function run() {
  if(state.busy)return;
  state.busy=true;sidebar();error('');$('#run').disabled=true;$('#run').textContent='Đang tạo kết quả…';$('#save-review').disabled=true;$('#scenario').disabled=true;
  try{
    await api(`/api/crs/${state.active}/simulate`,{scenario:state.scenario,file_hash:state.data.mop.hash});
    state.busy=false;state.tab='realtime';await selectCr(state.active,true);toast('Đã lưu kết quả giả lập. Không có lệnh nào được gửi lên mạng.');
  }catch(err){error(err.message);}
  finally{state.busy=false;sidebar();if($('#run')){$('#run').disabled=false;$('#run').textContent='▷ Chạy giả lập';$('#save-review').disabled=false;$('#scenario').disabled=false;}}
}
const autocabProgress = AutoCABProgress.create({
  context:()=>({cr:state.active,data:state.data,busy:state.busy||state.loading}),request:api,
  onComplete:async(cr,job)=>{if(state.active===cr&&!state.busy&&!state.loading&&state.data?.autocab&&!$('#workspace').hidden){if(job.advisory){state.data.autocab.latest={...job.advisory,stale:!!job.stale};renderTab();renderGates();}else{await selectCr(cr,true);}toast(job.stale?'Hồ sơ đã thay đổi; cần đánh giá lại.':'Đã lưu kết quả hỗ trợ CAB.');}}
});
async function runAutocab(){await autocabProgress.start();}
async function saveReview(ev) {
  ev.preventDefault();if(state.busy)return;state.busy=true;sidebar();$('#save-review').disabled=true;$('#run').disabled=true;error('');
  const note=$('#review-note').value;
  try{
    await api(`/api/crs/${state.active}/review`,{decision:$('#decision').value,note,file_hash:state.data.mop.hash,run_id:state.data.latest?.id||null,advisory_id:state.data.autocab?.latest?.advisory_id||null,source_revision:state.data.snapshot?.source_revision||null});
    state.busy=false;state.tab='history';await selectCr(state.active,true);toast('Đã lưu nhận xét tại máy. GNOC không được cập nhật.');
  }catch(err){error(err.message);}
  finally{state.busy=false;sidebar();if($('#save-review')){$('#save-review').disabled=false;$('#run').disabled=false;}}
}
$('#export').addEventListener('click',()=>{if(state.active&&!state.loading)window.location.href=`/api/crs/${state.active}/report`;});
window.addEventListener('load',async()=>{try{const [crs,health]=await Promise.all([api('/api/crs'),api('/api/health')]);state.crs=crs;$('#workspace-path').textContent=health.workspace;sidebar();showManagement();const params=new URLSearchParams(location.search),linked=params.get('cr');if(linked&&crs.some(c=>c.id===linked)){if(params.get('tab'))state.tab=params.get('tab');selectCr(linked,!!params.get('tab'));}}catch(err){error(err.message);$('#workspace').innerHTML='<div class="empty">Không kết nối được server cục bộ. Hãy chạy Start-CAB.ps1 rồi tải lại trang.</div>';}});

// Spotlight Search Controller (Ctrl+K)
let paletteSelectedIndex = -1;
let paletteMatches = [];

function openSearchPalette() {
  const dialog = $('#search-dialog');
  if (!dialog) return;
  const input = $('#palette-search-input');
  if (input) input.value = '';
  renderPaletteResults('');
  dialog.showModal();
  if (input) input.focus();
}

function closeSearchPalette() {
  const dialog = $('#search-dialog');
  if (dialog && dialog.open) dialog.close();
}

function renderPaletteResults(query) {
  const container = $('#palette-results');
  if (!container) return;
  const q = (query || '').trim().toLowerCase();
  paletteMatches = state.crs.filter(cr => {
    if (!q) return true;
    return (
      (cr.id && cr.id.toLowerCase().includes(q)) ||
      (cr.title && cr.title.toLowerCase().includes(q)) ||
      (cr.creator && cr.creator.toLowerCase().includes(q)) ||
      (cr.unit && cr.unit.toLowerCase().includes(q)) ||
      (cr.status && cr.status.toLowerCase().includes(q))
    );
  }).slice(0, 15);

  paletteSelectedIndex = paletteMatches.length > 0 ? 0 : -1;
  if (paletteMatches.length === 0) {
    container.innerHTML = `<div class="search-palette-empty">Không tìm thấy CR nào phù hợp với "<strong>${e(query)}</strong>"</div>`;
    return;
  }

  container.innerHTML = paletteMatches.map((cr, idx) => `
    <div class="search-palette-item ${idx === 0 ? 'selected' : ''}" data-palette-id="${e(cr.id)}">
      <div class="search-palette-item-left">
        <div class="search-palette-item-title">${e(cr.title || cr.id)}</div>
        <div class="search-palette-item-meta">
          <span class="mono">${e(cr.id)}</span>
          <span>·</span>
          <span>${e(cr.creator || 'Chưa có')}</span>
          <span>·</span>
          <span>${e(cr.unit || 'BOIP')}</span>
        </div>
      </div>
      <div>
        <span class="badge ${cr.origin === 'LOCAL_FOLDER' ? 'file' : 'manual_review'}">${e(cr.status || 'Chờ CAB')}</span>
      </div>
    </div>
  `).join('');

  container.querySelectorAll('.search-palette-item').forEach(item => {
    item.addEventListener('click', () => {
      const crId = item.dataset.paletteId;
      closeSearchPalette();
      selectCr(crId);
    });
  });
}

function updatePaletteSelection() {
  const items = document.querySelectorAll('.search-palette-item');
  items.forEach((item, idx) => {
    item.classList.toggle('selected', idx === paletteSelectedIndex);
    if (idx === paletteSelectedIndex) {
      item.scrollIntoView({ block: 'nearest' });
    }
  });
}

const globalSearchBtn = $('#global-search-btn');
if (globalSearchBtn) globalSearchBtn.addEventListener('click', openSearchPalette);
const closeSearchBtn = $('#close-search-dialog');
if (closeSearchBtn) closeSearchBtn.addEventListener('click', closeSearchPalette);

window.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    const dialog = $('#search-dialog');
    if (dialog && dialog.open) {
      closeSearchPalette();
    } else {
      openSearchPalette();
    }
  }
});

const paletteInput = $('#palette-search-input');
if (paletteInput) {
  paletteInput.addEventListener('input', (e) => {
    renderPaletteResults(e.target.value);
  });
  paletteInput.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (paletteMatches.length > 0) {
        paletteSelectedIndex = (paletteSelectedIndex + 1) % paletteMatches.length;
        updatePaletteSelection();
      }
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (paletteMatches.length > 0) {
        paletteSelectedIndex = (paletteSelectedIndex - 1 + paletteMatches.length) % paletteMatches.length;
        updatePaletteSelection();
      }
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (paletteSelectedIndex >= 0 && paletteSelectedIndex < paletteMatches.length) {
        const crId = paletteMatches[paletteSelectedIndex].id;
        closeSearchPalette();
        selectCr(crId);
      }
    }
  });
}
