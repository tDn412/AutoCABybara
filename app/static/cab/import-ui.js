'use strict';
// Import a CR package folder. Step 1: server inspects the files (roles, MOP required). Step 2: create the CR.
(function () {
  const ROLE_LABEL = {mop: 'Kịch bản MOP', test: 'Test / Checklist', guide: 'Guide thực hiện', gnoc: 'Thông tin CR (GNOC)'};
  const STATUS_LABEL = {ACCEPTED: 'Hợp lệ', IGNORED: 'Bỏ qua', REJECTED: 'Từ chối'};
  const pkg = {files: [], ok: false};
  let inspectToken = 0;

  const bytes = n => n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB';

  function toBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
      reader.onerror = () => reject(new Error('Không đọc được tệp ' + file.name));
      reader.readAsDataURL(file);
    });
  }

  async function payloadFiles() {
    return Promise.all(pkg.files.map(async f => ({path: f.webkitRelativePath || f.name, content: await toBase64(f)})));
  }

  function renderInventory(report) {
    $('#import-inventory').hidden = !report;
    if (!report) return;
    $('#import-inventory-body').innerHTML = report.files.map(f => `<tr class="import-${e(f.status.toLowerCase())}">
      <td title="${e(f.path)}">${e(f.filename)}</td>
      <td>${e(ROLE_LABEL[f.role] || '—')}</td>
      <td>${e(bytes(f.size))}</td>
      <td>${e(STATUS_LABEL[f.status] || f.status)}${f.reason ? `<small>${e(f.reason)}</small>` : ''}</td></tr>`).join('');
  }

  async function inspect() {
    const token = ++inspectToken;
    $('#import-error').textContent = '';
    $('#import-submit').disabled = true;
    pkg.ok = false;
    if (!pkg.files.length) { renderInventory(null); return; }
    try {
      const report = await api('/api/import/inspect', {files: await payloadFiles()});
      if (token !== inspectToken) return;
      renderInventory(report);
      pkg.ok = report.ok;
      $('#import-error').textContent = report.errors.join(' ');
      $('#import-submit').disabled = !report.ok;
    } catch (err) {
      if (token === inspectToken) $('#import-error').textContent = err.message;
    }
  }

  function pick(input) {
    pkg.files = Array.from(input.files || []);
    input.value = '';
    inspect();
  }

  window.openImport = function () {
    if (state.busy) return;
    pkg.files = [];
    $('#import-form').reset();
    renderInventory(null);
    $('#import-error').textContent = '';
    $('#import-submit').disabled = true;
    $('#import-dialog').showModal();
  };

  document.addEventListener('DOMContentLoaded', () => {
    $('#close-import').addEventListener('click', () => $('#import-dialog').close());
    $('#pick-folder').addEventListener('click', () => $('#import-folder').click());
    $('#pick-files').addEventListener('click', () => $('#import-files').click());
    $('#import-folder').addEventListener('change', ev => pick(ev.target));
    $('#import-files').addEventListener('change', ev => pick(ev.target));
    $('#import-form').addEventListener('submit', async ev => {
      ev.preventDefault();
      if (!pkg.ok) return;
      const form = ev.target, field = name => form.elements[name].value;
      $('#import-submit').disabled = true;
      $('#import-error').textContent = '';
      try {
        const result = await api('/api/import/package', {
          files: await payloadFiles(), code: field('code'), title: field('title'),
          creator: field('creator'), cab_user: field('cab_user'), unit: field('unit'),
        });
        state.crs = await api('/api/crs');
        $('#import-dialog').close();
        await selectCr(result.id);
        toast(result.status === 'CREATED' ? 'Đã nhập CR.' : result.status === 'UPDATED' ? 'Đã cập nhật CR theo gói mới.' : 'Gói không thay đổi so với lần nhập trước.');
      } catch (err) {
        $('#import-error').textContent = err.message;
        $('#import-submit').disabled = false;
      }
    });
  });
})();
