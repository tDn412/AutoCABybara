'use strict';
(function(root) {
  const steps=[['INTAKE','Kiểm tra hồ sơ'],['POLICY','Quy định áp dụng'],['CAB_RULES','Đánh giá tuân thủ'],['MOP','Kiểm tra MOP'],['IMPACT','Phân tích ảnh hưởng'],['COORDINATION','Kiểm tra phối hợp'],['SUMMARY','Tổng hợp đánh giá']];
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
  const active=job=>!!job&&['QUEUED','RUNNING'].includes(job.status);
  function mergeEvents(current, incoming) {
    return [...new Map([...current,...incoming].map(item=>[item.seq,item])).values()].sort((a,b)=>a.seq-b.seq);
  }
  function create({context,request,onComplete}) {
    const runs=new Map();let selected=null,timer=null,generation=0,restoring=null;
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
    function paint(){
      const host=document.querySelector('#autocab-progress');if(!host)return;
      const r=run(),old=host.querySelector('.autocab-log-scroll');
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
          if(!item)return;const dialog=host.querySelector('dialog');dialog.querySelector('h3').textContent=item.title||item.code;dialog.querySelector('p').textContent=item.message;dialog.querySelector('pre').textContent=action==='detail'?`Mã sự kiện: ${item.code}\nLần thử: ${item.attempt}\nThời gian: ${item.timestamp}`:`Bắt đầu: ${item.started_at||'—'}\nKết thúc: ${item.finished_at||'—'}\nKết quả: ${labels[item.outcome]||item.outcome||'—'}`;dialog.showModal();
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
    function mount(){const cr=context().cr;if(!cr)return;if(cr!==selected){selected=cr;generation++;clearTimeout(timer);if(!runs.has(cr))runs.set(cr,{job:null,events:[],cursor:0,filter:'ALL',error:'',jobs:[],page:0});restoring=restore(cr);}paint();const r=run();if(r.followLatest!==false&&r.job?.status==='COMPLETE'&&r.job.advisory&&context().data?.autocab?.latest?.advisory_id!==r.job.advisory.advisory_id)queueMicrotask(()=>{if(selected===cr&&!context().busy&&context().data?.autocab)onComplete(cr,r.job);});}
    async function start(){
      if(restoring)await restoring;const r=run(),cr=selected;if(r.submitting||context().busy||active(r.job)||!context().data?.snapshot)return;
      const token=++generation;clearTimeout(timer);r.submitting=true;r.error='';paint();
      try{const job=await request(`/api/crs/${encodeURIComponent(cr)}/autocab/jobs`,{source_revision:context().data.snapshot.source_revision,rerun:!!r.job});if(token!==generation)return;Object.assign(r,{job,events:[],cursor:0,page:0,followTail:true,scrollTop:0,followLatest:true});r.jobs=[job,...r.jobs.filter(j=>j.job_id!==job.job_id)];poll(token);
      }catch(err){if(token===generation)r.error=err.message;}finally{r.submitting=false;if(token===generation)paint();}
    }
    return {mount,start};
  }
  root.AutoCABProgress={create,steps,mergeEvents,escape,active,renderMarkdown};
  if(typeof module!=='undefined')module.exports=root.AutoCABProgress;
})(typeof window==='undefined'?globalThis:window);
