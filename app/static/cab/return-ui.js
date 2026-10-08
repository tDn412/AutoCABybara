'use strict';
// DEMO: "Trả CR về người tạo". Shows the approval flow and the payload a future GNOC/n8n integration would send.
// Nothing is sent anywhere; no state is written.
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

  function draftNote(cr, issues) {
    const lines = issues.map((i, n) => `${n + 1}. ${i.text}`);
    return `Chào ${cr.creator || 'anh/chị'}, CR ${state.active} chưa đạt yêu cầu thẩm định. Vui lòng chỉnh sửa hồ sơ và gửi lại:\n${lines.join('\n') || '(bổ sung nội dung cần sửa)'}`;
  }

  function payloadFor(cr, issues, note) {
    return {
      demo: true,
      cr_id: state.active,
      source_revision: state.data?.snapshot?.source_revision || null,
      advisory_id: state.data?.autocab?.latest?.advisory_id || null,
      creator: cr.creator || null,
      unit: cr.unit || null,
      returned_by: cr.cab_user || null,
      issues: issues.map(i => ({kind: i.kind, text: i.text})),
      note,
    };
  }

  function renderForm() {
    const cr = currentCr(), issues = collectIssues();
    $('#return-body').innerHTML = `
      <dl class="return-facts">
        <dt>CR</dt><dd class="mono">${e(state.active)}</dd>
        <dt>Người tạo (nhận thông báo)</dt><dd>${e(cr.creator) || '<em>Chưa có trong nguồn</em>'}</dd>
        <dt>Người CAB phê duyệt việc trả</dt><dd>${e(cr.cab_user) || '<em>Chưa có trong nguồn</em>'}</dd>
      </dl>
      <h3>Nội dung cần chỉnh sửa (tự động từ kết quả AutoCAB)</h3>
      <ul class="return-issues">${issues.map(i => `<li>${e(i.text)}</li>`).join('')}</ul>
      <label class="ac-field">Lời nhắn gửi người tạo
        <textarea id="return-note" required minlength="10" maxlength="2000" rows="6">${e(draftNote(cr, issues))}</textarea>
      </label>
      <label class="return-approve"><input type="checkbox" id="return-approve"> Tôi là người CAB phụ trách và phê duyệt việc trả CR này về người tạo.</label>
      <button type="submit" class="button primary block" id="return-confirm" disabled>Xác nhận trả CR (demo)</button>`;
    const note = $('#return-note'), approve = $('#return-approve'), confirm = $('#return-confirm');
    const sync = () => { confirm.disabled = !(approve.checked && note.value.trim().length >= 10); };
    note.addEventListener('input', sync);
    approve.addEventListener('change', sync);
    $('#return-form').onsubmit = event => {
      event.preventDefault();
      if (confirm.disabled) return;
      renderResult(payloadFor(cr, issues, note.value.trim()));
    };
  }

  function renderResult(payload) {
    $('#return-body').innerHTML = `
      <div class="return-result" role="status">
        <strong>Đã ghi nhận phê duyệt (demo).</strong>
        <p>Khi tích hợp, hệ thống sẽ gửi payload dưới đây tới n8n để cập nhật GNOC và thông báo người tạo. Hiện chưa gửi gì.</p>
      </div>
      <pre class="return-payload">${e(JSON.stringify(payload, null, 2))}</pre>
      <button type="button" class="button block" id="return-close">Đóng</button>`;
    $('#return-close').addEventListener('click', () => $('#return-dialog').close());
  }

  window.updateReturnButton = function () {
    const button = $('#return-cr');
    if (button) button.disabled = !(state.active && state.data && !state.loading);
  };

  window.addEventListener('load', () => {
    const dialog = $('#return-dialog');
    if (!dialog) return;
    $('#return-cr').addEventListener('click', () => { renderForm(); dialog.showModal(); });
    $('#close-return').addEventListener('click', () => dialog.close());
  });
})();
