'use strict';
function testAssessmentHtml(testCase, detail){
  const saved=detail.test_evaluations?.[testCase.uid];
  if(!saved)return '';
  const result=saved.result||{};
  const reviews=detail.test_evaluation_reviews?.[saved.evaluation_id]||[];
  const latestReview=reviews[0];
  const label=result.verdict==='PASS'?'LLM: đạt':result.verdict==='FAIL'?'LLM: không đạt':'LLM: chưa kết luận';
  const tone=result.verdict==='PASS'?'pass':result.verdict==='FAIL'?'fail':'unknown';
  return `<details class="test-assessment"><summary>${badge(tone,label)} · ${e(result.status||'')}</summary><p>${e(result.reason||'')}</p><small>Đánh giá ${e(saved.evaluated_at)} · Nguồn mong muốn ${e(saved.expected_source)}</small>${(result.evidence||[]).map(item=>`<p><code>${e(item.capture_id)}</code>: <q>${e(item.quote)}</q></p>`).join('')}${(result.missing_evidence||[]).length?`<p>Thiếu chứng cứ: ${e(result.missing_evidence.join('; '))}</p>`:''}${latestReview?`<p>Rà soát: ${e(latestReview.decision==='ACCEPT'?'Chấp nhận':'Bác kết luận')} · ${e(latestReview.actor)} · ${e(latestReview.reason)}</p>`:''}<form class="test-eval-review" data-evaluation-id="${e(saved.evaluation_id)}"><label>Người rà soát<input name="actor" required maxlength="120"></label><label>Lý do<input name="reason" required minlength="3" maxlength="2000"></label><label>Quyết định<select name="decision"><option value="REJECT">Bác kết luận</option><option value="ACCEPT">Chấp nhận</option></select></label><button type="submit" class="button secondary">Lưu rà soát</button></form></details>`;
}
function renderBundleTab(target,d){
  if(state.tab==='tests'){
    const cases=d.tests.flatMap(t=>t.cases);
    target.innerHTML=`<div class="section-heading"><div><h3>Kế hoạch kiểm tra và test dịch vụ</h3><p>${cases.length} dòng kiểm tra/test đọc từ file của CR. Chưa thực thi test hoặc truy cập các hệ thống trong hướng dẫn.</p></div>${badge('file','FILE THẬT')}</div>
    <div class="scope-note">Kết quả mong muốn là tiêu chí kiểm tra. Kết quả thực tế để trống hoặc còn nội dung mẫu được ghi “Chưa ghi nhận”; có nội dung cũng cần người CAB xác minh, không tự quy thành PASS. Biểu mẫu dùng chung chưa xác định lần kiểm tra thuộc sau tác động hay sau rollback.</div>
    ${d.tests.map(t=>`<article class="test-file"><h4>${e(t.filename)}</h4><small>${t.purpose === "CHECKLIST" ? "Checklist kiểm tra node/lệnh" : "Test dịch vụ"}</small>${t.warnings.map(w=>`<p class="error-box">${e(w)}</p>`).join('')}<div class="table-wrap"><table class="test-table"><thead><tr><th>STT / Dịch vụ</th><th>Hệ thống & điều kiện</th><th>Case test / Cách test</th><th>Mong muốn</th><th>Thực tế</th><th>Nguồn</th></tr></thead><tbody>${t.cases.map(c=>`<tr><td><strong>${e(c.sequence)} · ${e(c.service)}</strong><small>Quy mô: ${e(c.scale)}</small></td><td>${e(c.system)}<small>${e(c.conditions)}</small><small>${e(c.region)} · ${e(c.province)}</small></td><td><strong>${e(c.case)}</strong><p class="preserve-lines">${e(c.method)}</p>${c.action?`<small>Mô tả: ${e(c.action)}</small>`:''}${c.purpose ? `<small>Mục đích: ${e(c.purpose)}</small>` : ""}${c.repeat_count ? `<small>Số lần test: ${e(c.repeat_count)} · Khoảng cách: ${e(c.interval_minutes || "Chưa có")} phút</small>` : ""}${c.missing_fields.length?badge('fail','Thiếu: '+c.missing_fields.join(', ')):''}</td><td>${e(c.expected)}</td><td>${badge(c.status==='NOT_RUN'?'unknown':'manual_review',c.status==='NOT_RUN'?'Chưa ghi nhận':'Cần xác minh')}<p class="preserve-lines">${e(c.actual)}</p>${testAssessmentHtml(c,d)}${c.note?`<small>${e(c.note)}</small>`:''}</td><td class="source-cell">${e(c.source)}<small>Mong muốn: ${e(c.expected_source)}<br>Thực tế: ${e(c.actual_source)}</small></td></tr>`).join('')||'<tr><td colspan="6">Không nhận diện được testcase.</td></tr>'}</tbody></table></div></article>`).join('')||'<div class="empty">Chưa có file test trong thư mục CR.</div>'}`;
    target.querySelectorAll('.test-eval-review').forEach(form=>form.addEventListener('submit',async event=>{
      event.preventDefault();
      const button=form.querySelector('button[type=submit]');button.disabled=true;
      const cr=state.active, snapshot=d.snapshot, values=new FormData(form);
      try{
        if(!snapshot||state.active!==cr)throw new Error('CR đã thay đổi; tải lại hồ sơ.');
        await api(`/api/crs/${encodeURIComponent(cr)}/test-evaluation-reviews`,{
          snapshot_id:snapshot.snapshot_id,expected_source_revision:snapshot.source_revision,
          evaluation_id:form.dataset.evaluationId,decision:values.get('decision'),
          actor:values.get('actor'),reason:values.get('reason'),
        });
        if(state.active===cr)await selectCr(cr,true);
        toast('Đã lưu quyết định rà soát kết quả test.');
      }catch(err){error(err.message);}finally{button.disabled=false;}
    }));
    return;
  }
  const g=d.gnoc;
  const fields=[['Mã CR',d.cr.id],['Trạng thái GNOC',g.status],['Người tạo',g.creator],['Người CAB',g.cab_user||'Chưa có trong ảnh nguồn'],['Đơn vị tạo',g.unit],['Bắt đầu dự kiến',g.start_at],['Kết thúc dự kiến',g.end_at],['Bắt đầu thực thi',g.actual_start_at],['Kết thúc thực thi',g.actual_end_at],['Sở cứ / nguồn tạo',g.source_request],['Người thực hiện',g.executor],['Mức ảnh hưởng',g.impact],['Quốc gia / tỉnh',`${g.country||''} · ${g.province||''}`],['CR liên quan',g.related_cr]];
  const labels={mop:'MOP tác động',guide:'Guide',test:'Test dịch vụ',gnoc:'Ảnh thông tin GNOC'};
  target.innerHTML=`<div class="section-heading"><div><h3>Thông tin CR từ hồ sơ GNOC</h3><p>${e(g.source_document||'Chưa có bản trích xuất được xác minh')}</p></div>${badge(g.provenance==='UNVERIFIED'?'unknown':'file',g.provenance==='UNVERIFIED'?'CHƯA XÁC MINH':'ĐỌC TỪ ẢNH NGUỒN')}</div>
    <div class="scope-note">${e(g.extraction||'Tài liệu ảnh chưa có ánh xạ được xác minh.')} Bản trích xuất chỉ áp dụng khi SHA-256 của DOCX khớp. Trạng thái trong ảnh là trạng thái lịch sử, không phải dữ liệu GNOC realtime.</div>
    <dl class="cr-info-grid">${fields.map(([label,value])=>`<div><dt>${e(label)}</dt><dd>${e(value||'Chưa có trong nguồn')}</dd></div>`).join('')}</dl>
    <article class="document"><h4>Mô tả trong phần ảnh nhìn thấy</h4><p class="preserve-lines">${e(g.description||'Chưa xác minh')}</p></article>
    <h4 class="sub-heading">Phạm vi dữ liệu và điểm cần xác minh</h4>${(g.notes||[]).map(n=>`<div class="source-notice">${e(n)}</div>`).join('')}
    <h4 class="sub-heading">Tệp đã đồng bộ · ${d.attachments.length} file tại máy</h4>
    <div class="table-wrap"><table><thead><tr><th>Loại</th><th>Tên file</th><th>Phiên bản SHA-256</th><th>Tải nguồn</th></tr></thead><tbody>${d.attachments.map(a=>`<tr><td>${e(labels[a.role])}</td><td class="attachment-name">${e(a.filename)}</td><td><code title="${e(a.sha256)}">${e(a.sha256.slice(0,12))}</code></td><td><a class="cr-code-link" href="${e(a.url)}">Tải file</a></td></tr>`).join('')}</tbody></table></div>
    <h4 class="sub-heading">Node trong ảnh GNOC và MOP</h4><p class="scope-note">Ảnh GNOC: ${g.source_node_count??'chưa rõ'} node, đọc được ${(g.nodes||[]).length}. MOP: ${d.mop.nodes.length} node. Đối chiếu bằng IP; giữ nguyên tên node mỗi nguồn.</p>
    <div class="table-wrap"><table><thead><tr><th>Node GNOC</th><th>IP</th><th>Node MOP cùng IP</th></tr></thead><tbody>${(g.nodes||[]).map(n=>`<tr><td>${e(n.name)}</td><td><code>${e(n.ip)}</code></td><td>${d.mop.nodes.filter(m=>m.ip===n.ip).map(m=>e(m.name)).join(', ')||badge('unknown','Chưa thấy trong MOP')}</td></tr>`).join('')||'<tr><td colspan="3">Chưa có node được xác minh từ ảnh.</td></tr>'}</tbody></table></div>
    <h4 class="sub-heading">WorkOrder xác định thuộc CR này</h4>${(g.workorders||[]).length?`<div class="table-wrap"><table><thead><tr><th>Mã WO</th><th>Loại / Nhóm</th><th>Trạng thái</th><th>Thời gian</th><th>Nguồn</th></tr></thead><tbody>${g.workorders.map(w=>`<tr><td>${e(w.id)}</td><td>${e(w.type)}<small>${e(w.group)}</small></td><td>${e(w.status)}</td><td>${e(w.start_at)}<small>đến ${e(w.end_at)}</small></td><td>${e(w.source)}</td></tr>`).join('')}</tbody></table></div>`:'<div class="scope-note">Chưa có WO được xác nhận thuộc CR này. Xem lưu ý nguồn ở trên.</div>'}`;
}
