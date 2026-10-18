'use strict';
// 5W1H brief of the GNOC general information (top of "Thông tin CR"). The BO pastes the GNOC description and
// fields once per CR; the server cuts the 5W1H sections, checks them against the CR and optionally lets the LLM
// shorten each section (every sentence must quote its source, otherwise the rule-based text stays).
(function () {
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const LLM = {PENDING: 'AI đang tóm tắt…', COMPLETE: 'AI tóm tắt · có dẫn chứng', FAILED: 'Bản theo quy tắc (AI lỗi)',
               UNAVAILABLE: 'Bản theo quy tắc', NOT_REQUESTED: 'Bản theo quy tắc'};
  // Section key -> Vietnamese label and the numbered item of the GNOC description template it comes from.
  const SECTIONS = {
    what: ['Nội dung', '1. Nội dung công việc'], why: ['Lý do', '2. Nguyên nhân phát sinh'],
    when: ['Thời gian', '3. Thời gian thực hiện'], where: ['Phạm vi', '4. Phạm vi / phần tử mạng'],
    who: ['Nhân sự', '5. Người yêu cầu, người thực hiện'], how: ['Cách thực hiện', '6. Cách thức thực hiện'],
  };
  let pollTimer = null;
  const base = cr => `/api/crs/${encodeURIComponent(cr)}`;

  function field(fact) {
    const i = fact.indexOf(':');
    return i < 0 ? `<li>${esc(fact)}</li>` : `<li><span>${esc(fact.slice(0, i))}</span>${esc(fact.slice(i + 1).trim())}</li>`;
  }

  function section(s, origin) {
    const [label, item] = SECTIONS[s.key] || [s.label, ''];
    const missing = s.state === 'MISSING';
    const ai = s.state === 'CONDENSED';
    const blocks = [];
    if ((s.quotes || []).length) blocks.push(`<div class="brief-src"><h5>AI trích dẫn từ mô tả</h5>${s.quotes.map(q => `<blockquote>${esc(q)}</blockquote>`).join('')}</div>`);
    if ((s.sources || []).length) blocks.push(`<div class="brief-src"><h5>Nguyên văn · ${esc(origin)} · mục ${esc(item)}</h5><blockquote>${s.sources.map(esc).join('<br>')}</blockquote></div>`);
    if ((s.facts || []).length) blocks.push(`<div class="brief-src"><h5>${s.key === 'where' ? 'Đối chiếu với MOP' : 'Trường thông tin CR trên GNOC'}</h5><ul class="brief-fields">${s.facts.map(field).join('')}</ul></div>`);
    if (ai && s.rule_text) blocks.push(`<div class="brief-src"><h5>Bản theo quy tắc (trước khi AI rút gọn)</h5><p>${esc(s.rule_text)}</p></div>`);
    return `<details class="brief-item${missing ? ' missing' : ''}">
      <summary><span class="brief-label">${esc(label)}</span><span class="brief-text">${esc(s.text)}</span>${ai ? '<span class="brief-ai" title="Câu do AI rút gọn, mỗi câu có trích dẫn">AI</span>' : ''}</summary>
      <div class="brief-detail">${blocks.join('') || '<p class="brief-none">Mô tả trên GNOC không có mục này.</p>'}</div>
    </details>`;
  }

  function card(brief) {
    const close = '<button type="button" class="brief-close" data-brief="close" aria-label="Ẩn tóm tắt" title="Ẩn tóm tắt">✕</button>';
    if (brief.status === 'NOT_AVAILABLE') {
      return `<section class="cr-brief" aria-label="Tóm tắt CR">
        <header class="cr-brief-head"><h3>Tóm tắt CR</h3><span class="brief-actions"><button type="button" class="button secondary" data-brief="edit">Dán thông tin từ GNOC</button>${close}</span></header>
        <p class="brief-empty">CR chưa có thông tin chung trên GNOC. Dán phần Mô tả và các trường thời gian, ảnh hưởng, người thực hiện để tạo bản tóm tắt.</p></section>`;
    }
    const llm = brief.llm || {};
    const fromGnoc = brief.source === 'GNOC_API';
    const origin = fromGnoc ? 'Mô tả CR trên GNOC' : 'Mô tả do BO nhập';
    const warnings = (brief.warnings || []).map(w => `<li><strong>${esc(w.message)}</strong>${(w.evidence || []).length ? `<small>${w.evidence.map(esc).join(' · ')}</small>` : ''}</li>`).join('');
    const canCondense = llm.status && !['UNAVAILABLE', 'PENDING'].includes(llm.status);
    return `<section class="cr-brief" aria-label="Tóm tắt CR">
      <header class="cr-brief-head"><h3>Tóm tắt CR</h3>
        <span class="brief-llm ${esc((llm.status || '').toLowerCase())}">${esc(LLM[llm.status] || '')}${llm.dropped ? ` · bỏ ${llm.dropped} câu thiếu dẫn chứng` : ''}</span>
        <span class="brief-actions">
          ${canCondense ? `<button type="button" class="button secondary" data-brief="condense">${llm.status === 'COMPLETE' ? 'Tóm tắt lại' : 'Tóm tắt bằng AI'}</button>` : ''}
          <button type="button" class="button secondary" data-brief="edit">Sửa thông tin</button>${close}</span></header>
      ${warnings ? `<div class="brief-warnings" role="note"><p>Cần xem lại (${brief.warnings.length})</p><ul>${warnings}</ul></div>` : ''}
      <div class="brief-list">${brief.sections.map(s => section(s, origin)).join('')}</div>
      <p class="brief-meta">${fromGnoc ? `Nguồn: ${esc(brief.entered_by || 'GNOC')}` : `Nhập bởi ${esc(brief.entered_by || '—')} lúc ${esc(brief.entered_at ? new Date(brief.entered_at).toLocaleString('vi-VN') : '—')}`}. Bấm từng dòng để xem nguồn. Tóm tắt chỉ hỗ trợ đọc nhanh; nội dung gốc trên GNOC là căn cứ.</p>
    </section>`;
  }

  function paint(host, cr, brief) {
    if (state.active !== cr || !host.isConnected) return;
    host.innerHTML = card(brief);
    host.onclick = async ev => {
      const action = ev.target.closest('[data-brief]')?.dataset.brief;
      if (action === 'edit') openForm(cr, host);
      if (action === 'close') setOpen(cr, false);
      if (action === 'condense') {
        ev.target.disabled = true;
        try { paint(host, cr, await api(`${base(cr)}/brief/condense?refresh=true`, {})); follow(host, cr); }
        catch (err) { toast(err.message); ev.target.disabled = false; }
      }
    };
  }

  function follow(host, cr, attempt = 0) {
    clearTimeout(pollTimer);
    pollTimer = setTimeout(async () => {
      if (state.active !== cr || !host.isConnected) return;
      try {
        const brief = await api(`${base(cr)}/brief`);
        paint(host, cr, brief);
        if (brief.llm?.status === 'PENDING' && attempt < 60) follow(host, cr, attempt + 1);
      } catch (_) { if (attempt < 60) follow(host, cr, attempt + 1); }
    }, 3000);
  }

  async function load(host, cr) {
    try {
      const brief = await api(`${base(cr)}/brief`);
      paint(host, cr, brief);
      if (brief.llm?.status === 'PENDING') follow(host, cr);
    } catch (err) { if (host.isConnected) host.innerHTML = `<p class="brief-empty">Không đọc được tóm tắt: ${esc(err.message)}</p>`; }
  }

  async function openForm(cr, host) {
    const dialog = $('#brief-dialog'), body = $('#brief-body');
    let view = {latest: null, defaults: {}};
    try { view = await api(`${base(cr)}/general-info`); } catch (err) { toast(err.message); return; }
    const value = {...view.defaults, ...(view.latest?.info || {})};
    body.innerHTML = `
      <p class="ac-dialog-lede">Sao chép từ màn hình GNOC "Thông tin tác động". Chỉ Mô tả là bắt buộc; mỗi lần lưu tạo một bản mới, bản cũ vẫn được giữ.</p>
      <label class="ac-field">Mô tả (dán nguyên văn, gồm các mục What/Why/When/Where/Who/How)
        <textarea name="description" rows="12" required maxlength="20000">${esc(value.description || '')}</textarea></label>
      <div class="brief-form-grid">${FIELDS.map(([key, label, hint]) => `<label class="ac-field">${esc(label)}
        <input name="${key}" value="${esc(value[key] || '')}" ${hint ? `placeholder="${esc(hint)}"` : ''} maxlength="500"></label>`).join('')}</div>
      <label class="ac-field">Người nhập (tự khai báo tại máy)<input name="actor" required maxlength="120" value="${esc(view.latest?.actor || '')}"></label>
      <p class="brief-form-error" role="alert" hidden></p>
      <div class="brief-form-actions"><button type="button" class="button secondary" data-close>Huỷ</button><button type="submit" class="button primary">Lưu và tóm tắt</button></div>`;
    const form = $('#brief-form');
    body.querySelector('[data-close]').onclick = () => dialog.close();
    form.onsubmit = async ev => {
      ev.preventDefault();
      const data = Object.fromEntries(new FormData(form).entries());
      const submit = form.querySelector('[type=submit]'), message = body.querySelector('.brief-form-error');
      submit.disabled = true; message.hidden = true;
      try {
        const brief = await api(`${base(cr)}/general-info`, data);
        dialog.close();
        paint(host, cr, brief);
        if (brief.llm?.status === 'PENDING') follow(host, cr);
      } catch (err) { message.textContent = err.message; message.hidden = false; }
      finally { submit.disabled = false; }
    };
    dialog.showModal();
  }

  // The brief is hidden until the BO asks for it; the choice is kept while the same CR stays open.
  let openCr = null;
  function setOpen(cr, open) {
    openCr = open ? cr : null;
    const host = document.querySelector('.cr-brief-host'), toggle = document.querySelector('[data-brief-toggle]');
    if (toggle) { toggle.setAttribute('aria-expanded', String(open)); toggle.classList.toggle('active', open); toggle.lastChild.textContent = open ? 'Ẩn tóm tắt' : 'Tóm tắt CR'; }
    if (!host) return;
    host.hidden = !open;
    if (open) { host.innerHTML = '<p class="brief-empty">Đang đọc tóm tắt…</p>'; load(host, cr); }
    else { clearTimeout(pollTimer); host.innerHTML = ''; }
  }

  // Called by renderTab() after the "Thông tin CR" tab is drawn.
  window.mountCrBrief = function (target, data) {
    if (!target || !data?.cr?.id) return;
    clearTimeout(pollTimer);
    const cr = data.cr.id;
    if (openCr !== cr) openCr = null;
    const host = document.createElement('div');
    host.className = 'cr-brief-host';
    host.hidden = true;
    const slot = target.querySelector('[data-brief-slot]');
    slot ? slot.replaceWith(host) : target.prepend(host);
    const toggle = target.querySelector('[data-brief-toggle]');
    if (toggle) toggle.onclick = () => setOpen(cr, openCr !== cr);
    setOpen(cr, openCr === cr);
  };
  $('#close-brief')?.addEventListener('click', () => $('#brief-dialog').close());
})();
