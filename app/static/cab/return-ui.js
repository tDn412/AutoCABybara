'use strict';
// BO decision: DUYỆT / KHÔNG DUYỆT. Saved locally against the current revision; GNOC is not updated.
(function () {
  const DONE_STAGES = ['COMPLETE', 'DISABLED'];
  const STAGE_LABEL = {LINT: 'Lint MOP', CAB_RULES: 'Quy tắc CAB', IMPACT: 'Ảnh hưởng', COORDINATION: 'Phối hợp', POLICY: 'Điều khoản', LLM: 'Tóm tắt'};

  function currentCr() { return (state.crs || []).find(c => c.id === state.active) || {}; }

  // Issues the creator should fix, derived only from backend-provided advisory fields.
  function collectIssues() {
    const advisory = state.data?.autocab?.latest;
    if (!advisory) return [{kind: 'NOT_EVALUATED', text: 'AutoCAB chưa được chạy cho hồ sơ này.'}];
    const issues = [];
    if (advisory.stale) issues.push({kind: 'STALE', text: 'Kết quả AutoCAB đã cũ so với hồ sơ hiện tại.'});
    (advisory.stages || []).filter(s => !DONE_STAGES.includes(s.status)).forEach(s => {
      issues.push({kind: s.stage, text: `${STAGE_LABEL[s.stage] || s.stage}: ${(s.reasons && s.reasons[0]) || s.status}`});
    });
    const high = (state.data?.mop?.findings || []).filter(f => f.severity === 'HIGH').length;
    if (high) issues.push({kind: 'HIGH_FINDINGS', text: `${high} phát hiện mức HIGH cần xử lý.`});
    return issues;
  }

  function draftNote(issues) {
    return issues.map((i, n) => `${n + 1}. ${i.text}`).join('\n');
  }

  let reasons = null;
  async function loadReasons() {
    if (!reasons) reasons = await (await fetch('/api/review-reasons')).json();
    return reasons;
  }

  async function openDecision(kind) {
    const dialog = $('#return-dialog'), body = $('#return-body');
    const approve = kind === 'APPROVED';
    $('#return-title').textContent = approve ? 'Duyệt CR' : 'Không duyệt CR';
    const issues = collectIssues();
    const advisory = state.data?.autocab?.latest;
    const stale = !advisory || advisory.stale;
    // with the five-step evaluation only blocking problems found by code on real data lock approval; a blocking finding
    // on demo DCIM/schedule data is the BO's to confirm (app/advisor/evaluation.py)
    const evaluation = advisory?.evaluation;
    const blocking = evaluation?.problems
      ? evaluation.problems.filter(p => p.level === 'BLOCK' && !p.demo_data).length
      : (advisory?.findings || []).filter(f => ['HIGH', 'CRITICAL', 'ERROR', 'BLOCKING'].includes(f.severity)).length;
    const lock = approve && (stale || blocking) ? (stale ? 'Chưa có kết quả AutoCAB mới nhất. Chạy đánh giá trước khi duyệt.' : `Còn ${blocking} ${evaluation ? 'vấn đề chặn trên dữ liệu thật' : 'lỗi mức cao'}; không thể duyệt.`) : '';
    const list = approve ? {} : await loadReasons();
    const digest = AutoCABProgress.decisionSummary(state.data, null);
    const icon = {pass: '✓', warn: '!', fail: '✕', unknown: '?', pending: '…'};
    const verdict = digest.conclusion ? `<p class="decision-conclusion ${e(digest.conclusion.hint.toLowerCase())}"><strong>Gợi ý của máy: ${e(digest.conclusion.label)}</strong> · ${e(digest.conclusion.chair?.label || '')}</p>` : '';
    const digestHtml = `<section class="decision-digest">${verdict}<h4>Máy đã kiểm tra</h4><ul>${digest.lines.map(l => `<li class="${e(l.status)}"><span>${icon[l.status] || ''}</span> <strong>${e(l.title)}</strong> ${e(l.summary)}</li>`).join('')}</ul>${digest.attention.length ? `<h4>Cần BO xem (${digest.attention.length})</h4><ul>${digest.attention.slice(0, 8).map(a => `<li class="${e(a.status)}"><strong>${e(a.stage)}</strong> · ${e(a.title)}${a.detail ? ' — ' + e(String(a.detail).slice(0, 140)) : ''}</li>`).join('')}</ul>` : ''}</section>`;
    body.innerHTML = `${digestHtml}${lock ? `<p class="form-error" role="alert">${e(lock)}</p>` : ''}
      ${approve ? '' : `<fieldset class="reason-set"><legend>Lý do (chọn ít nhất 1)</legend>${Object.entries(list).map(([k, v]) => `<label class="reason-opt"><input type="checkbox" name="reason" value="${e(k)}"> ${e(v)}</label>`).join('')}</fieldset>`}
      <label class="ac-field">Nhận xét${approve ? ' (không bắt buộc)' : ''}
        <textarea name="note" rows="${approve ? 3 : 5}" maxlength="4000">${approve ? '' : e(draftNote(issues))}</textarea>
      </label>
      <div id="decision-error" class="form-error" role="alert"></div>
      <button type="submit" class="button ${approve ? 'primary' : 'danger'} block" id="decision-submit" ${lock ? 'disabled' : ''}>${approve ? '✓ Xác nhận duyệt' : '✕ Xác nhận không duyệt'}</button>`;
    body.insertAdjacentHTML('beforeend', '<section class="llm-opinion"><h4>Ý kiến LLM (tham khảo, không phải quyết định)</h4><button type="button" class="button secondary" id="ask-llm">Hỏi LLM</button><div id="llm-opinion-result" role="status"></div></section>');
    $('#ask-llm').onclick = () => askLlm();
    $('#return-form').onsubmit = async ev => {
      ev.preventDefault();
      const form = new FormData($('#return-form')), button = $('#decision-submit');
      button.disabled = true;
      try {
        await api(`/api/crs/${encodeURIComponent(state.active)}/review`, {
          decision: kind, note: (form.get('note') || '').trim(), reason_codes: form.getAll('reason'),
          file_hash: state.data.mop.hash, run_id: state.data.latest?.id || null,
          advisory_id: advisory?.advisory_id || null,
          source_revision: state.data.snapshot?.source_revision || null,
        });
        dialog.close();
        toast(approve ? 'Đã ghi nhận: DUYỆT.' : 'Đã ghi nhận: KHÔNG DUYỆT. Đang trả về GNOC và báo NetChat người tạo.');
        await selectCr(state.active, true);
      } catch (err) {
        $('#decision-error').textContent = err.message;
        button.disabled = false;
      }
    };
    dialog.showModal();
  }

  async function askLlm() {
    const box = $('#llm-opinion-result'), button = $('#ask-llm');
    button.disabled = true; box.textContent = 'Đang hỏi LLM (kiểm tra tự động + 3 câu hỏi, vài giây nếu đã hỏi trước đó, khoảng 8 giây nếu hỏi mới)…';
    try {
      const r = await api(`/api/crs/${encodeURIComponent(state.active)}/llm-opinion`, {});
      const o = r.opinion;
      if (!o) { box.textContent = (r.reasons || []).join(' ') || 'LLM không trả được ý kiến.'; return; }
      const label = o.decision === 'APPROVE' ? 'Nên duyệt' : 'Nên không duyệt';
      box.innerHTML = `<p><strong>${label}</strong> · độ tin cậy ${o.confidence ?? '—'} · ${e(r.model)}</p><p>${e(o.summary)}</p>
        ${o.reason_codes.length ? `<p>Lý do: ${o.reason_codes.map(c => e((reasons && reasons[c]) || c)).join(', ')}</p>` : ''}
        ${(() => {
          const row = i => `<li class="criteria-item ${i.severity === 'BLOCKING' ? 'fail' : i.severity === 'MAJOR' ? 'warn' : ''}"><details><summary><strong>${e(i.severity)}</strong> ${e(i.title)}${i.source ? ` <small>(${e(i.source.startsWith('rule') ? 'kiểm tra tự động' : 'LLM ' + (i.votes || ''))})</small>` : ''}</summary><p>${e(i.detail)}</p><p class="mono">${e(i.evidence)}</p></details></li>`;
          const main = o.issues.filter(i => i.confirmed !== false), hints = o.issues.filter(i => i.confirmed === false);
          return `<ul class="criteria-items">${main.map(row).join('')}</ul>${hints.length ? `<details class="llm-hints"><summary>Gợi ý chưa xác nhận (${hints.length})</summary><ul class="criteria-items">${hints.map(row).join('')}</ul></details>` : ''}`;
        })()}
        ${o.uncertainties.length ? `<p>Cần xác nhận: ${o.uncertainties.map(e).join('; ')}</p>` : ''}
        <p>${o.dropped_unverified_issues ? `${o.dropped_unverified_issues} nhận định bị loại vì dẫn chứng không có trong hồ sơ.` : ''}</p>`;
    } catch (err) { box.textContent = err.message; } finally { button.disabled = false; }
  }

  window.updateReturnButton = function () {
    const ready = !!(state.active && state.data && !state.loading);
    for (const id of ['#return-cr', '#approve-cr']) { const b = $(id); if (b) b.disabled = !ready; }
  };

  window.addEventListener('load', () => {
    const dialog = $('#return-dialog');
    if (!dialog) return;
    $('#return-cr').addEventListener('click', () => openDecision('REJECTED'));
    $('#approve-cr').addEventListener('click', () => openDecision('APPROVED'));
    $('#close-return').addEventListener('click', () => dialog.close());
  });
})();
