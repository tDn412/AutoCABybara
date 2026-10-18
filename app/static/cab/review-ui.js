'use strict';
let cabSchema;
function limitedFindings(items, limit){return (items||[]).slice(0,limit??state.findingLimit);}
function scenarioIndexRequired(selection){return selection==='all';}
function reviewIdentity(){
  return `<label>Người rà soát (tự khai báo tại máy)<input name="actor" required maxlength="120"></label><label>Lý do / tài liệu đối chiếu<input name="reason" required minlength="3" maxlength="2000"></label>`;
}
async function submitOverlay(form, kind, target, value){
  const cr=state.active, snapshot=state.data.snapshot;
  const fields=new FormData(form);
  await api(`/api/crs/${cr}/autocab/corrections`,{
    snapshot_id:snapshot.snapshot_id,expected_revision:state.data.autocab.review.revision,
    actor:fields.get('actor'),reason:fields.get('reason'),kind,target,value,
  });
  if(state.active===cr)await selectCr(cr,true);
  toast('Đã lưu vào lịch sử rà soát. Chạy lại hỗ trợ CAB để cập nhật kết quả.');
}
function reviewFormSubmit(form, callback){
  form.addEventListener('submit',async event=>{
    event.preventDefault();const button=form.querySelector('button[type=submit]');
    if(button)button.disabled=true;
    try{await callback(new FormData(form));}catch(err){error(err.message);}
    finally{if(button)button.disabled=false;}
  });
}
function evidenceInput(){return '<label>Bằng chứng (file / sheet / ô / mục LLD)<input name="evidence" required></label>';}
function effectiveMops(data){
  const corrections=data.autocab?.review?.steps||{};
  return (data.mops||[data.mop]).map(mop=>{
    const steps=mop.steps.map(raw=>{
      const saved=corrections[raw.uid];
      if(!saved)return raw;
      const changes=Object.fromEntries(['phase','node','ip','action'].filter(key=>Object.hasOwn(saved,key)).map(key=>[key,saved[key]]));
      return {...raw,...changes,review_original:raw};
    });
    const nodes=[...new Map(steps.map(step=>[`${step.node}\u001f${step.ip||''}`,{name:step.node,ip:step.ip}])).values()];
    return {...mop,steps,nodes};
  });
}
function correctionEvidence(step){
  if(!step.review_original)return '';
  const original=step.review_original;
  return `<details><summary>Đã sửa khi rà soát · xem giá trị gốc</summary><pre>${e(JSON.stringify(Object.fromEntries(['phase','node','ip','action'].map(key=>[key,original[key]])),null,2))}</pre></details>`;
}
function reviewSteps(){return (state.data.mops||[state.data.mop]).flatMap(m=>m.steps.map(s=>({...s,filename:m.filename})));}
function stepOptions(){return reviewSteps().map(s=>`<option value="${e(s.uid)}">${e(s.filename)} · ${e(s.source)} · ${e(s.node)} · ${e(s.command.slice(0,65))}</option>`).join('');}
function mountGroupedFindings(target){
  const advisory=state.data.autocab?.latest;
  if(!advisory?.summary?.groups||advisory.stale)return;
  const groups=advisory.summary.groups;
  const section=document.createElement('section');section.className='review-tools';
  section.innerHTML=`<h3>Cảnh báo đã đối chiếu ngữ cảnh</h3><p>${advisory.summary.alert_count} cảnh báo · ${groups.length} nhóm · ${advisory.summary.note_count} ghi chú/chú giải riêng.</p>${groups.slice(0,state.findingLimit).map(g=>`<details><summary>${e(g.severity)} · ${e(g.title)} · ${g.count} trường hợp</summary><p>${e(g.detail)}</p><p>${e(g.evidence_refs.join(', '))}</p>${[...new Set(g.step_uids)].slice(0,12).map(uid=>`<button class="evidence-link" data-step-uid="${e(uid)}">Xem bước nguồn ${e(uid)}</button>`).join('')}</details>`).join('')||'<p>Chưa có cảnh báo trong phạm vi đã xử lý.</p>'}`;
  target.querySelectorAll('.findings').forEach(list=>{
    const disclosure=document.createElement('details');
    disclosure.innerHTML='<summary>Phát hiện/chú giải gốc · giữ để truy vết, chưa gom theo ngữ cảnh</summary>';
    list.before(disclosure);disclosure.append(list);
  });
  target.querySelectorAll('.table-count').forEach(x=>x.hidden=true);
  target.prepend(section);
}
function mountReviewTools(target){
  const d=state.data, review=d.autocab?.review;if(!review)return;
  const panel=document.createElement('section');panel.className='review-tools';
  panel.innerHTML=`<h3>Rà soát CAB · phiên bản ${review.revision}</h3>
    <details><summary>Xác nhận dữ liệu cho quy tắc CAB</summary><form id="cab-fields-form">${reviewIdentity()}<label>Trường cần xác nhận<select name="field" required><option value="">Đang lấy danh sách trường…</option></select></label><p class="field-description"></p><div class="field-editor"></div>${evidenceInput()}<button type="submit" class="button secondary">Lưu xác nhận</button></form></details>
    <details><summary>Sửa node hoặc phân loại của bước</summary><form id="step-correction-form">${reviewIdentity()}<label>Bước nguồn<select name="step">${stepOptions()}</select></label><label>Trường<select name="field"><option value="phase">Giai đoạn</option><option value="node">Node</option><option value="ip">IP</option><option value="action">Mô tả hành động</option></select></label><label>Giá trị mới<input name="value" required placeholder="before / change / after / rollback / unknown"></label><button type="submit" class="button secondary">Lưu correction</button></form></details>
    <details><summary>Chấp nhận hoặc bác gợi ý LLM</summary><form id="annotation-review-form">${reviewIdentity()}<label>Gợi ý<select name="finding">${(d.autocab.latest?.findings||[]).filter(f=>f.origin==='AUTOCAB_LLM').map(f=>`<option value="${e(f.id)}">${e(f.title)} · ${e(f.step_uid)} · ${e(review.annotations[f.id]?.decision||'Chưa rà soát')}</option>`).join('')}</select></label><label>Quyết định<select name="decision"><option value="ANNOTATION_ACCEPT">Chấp nhận gợi ý</option><option value="ANNOTATION_REJECT">Bác gợi ý</option></select></label><p>Quyết định được lưu cùng nội dung gợi ý. Dùng correction nếu cần đổi phân loại bước.</p><button type="submit" class="button secondary">Lưu quyết định</button></form></details>
    <details><summary>Lịch sử người thao tác (${review.events.length})</summary>${review.events.slice().reverse().map(item=>`<article class="review-entry"><strong>${e(item.actor)} · ${e(item.kind)}</strong><small>${e(item.created_at)} · revision ${item.revision} · danh tính tự khai báo</small><p>${e(item.reason)}</p><pre>${e(JSON.stringify({target:item.target,previous:item.previous_value,value:item.new_value},null,2))}</pre></article>`).join('')||'<p>Chưa có thao tác.</p>'}</details>
    <a class="button secondary" href="/api/crs/${encodeURIComponent(state.active)}/autocab/review-export">Xuất hồ sơ rà soát JSON</a>`;
  target.prepend(panel);
  mountGroupedFindings(target);
  mountReviewInputs(target);
  const fieldForm=panel.querySelector('#cab-fields-form');
  const active=state.active;
  (async()=>{try{
    cabSchema=cabSchema||await api('/api/autocab/review-schema');
    if(state.active!==active||!fieldForm.isConnected)return;
    const properties=cabSchema.schema.properties;
    fieldForm.elements.field.innerHTML=Object.keys(properties).filter(k=>k!=='domain_specific_data').map(k=>`<option value="${e(k)}">${e(properties[k].description||k)} (${e(k)})</option>`).join('');
    const editor=()=>{
      const key=fieldForm.elements.field.value;
      let spec=properties[key]; if(spec.$ref)spec=cabSchema.schema.$defs[spec.$ref.split('/').pop()];
      const previous=review.fields[key]?.value;
      const suggestion=d.autocab?.suggestions?.[key];
      fieldForm.querySelector('.field-description').textContent=(properties[key].description||key)+(suggestion&&previous===undefined?(suggestion.state==='EXTRACTED'?' · Máy đang dùng giá trị trích từ hồ sơ; xác nhận giá trị khác để ghi đè.':' · Đã điền gợi ý từ hồ sơ (chưa xác nhận); BO vẫn phải xác nhận.'):'');
      fieldForm.querySelector('.field-editor').innerHTML=spec.enum?`<label>Giá trị<select name="value">${spec.enum.map(v=>`<option>${e(v)}</option>`).join('')}</select></label>`:spec.type==='boolean'?'<label>Giá trị<select name="value"><option value="">Chưa xác nhận</option><option value="true">Có</option><option value="false">Không</option></select></label>':`<label>${spec.type==='object'||spec.type==='array'?'Giá trị JSON (khai báo đầy đủ các trường)':'Giá trị'}<textarea name="value" required></textarea></label>`;
      const initial=previous===undefined?suggestion?.value:previous;
      fieldForm.elements.value.value=initial===undefined?'':typeof initial==='object'?JSON.stringify(initial,null,2):String(initial);
      fieldForm.elements.evidence.value=previous===undefined&&suggestion?(suggestion.evidence_refs||[]).join(', '):'';
      fieldForm.dataset.type=key==='ocs_checklist'?'object':spec.type||'string';
      if(initial===undefined&&spec.type==='object'&&spec.properties){fieldForm.elements.value.value=JSON.stringify(Object.fromEntries(Object.keys(spec.properties).map(k=>[k,null])),null,2);}
    };
    fieldForm.elements.field.addEventListener('change',editor);editor();
  }catch(err){fieldForm.querySelector('.field-description').textContent=err.message;}})();
  reviewFormSubmit(fieldForm, data=>{
    let value=data.get('value');const type=fieldForm.dataset.type;
    if(['object','array','boolean','integer','number'].includes(type))value=JSON.parse(value);
    return submitOverlay(fieldForm,'FIELD_CONFIRM',data.get('field'),{value,evidence_refs:[data.get('evidence')]});
  });
  const correction=panel.querySelector('#step-correction-form');
  reviewFormSubmit(correction,data=>submitOverlay(correction,'STEP_CORRECT',data.get('step'),{[data.get('field')]:data.get('value')}));
  const annotation=panel.querySelector('#annotation-review-form');
  reviewFormSubmit(annotation,data=>submitOverlay(annotation,data.get('decision'),data.get('finding'),null));
  const groups=d.autocab.latest?.cab_evaluation?.groups||[];
  if(groups.length)panel.insertAdjacentHTML('beforeend',`<h4>Đánh giá từng nhóm quy tắc</h4>${groups.map(g=>`<p><strong>${e(g.group)}: ${e(g.status)}</strong> ${e((g.questions||g.missing_fields).join(', '))}</p>`).join('')}`);
}
function mountTopologyTools(target){
  const review=state.data.autocab?.review;if(!review)return;
  const panel=document.createElement('section');panel.className='review-tools';
  panel.innerHTML=`<h3>Topology và ảnh hưởng dọc</h3>${state.data.autocab.latest?.stale?'<p role="status">Kết quả ảnh hưởng bên dưới đã cũ. Chạy lại hỗ trợ CAB theo dữ liệu đã xác nhận mới nhất.</p>':''}<p>Nguồn offline: ${e(review.topology?.source||'Chưa nhập')} · ${e(review.topology?.version||'')}</p>
    <details><summary>Nhập topology từ tài liệu inventory / LLD</summary><form id="topology-form">${reviewIdentity()}<label>File JSON<input type="file" name="file" accept=".json,application/json" required></label><p>Gồm version, source, assets và dependencies. Node/quan hệ chỉ được dùng khi confirmed=true và có evidence_refs.</p><button class="button secondary" type="submit">Kiểm tra và lưu topology</button></form></details>
    <details><summary>Xác nhận loại tác động và phạm vi node</summary><form id="effect-form">${reviewIdentity()}<label>Bước<select name="step">${stepOptions()}</select></label><label>Tác động<select name="effect"><option value="UNKNOWN">Chưa xác định</option><option value="NODE_UNAVAILABLE">Node gián đoạn hoàn toàn</option><option value="OBSERVABILITY_ONLY">Chỉ thay đổi giám sát, không kết luận gián đoạn</option></select></label><label>Site (nếu cần phân biệt)<input name="site"></label><label>VRF (nếu cần phân biệt)<input name="vrf"></label>${evidenceInput()}<button class="button secondary" type="submit">Lưu xác nhận tác động</button></form></details>
    <div class="vertical-impact">${(state.data.autocab.latest?.impact_evaluation||[]).map(item=>`<article><h4>${e(item.step_uid)}</h4><p>${e(item.resolution.status)} · ${e(item.status)} · ${e(item.effect)}</p>${item.paths.map(path=>`<ol>${path.assets.map(asset=>`<li>${e(asset)}</li>`).join('')}</ol><p>Bằng chứng: ${e(path.evidence_refs.join(', '))}</p>`).join('')||'<p>Chưa có đường ảnh hưởng đủ bằng chứng.</p>'}</article>`).join('')||'<p>Chạy hỗ trợ CAB sau khi xác nhận topology và loại tác động.</p>'}</div>`;
  target.append(panel);
  const topology=panel.querySelector('#topology-form');
  reviewFormSubmit(topology,async data=>{
    const file=data.get('file');if(file.size>2000000)throw new Error('Topology tối đa 2 MB.');
    return submitOverlay(topology,'TOPOLOGY_IMPORT','topology',JSON.parse(await file.text()));
  });
  const effect=panel.querySelector('#effect-form');
  reviewFormSubmit(effect,data=>submitOverlay(effect,'EFFECT_CONFIRM',data.get('step'),{
    value:data.get('effect'),site:data.get('site'),vrf:data.get('vrf'),evidence_refs:[data.get('evidence')],
  }));
}
