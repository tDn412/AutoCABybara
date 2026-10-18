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
  const fromGnoc=g.provenance==='GNOC_API';
  const grid=fields=>`<dl class="cr-info-grid">${fields.filter(([,value])=>value&&String(value).replace(/[\s·-]/g,'')).map(([label,value])=>`<div><dt>${e(label)}</dt><dd>${e(value)}</dd></div>`).join('')}</dl>`;
  const roles={mop:'MOP tác động',guide:'Guide',test:'Test dịch vụ',gnoc:'Tài liệu khác'};
  const mopIps=new Set(d.mop.nodes.map(m=>m.ip).filter(Boolean)),mopNames=new Set(d.mop.nodes.map(m=>m.name));
  const nodes=g.nodes||[];
  const nodeRow=n=>`<tr><td class="mono">${e(n.name)}</td><td><code>${e(n.ip||'—')}</code></td><td>${(n.ip&&mopIps.has(n.ip))||mopNames.has(n.name)?badge('pass','Có trong MOP'):badge('unknown','Chưa thấy trong MOP')}</td></tr>`;
  const NODE_PREVIEW=15;
  const briefToggle='<button type="button" class="button secondary brief-toggle" data-brief-toggle aria-expanded="false"><span aria-hidden="true">✦</span><span>Tóm tắt CR</span></button>';
  const head=fromGnoc
    ?`<div class="section-heading"><div><h3>Thông tin CR</h3><p>Đồng bộ từ ${e(g.source||'GNOC API')}${g.created_at?` · tạo trên GNOC lúc ${e(g.created_at)}`:''}</p></div><div class="cr-info-actions">${badge('file','GNOC API')}${briefToggle}</div></div>`
    :`<div class="section-heading"><div><h3>Thông tin CR</h3><p>${e(g.source_document||'CR chưa có bản ghi trên GNOC')}</p></div><div class="cr-info-actions">${badge('unknown','CHƯA CÓ DỮ LIỆU GNOC')}${briefToggle}</div></div>${(g.notes||[]).map(n=>`<div class="source-notice">${e(n)}</div>`).join('')}`;
  target.innerHTML=`${head}
    <div data-brief-slot></div>
    <h4 class="sub-heading">Thông tin chung</h4>
    ${grid([['Mã CR',g.cr_number||d.cr.id],['Trạng thái',g.status],['Mảng',g.scope],['Loại CR',g.cr_type],['Quy trình',g.process],['Đầu việc',g.task],['Loại tác động',g.impact_type],['Mức ảnh hưởng',g.impact],['Ảnh hưởng dịch vụ',g.service_impact],['Sở cứ / nguồn tạo',g.source_request],['CR liên quan',g.related_cr||(fromGnoc?'Không có':'')]])}
    <h4 class="sub-heading">Thời gian và nhân sự</h4>
    ${grid([['Bắt đầu dự kiến',g.start_at],['Kết thúc dự kiến',g.end_at],['Bắt đầu thực thi',g.actual_start_at],['Kết thúc thực thi',g.actual_end_at],['Người tạo',g.creator],['Đơn vị tạo',g.unit],['Người CAB',g.cab_user],['Người thực hiện',g.executor],['Đơn vị thực hiện',g.executor_unit],['Khu vực',[g.country,g.province].filter(Boolean).join(' · ')]])}
    ${g.description?`<h4 class="sub-heading">Mô tả</h4><article class="document cr-description"><p class="preserve-lines">${e(g.description)}</p></article>`:''}
    <h4 class="sub-heading">Node mạng tác động · ${nodes.length} node</h4>
    <div class="table-wrap"><table><thead><tr><th>Node</th><th>IP</th><th>Đối chiếu MOP</th></tr></thead><tbody>${nodes.slice(0,NODE_PREVIEW).map(nodeRow).join('')||'<tr><td colspan="3">CR chưa khai báo node tác động.</td></tr>'}</tbody></table></div>
    ${nodes.length>NODE_PREVIEW?`<details class="cr-more-nodes"><summary>Xem thêm ${nodes.length-NODE_PREVIEW} node</summary><div class="table-wrap"><table><tbody>${nodes.slice(NODE_PREVIEW).map(nodeRow).join('')}</tbody></table></div></details>`:''}
    <h4 class="sub-heading">WorkOrder</h4>
    ${(g.workorders||[]).length?`<div class="table-wrap"><table><thead><tr><th>Mã WO</th><th>Loại / Nhóm</th><th>Trạng thái</th><th>Thời gian</th></tr></thead><tbody>${g.workorders.map(w=>`<tr><td class="mono">${e(w.id)}</td><td>${e(w.type)}<small>${e(w.group)}</small></td><td>${e(w.status)}</td><td>${e(w.start_at)}<small>đến ${e(w.end_at)}</small></td></tr>`).join('')}</tbody></table></div>`:'<div class="empty">CR chưa có WorkOrder.</div>'}
    <h4 class="sub-heading">Tệp đính kèm · ${d.attachments.length} file</h4>
    <div class="table-wrap"><table><thead><tr><th>Loại</th><th>Tên file</th><th>SHA-256</th><th></th></tr></thead><tbody>${d.attachments.map(a=>`<tr><td>${e(roles[a.role]||a.role)}</td><td class="attachment-name">${e(a.filename)}</td><td><code title="${e(a.sha256)}">${e(a.sha256.slice(0,12))}</code></td><td><a class="cr-code-link" href="${e(a.url)}">Tải file</a></td></tr>`).join('')}</tbody></table></div>`;
}
