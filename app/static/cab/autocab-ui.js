'use strict';
(function(root) {
  const steps=[['INTAKE','Kiểm tra hồ sơ'],['POLICY','Quy định áp dụng'],['CAB_RULES','Đánh giá tuân thủ'],['MOP','Kiểm tra MOP'],['IMPACT','Phân tích ảnh hưởng'],['COORDINATION','Kiểm tra phối hợp'],['AI_REVIEW','Đánh giá AI'],['SUMMARY','Tổng hợp đánh giá']];
  const labels={PENDING:'Chờ chạy',RUNNING:'Đang chạy',COMPLETE:'Hoàn tất',FAILED:'Lỗi',BLOCKED:'Bị chặn',SKIPPED:'Bỏ qua',PARTIAL:'Một phần',NOT_EVALUABLE:'Chưa đủ dữ liệu',DISABLED:'Không yêu cầu',QUEUED:'Đang chờ',VIOLATIONS:'Có vi phạm'};
  const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  // Render the policy excerpt without trusting source HTML or loading a CDN.
  function markdownInline(value) {
    const tokens=[];
    const token=html=>`\u0000${tokens.push(html)-1}\u0000`;
    let text=String(value).replace(/`([^`]+)`/g,(_,code)=>token(`<code>${escape(code)}</code>`));
    text=escape(text).replace(/&lt;br\s*\/?&gt;/gi,'<br>')
      .replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>')
      .replace(/\*([^*\n]+)\*/g,'<em>$1</em>');
    return text.replace(/\u0000(\d+)\u0000/g,(_,index)=>tokens[index]||'');
  }
  function renderMarkdown(value) {
    const lines=String(value??'').replace(/\r\n?/g,'\n').split('\n');
    const output=[],lists=[];
    const closeList=()=>{const list=lists.pop();output.push(`</li></${list.tag}>`);};
    const closeLists=()=>{while(lists.length)closeList();};
    const cells=line=>line.trim().replace(/^\|/,'').replace(/\|$/,'').split('|').map(cell=>cell.trim());
    const separator=line=>/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
    for(let i=0;i<lines.length;i++) {
      const line=lines[i];
      if(!line.trim())continue;
      const fence=line.match(/^\s*```/);
      if(fence){
        closeLists();const code=[];
        while(++i<lines.length&&!/^\s*```/.test(lines[i]))code.push(lines[i]);
        output.push(`<pre><code>${escape(code.join('\n'))}</code></pre>`);continue;
      }
      if(/^\s*\|.*\|\s*$/.test(line)) {
        closeLists();const rows=[];
        while(i<lines.length&&/^\s*\|.*\|\s*$/.test(lines[i]))rows.push(lines[i++]);
        i--;const hasHeader=rows.length>1&&separator(rows[1]);
        const row=(text,tag)=>`<tr>${cells(text).map(cell=>`<${tag}>${markdownInline(cell)}</${tag}>`).join('')}</tr>`;
        output.push(`<div class="autocab-markdown-table" tabindex="0" role="region" aria-label="Bảng quy định"><table>${hasHeader?`<thead>${row(rows.shift(),'th')}</thead>`:''}<tbody>${rows.filter(text=>!separator(text)).map(text=>row(text,'td')).join('')}</tbody></table></div>`);continue;
      }
      const item=line.match(/^(\s*)([-+*]|\d+[.)])\s+(.+)$/);
      if(item){
        const indent=item[1].replace(/\t/g,'    ').length,tag=/^\d/.test(item[2])?'ol':'ul';
        while(lists.length&&lists[lists.length-1].indent>indent)closeList();
        if(lists.length&&lists[lists.length-1].indent===indent&&lists[lists.length-1].tag!==tag)closeList();
        if(!lists.length||lists[lists.length-1].indent<indent){
          output.push(`<${tag}${tag==='ol'?` start="${parseInt(item[2],10)}"`:''}><li>`);lists.push({indent,tag});
        }else output.push('</li><li>');
        output.push(markdownInline(item[3]));continue;
      }
      // Indented prose belongs to the preceding list item in policy checklists.
      if(lists.length&&/^\s+\S/.test(line)){
        const indent=line.match(/^\s*/)[0].replace(/\t/g,'    ').length;
        while(lists.length&&lists[lists.length-1].indent>=indent)closeList();
        output.push(`<p>${markdownInline(line.trim())}</p>`);continue;
      }
      closeLists();
      const heading=line.match(/^\s{0,3}(#{1,6})\s+(.+)$/);
      if(heading){const level=Math.max(3,heading[1].length);output.push(`<h${level}>${markdownInline(heading[2])}</h${level}>`);}
      else if(/^\s*([-*_])(?:\s*\1){2,}\s*$/.test(line))output.push('<hr>');
      else if(/^\s*>\s?/.test(line))output.push(`<blockquote>${markdownInline(line.replace(/^\s*>\s?/,''))}</blockquote>`);
      else output.push(`<p>${markdownInline(line)}</p>`);
    }
    closeLists();return output.join('');
  }
  // Quy tắc kiểm tra phía giao diện, trùng với backend (app/kb/feedback.py); backend vẫn kiểm tra lại.
  function verdictCheck(machine,choice,reason){
    if(!['PASS','FAIL','NOT_APPLICABLE'].includes(choice))return 'Chọn kết luận cho CR này.';
    if(['PASS','FAIL','NOT_APPLICABLE'].includes(machine)&&machine!==choice&&String(reason||'').trim().length<3)return 'Cần ghi lý do (từ 3 ký tự) khi kết luận khác với máy.';
    return '';
  }
  function dependCheck(depends,reason){
    return (depends||[]).length||String(reason||'').trim().length>=3?'':'Chọn đặc trưng mà tiêu chí phụ thuộc, hoặc ghi lý do (từ 3 ký tự).';
  }
  function applyKbPatch(queue,criterionId,patch){
    for(const list of ['pending','violations','passed','settled'])for(const item of (queue&&queue[list])||[])if(item.criterion_id===criterionId)Object.assign(item,patch);
  }
const KB_FEATURES={domain:'Mảng',actions:'Loại thao tác',node_roles:'Vai trò node',vendors:'Hãng thiết bị',has_ha_pair:'Có cặp dự phòng',first_time:'Lần đầu'};
const VERDICT_LABEL={PASS:'Đạt',FAIL:'Không đạt',NOT_APPLICABLE:'Không áp dụng cho CR này'};
const critHtml=q=>{const st=q.status||{counts:{},votes:0,confidence:0},cnt=st.counts||{},lab={REQUIRED:'Bắt buộc',NOT_APPLICABLE:'Không áp dụng',CONTEXTUAL:'Phụ thuộc'};
const vlab={...VERDICT_LABEL,UNSURE:'Máy chưa chắc'};
const mv=q.my_verdict,ma=q.my_applicability,dep=(ma&&ma.choice==='CONTEXTUAL')?ma.depends_on||[]:[];
const verdict=q.verdict?`<p class="crit-verdict"><span class="verdict v-${escape(q.verdict)}">${escape(vlab[q.verdict]||q.verdict)}</span> <small>${escape(q.method==='rule'?'chấm bằng code':'chấm bằng LLM'+(q.agreement?` (${escape(q.agreement)} lượt đồng ý)`:''))}</small> ${escape(q.reason||'')}</p>`:'';
const ask=!st.settled||q.audit;
const applyBtn=k=>`<button type="button" class="button secondary ${ma&&ma.choice===k?'picked':''}" data-kbapply="${k}">${lab[k]}</button>`;
return `<div class="crit" data-crit="${escape(q.criterion_id)}" data-machine="${escape(q.verdict||'')}" data-verdict="${escape(mv?mv.bo_verdict:'')}"><p class="crit-stmt">${escape(q.statement)}</p>${verdict}
<p class="crit-tally">Phiếu: Bắt buộc ${cnt.REQUIRED||0} · Không áp dụng ${cnt.NOT_APPLICABLE||0} · Phụ thuộc ${cnt.CONTEXTUAL||0} · độ tin cậy ${Math.round((st.confidence||0)*100)}%${st.settled?` · <strong>đã chốt: ${escape(lab[st.state]||'')}</strong>`:(st.votes?` · còn thiếu ${st.needs} phiếu cho lựa chọn dẫn đầu`:'')}</p>
<div class="crit-kb"><p class="crit-kb-title"><strong>Kết luận cho CR này</strong></p>
              <p class="crit-actions">${Object.keys(VERDICT_LABEL).map(k=>`<button type="button" class="button secondary ${mv&&mv.bo_verdict===k?'picked':''}" data-kbverdict="${k}">${VERDICT_LABEL[k]}</button>`).join(' ')}</p>
              <textarea class="crit-reason" data-kbreason="verdict" rows="2" placeholder="Lý do (bắt buộc nếu khác với kết luận của máy)">${escape(mv?mv.reason:'')}</textarea>
              <p><button type="button" class="button" data-kbsave="verdict">Lưu kết luận</button> <small class="crit-msg" data-kbmsg="verdict">${mv?'Đã lưu':''}</small></p></div>
${ask?`<div class="crit-kb"><p class="crit-kb-title"><strong>Tiêu chí này có áp dụng chung cho loại CR như CR này không?</strong></p>
              <p class="crit-actions">${applyBtn('REQUIRED')} ${applyBtn('NOT_APPLICABLE')}${ma&&ma.choice!=='CONTEXTUAL'?' <small>Đã lưu</small>':''}</p>
              <details class="crit-depend" ${ma&&ma.choice==='CONTEXTUAL'?'open':''}><summary>Phụ thuộc, cần nêu rõ</summary>
                <p class="crit-hint">Chọn đặc trưng của CR mà việc áp dụng phụ thuộc vào. Nếu không có đặc trưng nào phù hợp, chỉ ghi lý do: hệ thống sẽ ghi nhận là còn thiếu đặc trưng.</p>
                <p class="crit-features">${Object.keys(KB_FEATURES).map(f=>`<label><input type="checkbox" data-kbfeature="${f}" ${dep.includes(f)?'checked':''}> ${KB_FEATURES[f]}</label>`).join(' ')}</p>
                <textarea class="crit-reason" data-kbreason="depend" rows="2" placeholder="Lý do / mô tả khi áp dụng">${escape(ma&&ma.choice==='CONTEXTUAL'?ma.reason:'')}</textarea>
                <p><button type="button" class="button secondary" data-kbsave="depend">Lưu</button> <small class="crit-msg" data-kbmsg="depend">${ma&&ma.choice==='CONTEXTUAL'?'Đã lưu':''}</small></p></details></div>`:''}
<details><summary>${q.instances.length} trường hợp cụ thể${q.evidence?' · có dẫn chứng':''}</summary>${q.evidence?`<p class="mono">${escape(q.evidence)}</p>`:''}<ul>${q.instances.map(x=>`<li><strong>${escape(x.source==='rule'?'kiểm tra tự động':'LLM')}</strong> ${escape(x.title)}${x.evidence?` <code>${escape(String(x.evidence).slice(0,80))}</code>`:''}</li>`).join('')}</ul></details></div>`;};
  const active=job=>!!job&&['QUEUED','RUNNING'].includes(job.status);
  function mergeEvents(current, incoming) {
    return [...new Map([...current,...incoming].map(item=>[item.seq,item])).values()].sort((a,b)=>a.seq-b.seq);
  }
  const GROUP_LABELS={TIME_SEQUENCE:'Tiến trình thời gian T0–T3',DAYTIME:'Giới hạn tác động ban ngày',DOMAIN_WINDOW:'Khung giờ theo mảng',BILLING:'Ngày chặn cắt cước',CONCURRENCY:'Tỷ lệ tác động đồng thời',HA:'Cặp dự phòng Active/Standby',PILOT:'Thử nghiệm lần đầu & quy mô',ROLLBACK:'SLA rollback',SAFEGUARDS:'Kiểm soát cốt lõi',OCS_CHECKLIST:'Checklist OCS'};
  const BLOCKING=['ERROR','HIGH','CRITICAL','BLOCKING'];
  const sevStatus=sev=>BLOCKING.includes(sev)?'fail':['WARNING','MEDIUM'].includes(sev)?'warn':'info';
  const STAGE_STATUS={COMPLETE:'pass',PARTIAL:'warn',NOT_EVALUABLE:'unknown',FAILED:'fail',DISABLED:'info'};
  // Stepper colour from the findings: red = blocking finding, amber = warning or a question for the BO,
  // grey = nothing could be evaluated, green = only passes/notes. MOP lists only problems, so a pass ratio would mislead.
  // Five-step evaluation (advisory.evaluation, app/advisor/evaluation.py): result and coverage are shown separately.
  const COVERAGE_LABEL={FULL:'đủ dữ liệu',PARTIAL:'chạy một phần',NONE:'không chạy được',NOT_RUN:'không chạy'};
  const STEP_NAMES={DOCS:'Hồ sơ',MOP:'Kịch bản MOP',IMPACT:'Ảnh hưởng & lịch',RULES:'QĐ 1703',AI:'Rà soát AI'};
  function evalStepVerdict(step){
    const c=step.counts||{},cov=step.coverage||{};
    const sub=(COVERAGE_LABEL[cov.status]||cov.status||'')+(cov.demo_data?' · dữ liệu giả lập':'');
    if(cov.status==='NONE'||cov.status==='NOT_RUN')return {cls:'neutral',label:sub.charAt(0).toUpperCase()+sub.slice(1),sub:''};
    const n=(step.problems||[]).length;
    if(c.block)return {cls:'failed',label:`${n} vấn đề · có lỗi chặn`,sub};
    if(n)return {cls:'warning',label:`${n} vấn đề cần xem`,sub};
    return {cls:cov.status==='FULL'?'complete':'ask',label:'Không có vấn đề',sub};
  }
  function problemCards(evaluation,stepId){
    const step=(evaluation?.steps||[]).find(s=>s.id===stepId);if(!step)return [];
    const keys=new Set(step.problems||[]);
    return (evaluation.problems||[]).filter(p=>keys.has(p.key)).map(p=>({
      title:p.title,status:p.level==='BLOCK'?(p.demo_data?'unknown':'fail'):'warn',
      desc:[p.count>1?`${p.count} phát hiện`:'',(p.nodes||[]).length?`Node: ${p.nodes.slice(0,6).join(', ')}${p.nodes.length>6?'…':''}`:'',
            p.sources?.includes('AI')&&!p.sources.includes('CODE')?'chỉ AI nêu (tham khảo, không chặn)':'kiểm tra bằng code',
            p.demo_data?'dựa trên dữ liệu giả lập, cần xác minh':'',p.steps?.length>1?`cùng xuất hiện ở: ${p.steps.map(x=>STEP_NAMES[x]||x).join(', ')}`:''].filter(Boolean).join(' · '),
      detail:p.detail||'',items:(p.evidence_refs||[]).map(ref=>({label:'Nguồn',text:ref,status:'info'}))}));
  }
  function conclusionHtml(evaluation,stale){
    const c=evaluation?.conclusion;if(!c)return '';
    const cls={RETURN:'failed',CONFIRM:'ask',APPROVE:'complete'}[c.hint]||'neutral';
    const chair=c.chair||{};
    const list=(title,items)=>items.length?`<div class="conclusion-block"><h4>${escape(title)}</h4><ul>${items.map(x=>`<li>${escape(x)}</li>`).join('')}</ul></div>`:'';
    return `<div class="conclusion-head ${cls}"><span class="conclusion-label">${escape(c.label)}</span>${stale?'<span class="conclusion-stale">Kết quả đã cũ · cần đánh giá lại</span>':''}
        <span class="conclusion-counts">${c.counts?.block||0} vấn đề chặn · ${c.counts?.warn||0} cần xem · ${c.counts?.questions||0} câu hỏi</span></div>
      <div class="conclusion-body">
        ${list('Lý do',c.reasons||[])}
        ${list('Cần BO trả lời',(c.questions||[]).map(q=>q.text))}
        ${list('Lưu ý',c.notes||[])}
        <div class="conclusion-block"><h4>Cấp chủ trì CAB đề xuất</h4><p><strong>${escape(chair.label||'—')}</strong>${chair.basis?.length?` · ${escape(chair.basis.join(', '))}`:''}</p>
          <p class="conclusion-muted">${escape(chair.scope||'')} (${escape(chair.ref||'')})${chair.unresolved_nodes?.length?` · chưa xác định trên DCIM: ${escape(chair.unresolved_nodes.join(', '))}`:''}</p></div>
        <p class="conclusion-muted">${escape(c.scope||'')}</p>
      </div>`;
  }
  function stageVerdict(stageId,list){
    const n=status=>list.filter(c=>c.status===status).length;
    if(n('fail'))return {cls:'failed',label:`${n('fail')} lỗi chặn`};
    if(n('unknown'))return {cls:'ask',label:stageId==='rules'?`Cần BO trả lời ${n('unknown')} nhóm`:'Thiếu dữ liệu'};
    if(list.score&&list.score.pass<list.score.total)return {cls:'ask',label:`${list.score.pass}/${list.score.total} tiêu chí đạt`};
    if(n('warn'))return {cls:'warning',label:`${n('warn')} cảnh báo`};
    if(list.length&&list.every(c=>c.status==='skipped'))return {cls:'neutral',label:'Không đánh giá – thiếu nguồn'};
    return {cls:'complete',label:list.score?`${list.score.pass}/${list.score.total} tiêu chí đạt`:'Đạt'};
  }
  // Where a MOP finding points: the Excel cell, node and command of its step; never an internal step id.
  const CELL=/^[^!]+![A-Z]{1,3}\d+$/;
  // One title per kind of problem: a finding's own title names one node/prefix and would misdescribe a card that groups many.
  const MOP_TITLES={
    'XCHK-AFTER-VRF':'Kiểm tra sau xem sai VRF/bảng định tuyến','XCHK-ROLLBACK-REPEATS-CHANGE':'Rollback chạy lại lệnh thay đổi thay vì hoàn tác',
    'XCHK-ROLLBACK-ASYM':'Lệnh thay đổi chưa có lệnh hoàn tác trong rollback','XCHK-ROLLBACK-ORDER':'Rollback xoá tuyến trước khi khôi phục tuyến cũ',
    'XCHK-REMOVE-BEFORE-ADD':'Xoá tuyến cũ trước khi thêm tuyến mới','XCHK-NO-TARGETED-POSTCHECK':'Không có kiểm tra sau cho tuyến đã đổi',
    'XCHK-NO-TARGETED-PRECHECK':'Không đọc trạng thái tuyến trước khi đổi','XCHK-PLACEHOLDER':'Tham số mẫu chưa thay trong lệnh',
    'XCHK-EXPECTED-NEXTHOP':'Next-hop kỳ vọng không khớp cấu hình','XCHK-NO-CHECKS':'Node thiếu health-check trước/sau',
    'XCHK-MANUAL-STEP':'Bước thủ công trong phần thay đổi',
  };
  const codeRank=code=>code.startsWith('XCHK-')?0:code.startsWith('RISK-')?1:2;
  function mopItems(list,steps){
    const groups=new Map();
    list.forEach(f=>{
      const own=steps.get(f.step_uid);
      // the cell the checker names comes first (e.g. the `vrf context` line), the step's own cell otherwise
      const cell=(f.evidence_refs||[]).find(r=>CELL.test(r))||own?.source||'';
      const step=own&&(!cell||own.source===cell)?own:null;
      const node=step?.node||own?.node||'';
      const strip=t=>node?String(t||'').split(node+': ').join(''):String(t||'');
      const key=[cell,strip(f.title),strip(f.detail),cell?'':f.step_uid||''].join('|');
      if(!groups.has(key))groups.set(key,{cell,command:step?.command||'',body:strip(f.detail)||strip(f.title),nodes:[]});
      const g=groups.get(key);
      const short=String(node).split(' - ')[0];
      if(short&&!g.nodes.includes(short))g.nodes.push(short);
    });
    return [...groups.values()].map(g=>{
      const nodes=g.nodes.length>3?`${g.nodes.length} node: ${g.nodes.slice(0,3).join(', ')}…`:g.nodes.join(', ');
      const what=[nodes,g.command?`\`${g.command}\``:''].filter(Boolean).join(' · ');
      return {cell:g.cell,label:g.cell||'Toàn MOP',text:what||g.body,body:g.nodes.length>3?`${g.body}\nNode: ${g.nodes.join(', ')}`:g.body};
    });
  }
  // Every criterion comes from the advisory result. Without a result nothing is shown as passed.
  function getStageCriteria(stageId, r, job, d) {
    const running=active(job);
    // a run in progress has no result yet; the stored one belongs to the previous run
    const advisory=job?.advisory||(running?null:d?.autocab?.latest);
    if(running&&!job?.advisory)return [{id:'—',title:'Đang đánh giá',status:'running',desc:'',
      detail:'Kết quả từng mục hiện khi cả lượt đánh giá chạy xong; xem tiến trình ở nhật ký bên dưới.',items:[]}];
    if(!advisory||advisory.stale){
      return [{id:'—',title:advisory?.stale?'Kết quả đã cũ':'Chưa có kết quả',status:running?'running':'pending',desc:'',
        detail:advisory?.stale?'Hồ sơ đã thay đổi; chạy lại đánh giá.':'Bấm "Đánh giá AutoCAB" để máy kiểm tra hồ sơ.',items:[]}];
    }
    const findings=advisory.findings||[];
    const stages=Object.fromEntries((advisory.stages||[]).map(st=>[st.stage,st]));
    const out=[];
    if(stageId==='mop'){
      const steps=new Map();
      (d?.mops||[]).forEach(m=>(m.steps||[]).forEach(st=>steps.set(st.uid,st)));
      const mine=findings.filter(f=>['BO_RULE','AUTOCAB_LINT'].includes(f.origin));
      const byCode=new Map();
      // grouped by code and level: a downgraded case (saving the config) must not sit inside a warning card of the same code
      mine.forEach(f=>{const k=f.code+'|'+sevStatus(f.severity);if(!byCode.has(k))byCode.set(k,[]);byCode.get(k).push(f);});
      let cards=[...byCode].map(([key,list])=>{
        const code=list[0].code;
        const status=list.map(f=>sevStatus(f.severity)).includes('fail')?'fail':list.some(f=>sevStatus(f.severity)==='warn')?'warn':'info';
        const items=mopItems(list,steps);
        const titles=new Set(list.map(f=>f.title));
        const title=MOP_TITLES[code]||(titles.size>1?list[0].title.replace(/^\S+:\s+/,''):list[0].title);
        return {id:code,title,status,desc:`${items.length} vị trí`+(list.length>items.length?` · ${list.length} trường hợp`:''),
          detail:items.length?'':list[0].detail,items:items.slice(0,50),cells:items.every(i=>i.cell)?items.map(i=>i.cell).sort().join(','):''};
      });
      // Several checkers can flag the same cells for the same problem (parser, linter, cross-check): one card per problem.
      const merged=new Map();
      cards.filter(c=>c.status==='fail'&&c.cells).sort((a,b)=>codeRank(a.id)-codeRank(b.id)).forEach(c=>{
        const first=merged.get(c.cells);
        if(!first){merged.set(c.cells,c);return;}
        first.also=[...(first.also||[]),c.id];c.mergedInto=first.id;
      });
      cards=cards.filter(c=>!c.mergedInto);
      cards.forEach(c=>{if(c.also)c.desc+=` · cùng vấn đề: ${c.also.join(', ')}`;});
      const rank={fail:0,warn:1};
      cards.filter(c=>c.status!=='info').sort((a,b)=>rank[a.status]-rank[b.status]).forEach(c=>out.push(c));
      // Notes never decide anything: one collapsed card keeps the blocking findings on top.
      const notes=cards.filter(c=>c.status==='info');
      if(notes.length)out.push({id:'NOTES',title:`Ghi chú tham khảo (${notes.length} nhóm)`,status:'info',desc:'Không ảnh hưởng quyết định; mở khi cần tra cứu.',detail:'',
        items:notes.map(c=>({label:c.desc,text:c.title,body:c.detail,status:'info'}))});
      const lint=stages.LINT;
      const fails=out.filter(c=>c.status==='fail').length,warns=out.filter(c=>c.status==='warn').length;
      out.summary=`${fails} lỗi chặn · ${warns} cảnh báo · ${notes.length} nhóm ghi chú · ${lint?lint.evaluated_units:0} bước đã rà soát`;
      if(!out.length)out.push({id:'—',title:'Không phát hiện vấn đề trong MOP',status:lint?'pass':'pending',desc:'',detail:lint?`Đã rà soát ${lint.evaluated_units} bước.`:'Chưa chạy rà soát MOP.',items:[]});
      return out;
    }
    if(stageId==='rules'){
      const groups=advisory.cab_evaluation?.groups||[];
      const map={PASS:'pass',FAIL:'fail',NOT_EVALUABLE:'unknown',NOT_APPLICABLE:'na'};
      const rank={fail:0,unknown:1,pass:2,na:3};
      groups.map(g=>{
        const asks=g.questions||g.missing_fields;
        const items=[
          ...g.violations.map(v=>({label:v.rule_id,text:`${v.message} — ${v.evidence||''}`,status:'fail'})),
          ...g.passed_rules.map(x=>({label:'Đạt',text:x,status:'pass'})),
          ...asks.map(x=>({label:'BO cần trả lời',text:x,status:'unknown'})),
          ...g.recommendations.map(x=>({label:'Khuyến nghị',text:x,status:'info'})),
          ...((g.auto_fields||[]).length?[{label:'Máy tự lấy',text:`${g.auto_fields.join(', ')} — nguồn: ${g.evidence_refs.join(', ')}`,status:'info'}]:[]),
        ];
        return {id:g.group,title:GROUP_LABELS[g.group]||g.group,status:map[g.status]||'unknown',
          desc:g.status==='NOT_APPLICABLE'?'Không áp dụng cho CR này':g.status==='NOT_EVALUABLE'?'Máy đã chạy tới đây và cần BO trả lời câu hỏi bên dưới.':'',
          detail:g.violations[0]?.message||asks[0]||g.passed_rules[0]||'',items};
      }).sort((a,b)=>rank[a.status]-rank[b.status]).forEach(c=>out.push(c));
      const count=status=>groups.filter(g=>g.status===status).length;
      out.summary=`QĐ 1703: ${count('PASS')} đạt · ${count('FAIL')} vi phạm · ${count('NOT_APPLICABLE')} không áp dụng · ${count('NOT_EVALUABLE')} cần BO trả lời`;
      const clauses=advisory.policy_evaluation?.clauses||[];
      if(clauses.length)out.push({id:'POLICY',title:'Căn cứ quy định liên quan',status:'info',desc:'Điều khoản ứng viên; BO cần xác nhận phạm vi áp dụng.',
        detail:`${clauses.length} đoạn trích từ ${advisory.policy_evaluation.source||'QĐ 1703'}`,
        items:clauses.map(c=>({label:c.evidence_ref,text:c.heading}))});
      if(!out.length)out.push({id:'—',title:'Chưa đánh giá nhóm quy tắc nào',status:'unknown',desc:'',detail:(stages.CAB_RULES?.reasons||[])[0]||'Cần xác nhận dữ liệu CAB.',items:[]});
      return out;
    }
    if(stageId==='impact'){
      const howTo={IMPACT:'Nhập topology (inventory/LLD) và xác nhận loại tác động ở mục "Topology và ảnh hưởng dọc".',COORDINATION:'Nhập lịch tác động và các CR liên quan có nguồn.'};
      ['IMPACT','COORDINATION'].forEach(name=>{
        const st=stages[name];
        if(!st)return;
        const title=name==='IMPACT'?'Phân tích ảnh hưởng theo topology':'Xung đột lịch & CR liên quan';
        // No source means nothing was evaluated: say so instead of looking like a result.
        if(st.status==='NOT_EVALUABLE'&&!st.eligible_units){
          out.push({id:name,title,status:'skipped',desc:'Không đánh giá — chưa có nguồn dữ liệu',detail:st.reasons?.[0]||'',
            items:[{label:'Cách bật',text:howTo[name],status:'info'}]});
          return;
        }
        const items=(st.reasons||[]).map(x=>({label:'Lý do',text:x,status:'unknown'}));
        const EFX={NODE_UNAVAILABLE:'mất dịch vụ node',SERVICE_DEGRADATION:'có thể gián đoạn',CONFIG_CHANGE:'đổi cấu hình',OBSERVABILITY_ONLY:'chỉ đọc'};
        const RED={SPOF:'không có dự phòng',PEER_ALSO_TOUCHED:'tác động cả cặp dự phòng',PEER_AVAILABLE:'còn node dự phòng'};
        if(name==='IMPACT'){
          (advisory.blast_radius?.warnings||[]).forEach(w=>items.push({label:w.severity==='HIGH'?'Cần chú ý':'Lưu ý',text:w.message,status:w.severity==='HIGH'?'fail':'warn'}));
          (advisory.impact_evaluation||[]).forEach(i=>items.push(i.node
            ?{label:i.node,text:`${i.asset_id?'DCIM: '+i.asset_id:'không xác định trên DCIM'} · ${EFX[i.effect]||i.effect} (suy ra từ lệnh) · ${RED[i.redundancy]||''}`,status:i.status==='ASSESSED_OFFLINE'?(['NODE_UNAVAILABLE','SERVICE_DEGRADATION'].includes(i.effect)?'warn':'pass'):'unknown'}
            :{label:i.step_uid,text:`${i.status} · tác động: ${i.effect}`,status:['ASSESSED_OFFLINE','NO_AVAILABILITY_PROPAGATION'].includes(i.status)?'pass':'unknown'}));
        }
        const conflicts=name==='COORDINATION'?(advisory.coordination_evaluation?.conflicts||[]):[];
        conflicts.forEach(c=>items.push({label:c.cr_id,text:`Trùng ${(c.start_at||'').slice(11,16)}–${(c.end_at||'').slice(11,16)}, cùng ảnh hưởng: ${[...c.targets,...c.services,...(c.shared_dependencies||[])].join(', ')}`,status:'fail'}));
        // the network-impact verdict comes from the impact warnings, not from whether the stage ran
        const impactWarnings=name==='IMPACT'?(advisory.blast_radius?.warnings||[]).filter(w=>w.code!=='SCHEDULE_CONFLICT'):[];
        const impactStatus=impactWarnings.some(w=>w.severity==='HIGH')?'fail':impactWarnings.length?'warn':null;
        out.push({id:name,title,status:conflicts.length?'fail':impactStatus||STAGE_STATUS[st.status]||'unknown',desc:`${st.evaluated_units}/${st.eligible_units} đơn vị đã đánh giá`,
          detail:st.reasons?.[0]||(st.status==='COMPLETE'?'Hoàn tất.':''),items});
      });
      const ran=out.filter(c=>c.status!=='skipped');
      out.summary=ran.length?`${ran.filter(c=>c.status==='pass').length}/${ran.length} mục đã đánh giá được`:'Không đánh giá — chưa có topology và lịch tác động';
      if(!out.length)out.push({id:'—',title:'Không yêu cầu phân tích ảnh hưởng',status:'skipped',desc:'',detail:'',items:[]});
      return out;
    }
    if(stageId==='llm'){
      const llm=stages.LLM;
      const sum=advisory.summary||{};
      const ai=advisory.ai_review||{};
      const feedback=d?.autocab?.ai_feedback||{};
      const queue={pending:[],violations:[],passed:[],settled:[],thresholds:{},...(d?.autocab?.criteria_queue||{})};
      const mk=q=>({crit:q,label:'',text:q.statement,status:q.verdict==='FAIL'?'warn':q.verdict==='UNSURE'?'unknown':'pass'});
      if(queue.pending.length){
        out.push({id:'CRITERIA-QUEUE',title:`Tiêu chí cần BO chọn (${queue.pending.length})`,status:'warn',
          desc:`CR không đạt hoặc máy chưa chắc. Cho biết kết luận của CR này, rồi tiêu chí có áp dụng chung (Bắt buộc / Không áp dụng; nếu phụ thuộc thì nêu rõ); đủ ${queue.thresholds.min_votes||5} CR cùng chọn với độ tin cậy ≥ ${Math.round((queue.thresholds.min_confidence||0.6)*100)}% thì tiêu chí được chốt và thôi hỏi.`,
          detail:'',items:queue.pending.map(mk)});
      }
      if(queue.violations.length){
        out.push({id:'CRITERIA-VIOLATIONS',title:`Vi phạm tiêu chí đã chốt Bắt buộc (${queue.violations.length})`,status:'fail',desc:'Không hỏi lại: CR này không đạt tiêu chí mà BO đã chốt là bắt buộc.',detail:'',items:queue.violations.map(mk)});
      }
      if(queue.passed.length){
        out.push({id:'CRITERIA-PASSED',title:`Tiêu chí đạt / không áp dụng cho CR này (${queue.passed.length})`,status:'pass',desc:'Máy đã chấm: CR đạt hoặc tiêu chí không liên quan tới loại thay đổi này.',detail:'',items:queue.passed.map(mk)});
      }
      if(queue.settled.length){
        out.push({id:'CRITERIA-SETTLED',title:`Tiêu chí đã chốt (${queue.settled.length})`,status:'info',desc:'Không hỏi lại; Không áp dụng bị bỏ qua (chỉ lấy mẫu kiểm tra định kỳ), Bắt buộc vẫn báo khi vi phạm.',
          detail:'',items:queue.settled.map(mk)});
      }
      if(ai.status==='COMPLETE'){
        const c=ai.counts||{};
        out.push({id:'AI',title:'Đánh giá AI: kết luận tham khảo',status:'info',desc:`${c.rule} phát hiện từ code · ${c.llm_confirmed} nhận định LLM xác nhận · ${c.hints} gợi ý · ${ai.calls} lượt gọi`,
          detail:ai.summary||'',items:[
            {label:'Tham khảo',text:ai.decision_hint==='REJECT'?'Có lỗi chặn do kiểm tra tự động hoặc nhận định LLM được xác nhận; BO quyết định.':'Không có lỗi chặn từ kiểm tra tự động; BO quyết định.',status:'info'},
            ...(ai.reason_codes||[]).map(x=>({label:'Nhóm lý do',text:x,status:'info'})),
            ...(ai.uncertainties||[]).map(x=>({label:'Cần xác nhận',text:x,status:'unknown'})),
            {label:'Đã loại',text:`${c.dropped_unverified} dẫn chứng không có trong hồ sơ · ${c.dropped_contradicted} mâu thuẫn với kiểm tra bằng code · ${c.dropped_refuted} bị kiểm chứng bác bỏ`,status:'info'}]});
        const mine=findings.filter(f=>f.origin==='AUTOCAB_AI');
        const row=f=>({label:'',text:f.title,body:f.detail,fid:f.id,fb:feedback[f.id]||'',status:f.severity==='WARNING'?'warn':'info'});
        const confirmed=mine.filter(f=>f.severity==='WARNING');
        if(confirmed.length)out.push({id:'AI-CONFIRMED',title:`Nhận định LLM đã xác nhận (${confirmed.length})`,status:'warn',desc:'Đa số lượt nêu và kiểm chứng không bác bỏ. Không bao giờ chặn duyệt.',detail:'',items:confirmed.map(row)});
        const hints=mine.filter(f=>f.severity!=='WARNING');
        if(hints.length)out.push({id:'AI-HINTS',title:`Gợi ý chưa xác nhận (${hints.length})`,status:'info',desc:'Chỉ một phần lượt nêu hoặc kiểm chứng chưa chắc; không ảnh hưởng quyết định.',detail:'',items:hints.map(row)});
      }else if(ai.status){
        out.push({id:'AI',title:'Đánh giá AI',status:'unknown',desc:'',detail:(ai.reasons||[])[0]||'Chưa có kết quả.',items:[]});
      }
      if(llm)out.push({id:'LLM',title:'Chú giải MOP bằng LLM',status:STAGE_STATUS[llm.status]||'unknown',desc:`${llm.evaluated_units}/${llm.eligible_units} bước`,
        detail:llm.reasons?.[0]||'Gợi ý hỗ trợ; kỹ sư cần kiểm tra.',items:(llm.reasons||[]).map(x=>({label:'Ghi chú',text:x,status:'warn'}))});
      out.push({id:'SUMMARY',title:'Điểm cần xem xét (LLM, có trích dẫn)',status:sum.status==='COMPLETE'?'info':'unknown',
        desc:sum.status==='COMPLETE'?`${(sum.items||[]).length} điểm`:'Chưa có tổng hợp',detail:(sum.reasons||[])[0]||'',
        items:(sum.items||[]).map(i=>({label:i.source_ref,text:`${i.text} — «${i.evidence_quote}»`,status:'info'}))});
      // Same questions as steps 2–3 (stage reasons); listed once here as a recap, not counted again.
      if((sum.missing_inputs||[]).length)out.push({id:'MISSING',title:'Tổng hợp dữ liệu còn thiếu',status:'info',desc:`${sum.missing_inputs.length} mục · đã báo ở bước 2–3`,detail:sum.missing_inputs[0],
        items:sum.missing_inputs.map(x=>({label:'Thiếu',text:x,status:'unknown'}))});
      out.summary=`${advisory.summary?.alert_count??0} cảnh báo · ${advisory.summary?.note_count??0} ghi chú`;
      const judged=queue.pending.length+queue.violations.length+queue.passed.length;
      if(judged)out.score={pass:queue.passed.length,total:judged};
      return out;
    }
    return [];
  }
  // One-screen digest for the BO decision: what the machine checked and what still needs a human.
  function decisionSummary(d, job) {
    const ev=(job?.advisory||d?.autocab?.latest)?.evaluation;
    if(ev?.steps){
      // the five steps with problems merged by cause, so the BO sees each problem once
      const status=s=>s.counts?.block?'fail':(s.problems||[]).length?'warn':s.coverage?.status==='NONE'?'unknown':'pass';
      const lines=ev.steps.map(s=>{const v=evalStepVerdict(s);return {id:s.id,title:s.title,status:status(s),summary:v.label+(v.sub?` (${v.sub})`:'')};});
      const attention=(ev.problems||[]).filter(p=>p.level==='BLOCK').map(p=>({stage:(p.steps||[]).map(x=>STEP_NAMES[x]||x).join(', '),
        status:p.demo_data?'unknown':'fail',title:p.title,detail:p.detail}));
      (ev.conclusion?.questions||[]).forEach(q=>attention.push({stage:STEP_NAMES[q.step]||q.step,status:'unknown',title:q.text,detail:''}));
      return {lines,attention,conclusion:ev.conclusion};
    }
    const titles={mop:'Hồ sơ & MOP',rules:'Tuân thủ QĐ 1703',impact:'Ảnh hưởng & phối hợp',llm:'Tổng hợp'};
    const lines=[],attention=[];
    for(const id of ['mop','rules','impact','llm']){
      const list=getStageCriteria(id,{},job,d);
      const worstStatus=list.some(c=>c.status==='fail')?'fail':list.some(c=>c.status==='unknown')?'unknown':list.some(c=>c.status==='warn')?'warn':list.every(c=>c.status==='pending')?'pending':'pass';
      lines.push({id,title:titles[id],status:worstStatus,summary:list.summary||list[0]?.detail||''});
      list.filter(c=>['fail','unknown'].includes(c.status)).forEach(c=>attention.push({stage:titles[id],status:c.status,title:c.title,detail:c.detail}));
    }
    return {lines,attention};
  }
  function create({context,request,onComplete}) {
    const runs=new Map();let selected=null,timer=null,generation=0,restoring=null;
    let selectedStageId=null;
    function run(){return runs.get(selected)||{job:null,events:[],cursor:0,filter:'ALL',error:'',jobs:[],page:0};}
    function url(job){return `/api/crs/${encodeURIComponent(selected)}/autocab/jobs/${encodeURIComponent(job.job_id)}`;}
    function html(){
      const r=run(),job=r.job,progress=job?.progress||[],running=progress.find(s=>s.status==='RUNNING');
      const finished=progress.filter(s=>['COMPLETE','FAILED','BLOCKED','SKIPPED'].includes(s.status)).length;
      const status=r.submitting?'Đang tạo tác vụ…':job?.stale?'Kết quả đã cũ':active(job)?(running?`Đang chạy: ${running.title}`:labels[job.status]):job?(job.status==='COMPLETE'?(job.advisory?.status==='PARTIAL'?'Hoàn tất một phần · Chờ BO xem xét':'Hoàn tất · Chờ BO xem xét'):'Tác vụ thất bại'):'Chưa chạy đánh giá';
      const queueMessage=job?.status==='QUEUED'?`Đang chờ worker · ${job.queue?.running??'—'} CR đang xử lý · ${job.queue?.ahead??'—'} tác vụ chờ trước. Log sẽ xuất hiện khi worker nhận tác vụ.`:'';
      const filtered=r.events.filter(ev=>r.filter==='ALL'||ev.level===r.filter);
      const pages=Math.max(1,Math.ceil(filtered.length/100));r.page=Math.min(r.page,pages-1);
      const end=filtered.length-r.page*100,events=filtered.slice(Math.max(0,end-100),end);
      const advisory=job?.advisory;
      const evidence=advisory?`<details class="autocab-evidence"><summary>Quy định, bằng chứng và kết quả tổng hợp</summary><p>${escape(advisory.summary?.scope||advisory.message)}</p>${(advisory.policy_evaluation?.clauses||[]).map(c=>`<details><summary>${escape(c.heading)} · ${escape(c.evidence_ref)}</summary><p>Phạm vi: ${c.applicability==='COMMON'?'Kiểm soát chung':'Ứng viên · cần BO xác nhận'} · Phiên bản ${escape(c.source_hash?.slice(0,12))}</p><div class="autocab-markdown">${renderMarkdown(c.text)}</div></details>`).join('')}<p>${Object.entries(advisory.summary?.severity_counts||{}).map(([level,count])=>`${escape(level)}: ${escape(count)}`).join(' · ')}</p><p>Cảnh báo cần rà soát: ${escape(advisory.summary?.alert_count??'—')} · Ghi chú/chú giải: ${escape(advisory.summary?.note_count??'—')} · Nhóm cảnh báo: ${escape(advisory.summary?.groups?.length??'—')}</p><h4>Độ phủ LLM theo pha</h4><ul>${Object.entries(advisory.summary?.phase_coverage||{}).map(([phase,v])=>`<li>${escape(({before:'Trước tác động',change:'Thay đổi',after:'Sau tác động',rollback:'Rollback'})[phase]||phase)}: ${v.annotated}/${v.total}</li>`).join('')}</ul><h4>Nhóm rủi ro cần BO rà soát</h4>${(advisory.summary?.groups||[]).slice(0,60).map(g=>`<details><summary>${escape(g.severity)} · ${escape(g.title)} · ${g.count} trường hợp</summary><p>${escape(g.detail)}</p><p>Bằng chứng: ${escape(g.evidence_refs.join(', '))}</p></details>`).join('')||'<p>Chưa có nhóm cảnh báo được tổng hợp.</p>'}<h4>Nhận xét hỗ trợ từ LLM</h4>${(advisory.summary?.items||[]).map(i=>`<p>${escape(i.text)}<br><small>${escape(i.source_ref)} · ${escape(i.evidence_quote)}</small></p>`).join('')||'<p>Chưa có nhận xét LLM đủ bằng chứng.</p>'}<h4>Nội dung cần bổ sung</h4><ul>${(advisory.summary?.missing_inputs||[]).map(x=>`<li>${escape(x)}</li>`).join('')}</ul><p>${escape(advisory.policy_evaluation?.coverage||'')}</p></details>`:'';
      return `<section class="autocab-flow" aria-label="Tiến trình AutoCAB"><div class="autocab-flow-heading"><div><p class="eyebrow">ĐÁNH GIÁ AUTOCAB</p><h3>${escape(status)}</h3><p>${job?`${finished}/7 bước đã xử lý · Lần thử ${job.attempts}`:'Đối chiếu hồ sơ, quy định và bằng chứng trước khi BO xem xét.'}</p></div><button class="button primary" data-ac="start" ${active(job)||r.submitting||context().busy||!context().data?.autocab?.configured?'disabled':''}>${r.submitting?'Đang tạo tác vụ…':active(job)?'Đang đánh giá…':job?'Đánh giá lại':'AutoCAB'}</button></div>
      <ol class="autocab-steps">${steps.map(([id,title],i)=>{const s=progress.find(item=>item.step===id)||{status:'PENDING'};return `<li><button data-ac="step" data-step="${id}" class="autocab-step ${escape(s.status.toLowerCase())} ${s.outcome?`outcome-${escape(s.outcome.toLowerCase())}`:''}"><span class="autocab-step-number">${i+1}</span><strong>${title}</strong><small>${escape(labels[s.status]||s.status)}</small>${s.outcome&&s.outcome!=='COMPLETE'?`<small>${escape(labels[s.outcome]||s.outcome)}</small>`:''}${s.total!=null?`<small>${s.evaluated||0}/${s.total} đơn vị</small>`:''}${s.started_at&&(s.finished_at||s.status==='RUNNING')?`<small class="autocab-elapsed">${Math.max(0,Math.round(((s.finished_at?Date.parse(s.finished_at):Date.now())-Date.parse(s.started_at))/1000))} giây</small>`:''}</button></li>`;}).join('')}</ol>
      <p class="autocab-connection" role="status" aria-live="polite">${escape(r.error||'')}${r.newLogs?' · Có log mới':''}</p>
      ${queueMessage?`<p class="autocab-queue" role="status">${escape(queueMessage)}</p>`:''}
      ${evidence}
      <details class="autocab-data"><summary>Bổ sung lịch CR có nguồn</summary><p>Nhập snapshot lịch để đối chiếu thời gian, thiết bị và dịch vụ. Nguồn chưa bao phủ đầy đủ sẽ được ghi rõ trong kết quả.</p><form><label>Người rà soát<input name="actor" required maxlength="120"></label><label>Lý do bổ sung<input name="reason" required minlength="3" maxlength="2000"></label><label>File lịch<input type="file" name="file" accept=".json,application/json" required></label><button class="button secondary" type="submit" ${active(job)?'disabled':''}>Kiểm tra và lưu lịch</button><p role="status" class="autocab-import-status"></p></form></details>
      <div class="autocab-log-heading"><h4>Nhật ký tiến trình <span>${r.events.length} sự kiện</span></h4><div><label>Lần chạy <select data-ac="history">${r.jobs.map(j=>`<option value="${escape(j.job_id)}" ${j.job_id===job?.job_id?'selected':''}>${escape(new Date(j.created_at).toLocaleString('vi-VN'))} · ${escape(labels[j.status]||j.status)}</option>`).join('')||'<option>Chưa có</option>'}</select></label><label>Mức <select data-ac="filter">${['ALL','INFO','WARN','ERROR'].map(v=>`<option value="${v}" ${r.filter===v?'selected':''}>${v==='ALL'?'Tất cả':v}</option>`).join('')}</select></label>${job?`<a class="button secondary" href="${url(job)}/log-export">↓ Tải log</a>`:''}</div></div>
      <div class="autocab-log-scroll" tabindex="0" aria-label="Bảng log AutoCAB"><table class="autocab-log"><thead><tr><th>Thời gian</th><th>Bước</th><th>Mức</th><th>Nội dung</th><th></th></tr></thead><tbody>${events.map(ev=>`<tr class="log-${escape(ev.level.toLowerCase())}"><td>${escape(new Date(ev.timestamp).toLocaleTimeString('vi-VN'))}</td><td>${escape(steps.find(s=>s[0]===ev.step)?.[1]||ev.step)}</td><td>${escape(ev.level)}</td><td>${escape(ev.message)}</td><td><button data-ac="detail" data-seq="${ev.seq}" class="evidence-link">Chi tiết</button></td></tr>`).join('')||`<tr><td colspan="5">${r.events.length?'Không có sự kiện ở mức đã chọn.':job?(job.last_event_seq?'Đang tải nhật ký…':active(job)?'Đang chờ sự kiện đầu tiên…':'Lần chạy này chưa có nhật ký từng bước.'):'Bấm AutoCAB để bắt đầu. Log sẽ xuất hiện trong lúc xử lý.'}</td></tr>`}</tbody></table></div>
      <div class="autocab-log-pages"><button data-ac="older" ${r.page>=pages-1?'disabled':''}>← Log cũ hơn</button><span>Trang ${r.page+1}/${pages}</span><button data-ac="newer" ${r.page===0?'disabled':''}>Log mới hơn →</button></div>
      <dialog class="autocab-detail"><h3></h3><p></p><pre></pre><button class="button secondary" data-ac="close">Đóng</button></dialog></section>`;
    }
    function syncStreamlined(r, job){
      const stepper=document.querySelector('#autocab-stepper');
      const statusText=document.querySelector('#stream-status-text');
      const runBtn=document.querySelector('#autocab-run-main');
      const criteriaBox=document.querySelector('#autocab-criteria-box');
      const criteriaLabel=document.querySelector('#stream-tab-criteria-label');
      const criteriaView=document.querySelector('#autocab-criteria-view');
      if(!stepper&&!criteriaView)return;

      const progress=job?.progress||[];
      // id = step of advisory.evaluation; crit = detailed criteria builder (getStageCriteria) shown under the problems
      const STAGES=[
        {id:'DOCS',title:'1. Hồ sơ',sub:['INTAKE'],crit:null},
        {id:'MOP',title:'2. Kịch bản MOP',sub:['MOP'],crit:'mop'},
        {id:'IMPACT',title:'3. Ảnh hưởng & lịch',sub:['IMPACT','COORDINATION'],crit:'impact'},
        {id:'RULES',title:'4. QĐ 1703',sub:['POLICY','CAB_RULES'],crit:'rules'},
        {id:'AI',title:'5. Rà soát AI',sub:['AI_REVIEW','SUMMARY'],crit:'llm'},
      ];
      const data=context().data;
      const advisory=job?.advisory||data?.autocab?.latest;
      const hasResult=!!advisory&&!advisory.stale;
      const getStageState=stage=>{
        const subItems=stage.sub.map(s=>progress.find(p=>p.step===s)||{status:'PENDING'});
        if(subItems.some(s=>s.status==='RUNNING'))return {cls:'running',label:'Đang chạy'};
        // While a run is in progress the previous result must not colour the stages: it describes another run.
        if(active(job)&&!job.advisory){
          if(subItems.some(s=>['FAILED','BLOCKED'].includes(s.status)||s.outcome==='FAILED'))return {cls:'failed',label:'Lỗi / Chặn'};
          if(subItems.every(s=>['COMPLETE','SKIPPED'].includes(s.status)))return {cls:'neutral',label:'Đã chạy · chờ kết quả'};
          return {cls:'pending',label:'Chờ chạy'};
        }
        if(hasResult){
          const step=(advisory.evaluation?.steps||[]).find(x=>x.id===stage.id);
          if(step)return evalStepVerdict(step);
          return stage.crit?stageVerdict(stage.crit,getStageCriteria(stage.crit,r,job,data)):{cls:'neutral',label:'Chưa có trong kết quả này'};
        }
        if(subItems.some(s=>['FAILED','BLOCKED'].includes(s.status)||s.outcome==='FAILED'))return {cls:'failed',label:'Lỗi / Chặn'};
        return {cls:'pending',label:advisory?.stale?'Kết quả đã cũ':'Chờ chạy'};
      };
      const toggleStage=stageId=>{selectedStageId=selectedStageId===stageId?null:stageId;syncStreamlined(r, job);};
      const currStageObj=STAGES.find(s=>s.id===selectedStageId);

      if(stepper){
        stepper.innerHTML=STAGES.map((stage,idx)=>{
          const st=getStageState(stage);
          const arrow=idx<STAGES.length-1?'<span class="stepper-arrow">›</span>':'';
          const isSelected=stage.id===selectedStageId;
          return `<div class="stepper-item ${st.cls} ${isSelected?'selected':''}" data-stage="${stage.id}" role="button" tabindex="0" aria-expanded="${isSelected}" title="${isSelected?'Bấm để thu gọn':'Bấm để xem tiêu chí'} bước ${escape(stage.title)}">
            <span class="stepper-num">${idx+1}</span>
            <div class="stepper-info">
              <span class="stepper-title">${escape(stage.title)}</span>
              <span class="stepper-status">${escape(st.label)}</span>${st.sub?`<span class="stepper-sub">${escape(st.sub)}</span>`:''}
            </div>
            <span class="stepper-chevron" aria-hidden="true">${isSelected?'▴':'▾'}</span>
          </div>${arrow}`;
        }).join('');

        stepper.querySelectorAll('.stepper-item').forEach(item=>{
          item.addEventListener('click',()=>toggleStage(item.dataset.stage));
          item.addEventListener('keydown',ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();toggleStage(item.dataset.stage);}});
        });
      }

      const stepperCard=stepper?.closest('.autocab-stepper-card');
      if(stepperCard){
        let box=document.querySelector('#autocab-conclusion');
        // below the opened step, so opening a step shows its problems right under the stepper
        if(!box){box=document.createElement('section');box.id='autocab-conclusion';box.className='autocab-conclusion';box.setAttribute('aria-label','Kết luận đánh giá');(criteriaBox||stepperCard).after(box);}
        const html=advisory&&!active(job)?conclusionHtml(advisory.evaluation,advisory.stale):'';
        box.hidden=!html;box.innerHTML=html;
      }

      if(criteriaBox){
        criteriaBox.hidden=!currStageObj;
        const closeBtn=criteriaBox.querySelector('#autocab-criteria-close');
        if(closeBtn)closeBtn.onclick=()=>{selectedStageId=null;syncStreamlined(r, job);};
      }
      if(criteriaLabel&&currStageObj)criteriaLabel.textContent=`Tiêu chí: ${currStageObj.title}`;

      if(criteriaView){
        criteriaView.onclick=async ev=>{
          const kbBox=ev.target.closest('[data-crit]');
          const pick=ev.target.closest('[data-kbverdict]');
          if(pick&&kbBox){kbBox.dataset.verdict=pick.dataset.kbverdict;kbBox.querySelectorAll('[data-kbverdict]').forEach(x=>x.classList.toggle('picked',x===pick));return;}
          const post=async(path,body,boxEl,which,patch)=>{
            const msg=boxEl.querySelector(`[data-kbmsg="${which}"]`)||boxEl.querySelector('.crit-tally');
            msg.textContent='Đang lưu…';
            try{await request(`/api/crs/${encodeURIComponent(selected)}/criteria/${encodeURIComponent(boxEl.dataset.crit)}/${path}`,body);
              applyKbPatch(context().data?.autocab?.criteria_queue,boxEl.dataset.crit,patch);msg.textContent='Đã lưu';syncStreamlined(r,job);
            }catch(err){msg.textContent=err.message;}
          };
          const save=ev.target.closest('[data-kbsave]'),apply=ev.target.closest('[data-kbapply]'),latestAdv=context().data?.autocab?.latest;
          if(apply&&kbBox){post('applicability',{choice:apply.dataset.kbapply},kbBox,'verdict',{my_applicability:{choice:apply.dataset.kbapply,depends_on:[],reason:''}});return;}
          if(save&&kbBox&&save.dataset.kbsave==='verdict'){
            const reason=kbBox.querySelector('[data-kbreason="verdict"]').value,choice=kbBox.dataset.verdict,err=verdictCheck(kbBox.dataset.machine,choice,reason);
            if(err){kbBox.querySelector('[data-kbmsg="verdict"]').textContent=err;return;}
            post('verdict',{bo_verdict:choice,reason,advisory_id:latestAdv?.advisory_id||''},kbBox,'verdict',{my_verdict:{bo_verdict:choice,reason}});return;
          }
          if(save&&kbBox&&save.dataset.kbsave==='depend'){
            const reason=kbBox.querySelector('[data-kbreason="depend"]').value,depends=[...kbBox.querySelectorAll('[data-kbfeature]:checked')].map(x=>x.dataset.kbfeature),err=dependCheck(depends,reason);
            if(err){kbBox.querySelector('[data-kbmsg="depend"]').textContent=err;return;}
            post('applicability',{choice:'CONTEXTUAL',depends_on:depends,reason},kbBox,'depend',{my_applicability:{choice:'CONTEXTUAL',depends_on:depends,reason}});return;
          }
          const b=ev.target.closest('[data-aifb]');if(!b)return;
          const holder=b.closest('.ai-feedback'),adv=context().data?.autocab?.latest;if(!adv)return;
          const status=holder.querySelector('.ai-fb-status');status.textContent='Đang lưu…';
          try{await request(`/api/crs/${encodeURIComponent(selected)}/ai-feedback`,{advisory_id:adv.advisory_id,finding_id:holder.dataset.fid,verdict:b.dataset.aifb});
            holder.querySelectorAll('button').forEach(x=>x.classList.toggle('picked',x===b));status.textContent='Đã ghi nhận';
            const fb=context().data?.autocab;if(fb){fb.ai_feedback={...(fb.ai_feedback||{}),[holder.dataset.fid]:b.dataset.aifb};}
          }catch(err){status.textContent=err.message;}
        };
        if(currStageObj){
          const detailed=currStageObj.crit?getStageCriteria(currStageObj.crit,r,job,context().data):[];
          const criteriaList=[...(hasResult?problemCards(advisory.evaluation,currStageObj.id):[]),...detailed];
          const evStep=hasResult&&(advisory.evaluation?.steps||[]).find(x=>x.id===currStageObj.id);
          criteriaList.summary=evStep?`${(evStep.problems||[]).length} vấn đề sau khi gộp · ${COVERAGE_LABEL[evStep.coverage?.status]||''}`
            +((evStep.coverage?.reasons||[]).length?` · ${evStep.coverage.reasons[0]}`:''):detailed.summary;
          const stageState=getStageState(currStageObj);
          const isStageActive=stageState.cls==='running';
          const stageEvents=r.events.filter(ev=>currStageObj.sub.includes(ev.step));
          const badgeText={pass:'ĐẠT',warn:'CẢNH BÁO',fail:'LỖI / CHẶN',unknown:'CẦN BO TRẢ LỜI',info:'GHI CHÚ',na:'KHÔNG ÁP DỤNG',skipped:'KHÔNG ĐÁNH GIÁ',running:'ĐANG CHẠY',pending:'CHỜ CHẠY'};

          criteriaView.innerHTML=`
            <div class="criteria-header-row">
              <div class="criteria-header-title">
                <span>${escape(currStageObj.title)}</span>
                <span class="criteria-card-badge ${stageState.cls}">${escape(stageState.label)}</span>
              </div>
              <span class="criteria-header-status">${isStageActive?'Đang đánh giá…':escape(criteriaList.summary||'')}</span>
            </div>
            <div class="criteria-grid">
              ${criteriaList.map(c=>`
                <details class="criteria-card ${c.status}">
                  <summary class="criteria-card-head">
                    <span class="criteria-card-name">${escape(c.title)}</span>
                    <span class="criteria-card-badge ${c.status}">${badgeText[c.status]||c.status.toUpperCase()}</span>
                  </summary>
                  ${c.desc?`<p class="criteria-card-desc">${escape(c.desc)}</p>`:''}
                  ${c.detail?`<div class="criteria-card-detail">${escape(c.detail)}</div>`:''}
                  ${(c.items||[]).length?`<ul class="criteria-items">${c.items.map(i=>i.crit?`<li class="criteria-item ${escape(i.status||'info')}">${critHtml(i.crit)}</li>`:`<li class="criteria-item ${escape(i.status||'info')}"><details><summary><strong>${escape(i.label||'')}</strong> ${escape(String(i.text).slice(0,110))}</summary><p>${escape(i.body||i.text)}</p>${i.fid?`<p class="ai-feedback" data-fid="${escape(i.fid)}">Nhận định này: <button type="button" class="button secondary ${i.fb==='TRUE'?'picked':''}" data-aifb="TRUE">Đúng</button> <button type="button" class="button secondary ${i.fb==='FALSE'?'picked':''}" data-aifb="FALSE">Sai</button> <small class="ai-fb-status">${i.fb?'Đã ghi nhận':''}</small></p>`:''}</details></li>`).join('')}</ul>`:''}
                </details>
              `).join('')}
            </div>
            <div class="criteria-stage-logs">
              <div class="criteria-stage-logs-title">Nhật ký sự kiện bước này (${stageEvents.length} sự kiện)</div>
              <div class="stage-logs-mini">
                ${stageEvents.length?stageEvents.slice(-10).map(ev=>{
                  const time=new Date(ev.timestamp).toLocaleTimeString('vi-VN');
                  const levelCls=ev.level.toLowerCase();
                  const stepLbl=steps.find(s=>s[0]===ev.step)?.[1]||ev.step;
                  return `<div class="stream-line log-${escape(levelCls)}"><span class="stream-time">[${escape(time)}]</span> <span class="stream-step">[${escape(stepLbl)}]</span> <span class="stream-msg">${escape(ev.message)}</span></div>`;
                }).join(''):'<span class="stream-placeholder">Chưa có sự kiện riêng cho bước này. Xem toàn bộ log tại tab "Nhật ký thẩm định (Logs)" bên dưới.</span>'}
              </div>
            </div>
          `;
        }
      }

      if(statusText){
        const running=progress.find(s=>s.status==='RUNNING');
        statusText.textContent=r.submitting?'Đang tạo tác vụ…':(active(job)?(running?`Đang chạy: ${running.title}`:'Đang xử lý…'):(job?(job.status==='COMPLETE'?(job.advisory?.status==='PARTIAL'?'Hoàn tất một phần · Chờ BO xem xét':'Hoàn tất · Chờ BO xem xét'):'Tác vụ thất bại'):'Sẵn sàng đánh giá'));
      }

      if(runBtn){
        const isBusy=active(job)||r.submitting||context().busy;
        runBtn.disabled=isBusy;
        runBtn.innerHTML=r.submitting?'<span>Đang tạo tác vụ…</span>':(active(job)?'<span>Đang đánh giá…</span>':`<span>${job?'Đánh giá lại':'Đánh giá AutoCAB'}</span>`);
        runBtn.onclick=()=>start();
      }
    }
    function paint(){
      const r=run();
      syncStreamlined(r, r.job);
      if(typeof window!=='undefined'&&window.state&&window.state.tab==='autocab_logs'&&typeof window.renderAutocabLogsTab==='function'){
        const tabContent=document.querySelector('#tab-content');
        if(tabContent)window.renderAutocabLogsTab(tabContent,context().data);
      }
      const host=document.querySelector('#autocab-progress');if(!host)return;
      const old=host.querySelector('.autocab-log-scroll');
      const bottom=old?(old.scrollHeight-old.scrollTop-old.clientHeight<40&&r.page===0):r.followTail!==false,top=old?.scrollTop??r.scrollTop??0;
      r.newLogs=!!r.newLogs&&!bottom;
      const focus=host.contains(document.activeElement)?document.activeElement?.dataset.ac:null;
      const markup=html();
      if(host.querySelector('dialog[open]')||host.querySelector('.autocab-data[open]')){
        // Keep the live form/file input and modal attached; update only status/log regions.
        const template=document.createElement('template');template.innerHTML=markup;
        const section=host.querySelector('.autocab-flow');
        for(const selector of ['.autocab-flow-heading','.autocab-steps','.autocab-connection','.autocab-queue','.autocab-evidence','.autocab-log-heading','.autocab-log-scroll','.autocab-log-pages']){
          const current=host.querySelector(selector),next=template.content.querySelector(selector);
          if(current&&next)current.replaceWith(next);
          else if(current)current.remove();
          else if(next)section.insertBefore(next,section.querySelector('.autocab-data'));
        }
        const form=host.querySelector('.autocab-data form');
        if(form)form.querySelector('button').disabled=active(r.job)||form.dataset.importing==='true';
      }else host.innerHTML=markup;
      const scroll=host.querySelector('.autocab-log-scroll');scroll.scrollTop=bottom?scroll.scrollHeight:top;r.scrollTop=scroll.scrollTop;r.followTail=bottom;
      scroll.onscroll=()=>{r.scrollTop=scroll.scrollTop;r.followTail=scroll.scrollHeight-scroll.scrollTop-scroll.clientHeight<40&&r.page===0;};
      if(focus)host.querySelector(`[data-ac="${focus}"]`)?.focus({preventScroll:true});
      host.onclick=ev=>{const b=ev.target.closest('[data-ac]');if(!b)return;
        const action=b.dataset.ac;
        if(action==='start')start();
        if(action==='older'||action==='newer'){r.page+=action==='older'?1:-1;paint();}
        if(action==='detail'||action==='step'){
          const item=action==='detail'?r.events.find(x=>String(x.seq)===b.dataset.seq):r.job?.progress.find(x=>x.step===b.dataset.step);
          if(!item)return;const dialog=host.querySelector('dialog');dialog.querySelector('h3').textContent=item.title||item.code;dialog.querySelector('p').textContent=item.message;dialog.querySelector('pre').textContent=action==='detail'?`Mã sự kiện: ${item.code}\nLần thử: ${item.attempt}\nThời gian: ${item.timestamp}${item.data?'\n\n'+JSON.stringify(item.data,null,2):''}`:`Bắt đầu: ${item.started_at||'—'}\nKết thúc: ${item.finished_at||'—'}\nKết quả: ${labels[item.outcome]||item.outcome||'—'}`;dialog.showModal();
        }
        if(action==='close'){host.querySelector('dialog').close();paint();}
      };
      host.onsubmit=async ev=>{
        ev.preventDefault();const form=ev.target;if(!form.closest('.autocab-data'))return;
        const cr=selected,button=form.querySelector('button'),message=form.querySelector('.autocab-import-status');button.disabled=true;form.dataset.importing='true';
        try{const data=new FormData(form),file=data.get('file');if(file.size>2000000)throw new Error('File lịch tối đa 2 MB.');
          const value=JSON.parse(await file.text()),d=context().data;
          await request(`/api/crs/${encodeURIComponent(cr)}/autocab/corrections`,{snapshot_id:d.snapshot.snapshot_id,expected_revision:d.autocab.review.revision,actor:data.get('actor'),reason:data.get('reason'),kind:'COORDINATION_IMPORT',target:'coordination',value});
          message.textContent='Đã lưu lịch; cần đánh giá lại hồ sơ.';if(cr===selected){form.closest('details').open=false;await onComplete(cr,{stale:true});await restore(cr);}
        }catch(err){message.textContent=err.message;}finally{form.dataset.importing='false';button.disabled=active(run().job);}
      };
      host.onchange=ev=>{if(ev.target.dataset.ac==='filter'){r.filter=ev.target.value;r.page=0;paint();}if(ev.target.dataset.ac==='history')choose(ev.target.value);};
    }
    function schedule(token,delay=1000){clearTimeout(timer);timer=setTimeout(()=>poll(token),delay);}
    async function poll(token){
      const cr=selected,r=run();if(!r.job||token!==generation)return;
      const base=url(r.job);
      try{
        const [job,batch]=await Promise.all([request(base),request(`${base}/events?after_seq=${r.cursor}&limit=100`)]);
        if(token!==generation||selected!==cr)return;
        const wasActive=active(r.job);r.job=job;r.jobs=r.jobs.map(j=>j.job_id===job.job_id?job:j);r.events=mergeEvents(r.events,batch.events);r.cursor=batch.next_seq;r.error='';r.failures=0;r.newLogs=!!batch.events.length;paint();
        if(active(job)||batch.has_more)schedule(token,document.hidden?5000:batch.has_more?50:job.status==='QUEUED'?3000:2000);
        else if(r.followLatest!==false&&job.status==='COMPLETE'&&!context().busy&&context().data?.autocab&&(wasActive||context().data.autocab.latest?.advisory_id!==job.advisory?.advisory_id))onComplete(cr,job);
      }catch(err){if(token!==generation)return;r.error=`Mất kết nối theo dõi: ${err.message}. Đang thử nối lại.`;r.failures=(r.failures||0)+1;paint();schedule(token,Math.min(15000,1000*2**Math.min(r.failures,4)));}
    }
    async function choose(id){const r=run(),job=r.jobs.find(j=>j.job_id===id);if(!job)return;generation++;clearTimeout(timer);Object.assign(r,{job,events:[],cursor:0,page:0,error:'',followTail:true,scrollTop:0,followLatest:false});paint();poll(generation);}
    async function restore(cr){
      const token=generation;
      try{const result=await request(`/api/crs/${encodeURIComponent(cr)}/autocab/jobs`);if(token!==generation||selected!==cr)return;
        const r=run();r.followLatest=true;r.jobs=result.jobs;r.job=r.jobs.find(active)||r.jobs[0]||null;paint();if(r.job)poll(token);
      }catch(err){if(token!==generation)return;run().error=`Không đọc được tác vụ: ${err.message}`;paint();scheduleRestore(cr,token);}
    }
    function scheduleRestore(cr,token){clearTimeout(timer);timer=setTimeout(()=>{if(token===generation)restore(cr);},3000);}
    function mount(){const cr=context().cr;if(!cr)return;if(cr!==selected){selected=cr;selectedStageId=null;generation++;clearTimeout(timer);if(!runs.has(cr))runs.set(cr,{job:null,events:[],cursor:0,filter:'ALL',error:'',jobs:[],page:0});restoring=restore(cr);}paint();const r=run();if(r.followLatest!==false&&r.job?.status==='COMPLETE'&&r.job.advisory&&context().data?.autocab?.latest?.advisory_id!==r.job.advisory.advisory_id)queueMicrotask(()=>{if(selected===cr&&!context().busy&&context().data?.autocab)onComplete(cr,r.job);});}
    async function start(){
      if(restoring)await restoring;const r=run(),cr=selected;if(r.submitting||context().busy||active(r.job)||!context().data?.snapshot)return;
      const token=++generation;clearTimeout(timer);r.submitting=true;r.error='';paint();
      try{const job=await request(`/api/crs/${encodeURIComponent(cr)}/autocab/jobs`,{source_revision:context().data.snapshot.source_revision,rerun:!!r.job});if(token!==generation)return;Object.assign(r,{job,events:[],cursor:0,page:0,followTail:true,scrollTop:0,followLatest:true});r.jobs=[job,...r.jobs.filter(j=>j.job_id!==job.job_id)];poll(token);
      }catch(err){if(token===generation)r.error=err.message;}finally{r.submitting=false;if(token===generation)paint();}
    }
    return {mount,start,getRun:run};
  }
  root.AutoCABProgress={decisionSummary,create,steps,mergeEvents,escape,active,renderMarkdown,getStageCriteria,stageVerdict,verdictCheck,dependCheck,applyKbPatch,critHtml};
  if(typeof module!=='undefined')module.exports=root.AutoCABProgress;
})(typeof window==='undefined'?globalThis:window);
