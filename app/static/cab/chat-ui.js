'use strict';
// "Hỏi AutoCAB": chat about the open CR. The server answers with tools (overview, blast radius, scenario review,
// document search over the CR and QĐ 1703, VIPA demo) and cites sources; bracketed refs become source chips.
(function () {
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const histories = new Map();   // cr id -> [{role, content, citations, tools}]
  const SUGGESTIONS = [
    'Tóm tắt CR này và các rủi ro chính',
    'CR có vi phạm tiêu chí nào của QĐ 1703 không?',
    'Nếu tác động thất bại thì dịch vụ nào bị ảnh hưởng?',
    'Đầu việc nào còn thiếu kiểm tra sau hoặc rollback?',
    'Cấu hình hiện tại của node đầu tiên trong MOP thế nào?',
  ];
  const TOOL_LABEL = {get_cr_overview: 'tổng quan', get_blast_radius: 'tô-pô DCIM', get_scenario_review: 'rà soát kịch bản', search_documents: 'tìm tài liệu',
                      get_mop_steps: 'bước MOP', vipa_get_node_info: 'VIPA node', vipa_run_show: 'VIPA show', vipa_get_running_config: 'VIPA cấu hình', vipa_get_last_backup: 'VIPA backup'};
  let drawer = null, busy = false, crOf = null;

  function inline(text, refs) {
    let html = esc(text)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>');
    return html.replace(/\[([^\[\]\n]{2,90})\]/g, (_, group) => {
      let sheet = null;
      return group.split(/\s*[,;]\s*/).filter(Boolean).map(part => {
        const generic = ['DCIM', 'AutoCAB'].find(g => part === g || part.startsWith(g + ' ')) ||
          (/^(dcim|nims|tô-pô|topo)/i.test(part) ? 'DCIM' : /^(autocab|cr overview|overview|tổng quan|scenario review|rà soát)/i.test(part) ? 'AutoCAB' : null);
        if (generic) part = generic;
        const cell = part.match(/^([^!\s]+)!([A-Z]+\d+)$/);
        if (cell) sheet = cell[1]; else if (sheet && /^[A-Z]+\d+$/.test(part)) part = `${sheet}!${part}`;
        const info = refs.get(part.replace(/&amp;/g, '&'));
        const tip = info ? `${info.title}${info.text ? ' — ' + info.text : ''}` : 'Không có trong kết quả tra cứu';
        return `<span class="chat-ref ${info?.verified ? 'ok' : 'unverified'} k-${esc((info?.kind || '').toLowerCase())}" title="${esc(tip)}">${part}</span>`;
      }).join('');
    });
  }

  function markdown(text, citations) {
    const refs = new Map((citations || []).map(c => [c.ref, c]));
    const out = [];
    let list = null;
    const close = () => { if (list) { out.push(`</${list}>`); list = null; } };
    for (const raw of String(text || '').split('\n')) {
      const line = raw.trimEnd();
      let m;
      if (!line.trim()) { close(); continue; }
      if ((m = line.match(/^#{1,4}\s+(.*)$/))) { close(); out.push(`<h5>${inline(m[1], refs)}</h5>`); continue; }
      if (/^-{3,}$/.test(line.trim())) { close(); out.push('<hr>'); continue; }
      if ((m = line.match(/^\s*>\s?(.*)$/))) { close(); out.push(`<blockquote>${inline(m[1], refs)}</blockquote>`); continue; }
      if ((m = line.match(/^\s*[-*•]\s+(.*)$/))) { if (list !== 'ul') { close(); out.push('<ul>'); list = 'ul'; } out.push(`<li>${inline(m[1], refs)}</li>`); continue; }
      if ((m = line.match(/^\s*\d+[.)]\s+(.*)$/))) { if (list !== 'ol') { close(); out.push('<ol>'); list = 'ol'; } out.push(`<li>${inline(m[1], refs)}</li>`); continue; }
      close();
      out.push(`<p>${inline(line, refs)}</p>`);
    }
    close();
    return out.join('');
  }

  function message(m) {
    if (m.role === 'user') return `<div class="chat-msg user"><p>${esc(m.content)}</p></div>`;
    const tools = (m.tools || []).map(t => `<span class="${t.ok ? '' : 'bad'}">${esc(TOOL_LABEL[t.name] || t.name)}${t.arguments?.node ? ' · ' + esc(t.arguments.node) : ''}${t.arguments?.unit_number ? ' · #' + esc(t.arguments.unit_number) : ''}</span>`).join('');
    const unverified = (m.citations || []).filter(c => !c.verified).length;
    return `<div class="chat-msg bot ${m.failed ? 'failed' : ''}">${markdown(m.content, m.citations)}
      ${tools ? `<p class="chat-tools">Đã tra cứu: ${tools}</p>` : ''}
      ${unverified ? `<p class="chat-warn">${unverified} trích dẫn không có trong kết quả tra cứu; cần kiểm tra lại.</p>` : ''}</div>`;
  }

  function paint() {
    if (!drawer) return;
    const list = histories.get(crOf) || [];
    const body = drawer.querySelector('.chat-body');
    body.innerHTML = list.length ? list.map(message).join('') + (busy ? '<div class="chat-msg bot pending"><p>Đang tra cứu hồ sơ, tô-pô và quy định…</p></div>' : '')
      : `<div class="chat-empty"><p>Hỏi về CR <strong>${esc(crOf)}</strong>: nội dung, tiêu chí QĐ 1703, ảnh hưởng mạng, từng đầu việc, hoặc tra cứu thiết bị qua VIPA (mô phỏng).</p>
          <div class="chat-suggest">${SUGGESTIONS.map(s => `<button type="button" data-ask="${esc(s)}">${esc(s)}</button>`).join('')}</div></div>`;
    body.scrollTop = body.scrollHeight;
    drawer.querySelector('textarea').disabled = busy;
    drawer.querySelector('[data-send]').disabled = busy;
  }

  async function ask(question) {
    question = question.trim();
    if (!question || busy) return;
    const cr = crOf;
    const list = histories.get(cr) || [];
    list.push({role: 'user', content: question});
    histories.set(cr, list);
    busy = true; paint();
    try {
      const res = await api(`/api/crs/${encodeURIComponent(cr)}/chat`, {messages: list.map(m => ({role: m.role, content: m.content}))});
      list.push({role: 'assistant', content: res.answer, citations: res.citations, tools: res.tools, failed: res.status !== 'COMPLETE'});
    } catch (err) {
      list.push({role: 'assistant', content: 'Không trả lời được: ' + err.message, failed: true});
    } finally { busy = false; if (crOf === cr) paint(); }
  }

  function open() {
    if (!drawer) {
      drawer = document.createElement('aside');
      drawer.className = 'chat-drawer';
      drawer.setAttribute('aria-label', 'Hỏi AutoCAB');
      drawer.innerHTML = `<header><div><strong>Hỏi AutoCAB</strong><small></small></div>
          <button type="button" class="chat-clear" data-clear title="Xoá hội thoại">Xoá</button><button type="button" class="chat-close" data-close aria-label="Đóng">✕</button></header>
        <div class="chat-body"></div>
        <form class="chat-input"><textarea rows="2" placeholder="Hỏi về CR này… (Enter để gửi, Shift+Enter xuống dòng)" maxlength="2000"></textarea>
          <button type="submit" class="button primary" data-send>Gửi</button></form>
        <p class="chat-note">Câu trả lời dựa trên hồ sơ CR, QĐ 1703, DCIM và VIPA (dữ liệu demo); chỉ để tham khảo, BO quyết định.</p>`;
      document.body.appendChild(drawer);
      drawer.addEventListener('click', ev => {
        if (ev.target.closest('[data-close]')) close();
        if (ev.target.closest('[data-clear]') && !busy) { histories.delete(crOf); paint(); }
        const q = ev.target.closest('[data-ask]')?.dataset.ask;
        if (q) ask(q);
      });
      const ta = drawer.querySelector('textarea');
      drawer.querySelector('form').addEventListener('submit', ev => { ev.preventDefault(); const q = ta.value; ta.value = ''; ask(q); });
      ta.addEventListener('keydown', ev => { if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); drawer.querySelector('form').requestSubmit(); } });
    }
    crOf = state.active;
    drawer.querySelector('header small').textContent = crOf;
    drawer.classList.add('open');
    document.body.classList.add('chat-open');
    paint();
    setTimeout(() => drawer.querySelector('textarea').focus(), 50);
  }

  function close() {
    drawer?.classList.remove('open');
    document.body.classList.remove('chat-open');
  }

  // Called after the CR workspace is drawn: adds the button; the drawer follows the open CR.
  window.mountCrChat = function (workspace) {
    if (!workspace || !state.active) return;
    if (drawer?.classList.contains('open') && crOf !== state.active) { crOf = state.active; drawer.querySelector('header small').textContent = crOf; paint(); }
    const fab = document.createElement('button');
    fab.type = 'button';
    fab.className = 'chat-fab';
    fab.innerHTML = '<span aria-hidden="true">✦</span> Hỏi AutoCAB';
    fab.addEventListener('click', () => (drawer?.classList.contains('open') ? close() : open()));
    workspace.appendChild(fab);
  };
  window.closeCrChat = close;
})();
