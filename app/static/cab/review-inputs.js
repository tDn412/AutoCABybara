'use strict';
function downloadReviewJSON(name,value){
  const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function reviewDataTemplate(kind,d){
  const suggestions=d.autocab?.suggestions||{};
  const nodes=[...new Map((d.mops||[d.mop]).flatMap(m=>m.nodes||[]).filter(n=>n.name&&n.name!=='Chung / chưa xác định').map(n=>[n.name,n])).values()];
  if(kind==='fields')return Object.fromEntries(Object.entries(suggestions).map(([k,v])=>[k,{value:v.value,evidence_refs:v.evidence_refs}]));
  if(kind==='topology')return {source:'',version:'',scope:'',coverage_complete:false,assets:nodes.map((n,i)=>({id:`device-${i+1}`,name:n.name,ip:n.ip||null,confirmed:false,evidence_refs:[]})),dependencies:[]};
  return {source:'',version:'',scope:'',coverage_complete:false,records:[{cr_id:d.cr.id,start_at:null,end_at:null,targets:nodes.map(n=>n.name),services:[],evidence_refs:[]}]};
}
function mountReviewInputs(target){
  const d=state.data,cr=state.active;
  const section=document.createElement('section');section.className='review-tools';
  const suggestions=d.autocab.suggestions||{},confirmed=d.autocab.review.fields||{};
  section.innerHTML=`<h3>Dữ liệu cần xác nhận trước AutoCAB</h3><p>Gợi ý lấy từ hồ sơ chưa phải dữ liệu được xác nhận. Chọn từng trường đã đối chiếu, ghi người rà soát và nguồn. Các trường còn thiếu có thể bổ sung ở biểu mẫu CAB hoặc nhập JSON.</p><form class="source-confirm">${reviewIdentity()}${Object.entries(suggestions).map(([k,v])=>`<label><input type="checkbox" name="selected" value="${e(k)}" ${confirmed[k]?'disabled':''}> ${e(k)} · ${confirmed[k]?'Đã xác nhận':e(JSON.stringify(v.value))}<small>${e(v.evidence_refs.join(', '))}</small></label>`).join('')}<button type="submit" class="button secondary">Xác nhận các trường đã chọn</button><p role="status"></p></form><details><summary>Nhập các trường CAB có dẫn chứng</summary><p>JSON dạng {"tên_trường":{"value":giá_trị,"evidence_refs":["nguồn"]}}. Chỉ nhập các giá trị đã kiểm tra; không dùng mặc định thay bằng chứng.</p><form class="fields-import">${reviewIdentity()}<input name="file" type="file" accept=".json,application/json" required><button type="submit" class="button secondary">Kiểm tra và xác nhận</button><p role="status"></p></form></details><p>Mẫu điền theo CR: <button type="button" data-template="fields">Trường CAB</button> <button type="button" data-template="topology">Topology</button> <button type="button" data-template="schedule">Lịch CR</button></p><p>Topology/lịch là mẫu chưa xác nhận, cần điền nguồn, phiên bản và dẫn chứng thật trước khi nhập. Nhập topology và loại tác động tại tab Node mạng tác động; nhập lịch dưới thanh AutoCAB.</p>`;
  target.prepend(section);
  section.querySelectorAll('[data-template]').forEach(b=>b.onclick=()=>downloadReviewJSON(`${cr}-${b.dataset.template}.json`,reviewDataTemplate(b.dataset.template,d)));
  async function save(form,records){
    if(!Object.keys(records).length)throw new Error('Chọn ít nhất một trường.');
    const fields=new FormData(form);let revision=d.autocab.review.revision,saved=0;
    const keys=Object.keys((cabSchema||(cabSchema=await api('/api/autocab/review-schema'))).schema.properties);
    for(const [key,record] of Object.entries(records)){
      if(!keys.includes(key)||!record||!Object.hasOwn(record,'value')||!Array.isArray(record.evidence_refs)||!record.evidence_refs.length||record.evidence_refs.some(x=>typeof x!=='string'||!x.trim()))throw new Error(`Trường ${key} cần giá trị hợp lệ và dẫn chứng.`);
    }
    try{
      for(const [target,value] of Object.entries(records)){
        if(state.active!==cr)throw new Error('CR đã đổi; dừng xác nhận.');
        await api(`/api/crs/${encodeURIComponent(cr)}/autocab/corrections`,{snapshot_id:d.snapshot.snapshot_id,expected_revision:revision,actor:fields.get('actor'),reason:fields.get('reason'),kind:'FIELD_CONFIRM',target,value});
        revision++;saved++;form.querySelector('[role=status]').textContent=`Đã lưu ${saved}/${Object.keys(records).length} trường.`;
      }
    }finally{if(saved&&state.active===cr)await selectCr(cr,true);}
  }
  const source=section.querySelector('.source-confirm');
  reviewFormSubmit(source,data=>save(source,Object.fromEntries(data.getAll('selected').map(key=>[key,{value:suggestions[key].value,evidence_refs:suggestions[key].evidence_refs}]))));
  const imported=section.querySelector('.fields-import');
  reviewFormSubmit(imported,async data=>{
    const file=data.get('file');if(file.size>2000000)throw new Error('File tối đa 2 MB.');
    const records=JSON.parse(await file.text());if(!records||Array.isArray(records)||typeof records!=='object')throw new Error('File phải là object các trường CAB.');
    return save(imported,records);
  });
}
if(typeof module!=='undefined')module.exports={reviewDataTemplate};
