const test=require('node:test');
const assert=require('node:assert/strict');
const ui=require('../app/static/cab/autocab-ui.js');
test('cursor replay preserves order without duplicated events',()=>{
  const events=ui.mergeEvents([{seq:3,message:'third'},{seq:1,message:'first'}],[{seq:3,message:'third'},{seq:2,message:'second'}]);
  assert.deepEqual(events.map(e=>e.seq),[1,2,3]);
});
test('untrusted log and evidence values cannot inject HTML',()=>{
  assert.equal(ui.escape('<img src=x onerror="alert(1)">'), '&lt;img src=x onerror=&quot;alert(1)&quot;&gt;');
});
test('only live backend states disable duplicate runs',()=>{
  assert.equal(ui.active({status:'QUEUED'}),true);
  assert.equal(ui.active({status:'RUNNING'}),true);
  assert.equal(ui.active({status:'FAILED'}),false);
  assert.equal(ui.active({status:'COMPLETE'}),false);
  assert.equal(ui.steps.length,8);
  assert.deepEqual(ui.steps.map(x=>x[0]).slice(-2),['AI_REVIEW','SUMMARY']);
});
const inputs=require('../app/static/cab/review-inputs.js');
test('CR templates never invent timestamps or confirm inventory',()=>{
  const d={cr:{id:'CR_TEST'},mop:{nodes:[{name:'PE',ip:'10.0.0.1'}]},autocab:{suggestions:{title:{value:'Test',evidence_refs:['cr:title']}}}};
  const topology=inputs.reviewDataTemplate('topology',d);
  assert.equal(topology.assets[0].confirmed,false);
  assert.equal(topology.coverage_complete,false);
  const schedule=inputs.reviewDataTemplate('schedule',d);
  assert.equal(schedule.records[0].start_at,null);
  assert.equal(schedule.coverage_complete,false);
  assert.deepEqual(inputs.reviewDataTemplate('fields',d).title.evidence_refs,['cr:title']);
});
test('policy Markdown previews nested checklists and inline formatting',()=>{
  const html=ui.renderMarkdown('- **9. Kiểm soát chung**\n  + **Thay đổi LLD:**\n    * Thêm địa chỉ IP.\n  *(Cần đánh giá)*:\n  + Kiểm tra `show route`.\n- **10. Sizing**');
  assert.match(html, /<ul><li><strong>9\. Kiểm soát chung<\/strong><ul><li><strong>Thay đổi LLD:<\/strong><ul><li>Thêm địa chỉ IP\.<\/li><\/ul>/);
  assert.match(html, /<em>\(Cần đánh giá\)<\/em>/);
  assert.match(html, /<code>show route<\/code>/);
  assert.match(html, /<\/ul><\/li><li><strong>10\. Sizing<\/strong><\/li><\/ul>$/);
});
test('policy tables preview both complete and retrieved partial rows',()=>{
  const html=ui.renderMarkdown('| STT | Lưu ý |\n|---|---|\n| 1 | **Trước 3h00**<br>Cần kiểm tra |');
  assert.match(html, /<thead><tr><th>STT<\/th><th>Lưu ý<\/th><\/tr><\/thead>/);
  assert.match(html, /<td><strong>Trước 3h00<\/strong><br>Cần kiểm tra<\/td>/);
  const partial=ui.renderMarkdown('| 2 | Kiểm tra |\n| 3 | Xác nhận |');
  assert.doesNotMatch(partial, /<thead>/);
  assert.equal((partial.match(/<tr>/g)||[]).length,2);
});
test('Markdown keeps untrusted HTML inert and code literal',()=>{
  const html=ui.renderMarkdown('# Quy định\n- <img src=x onerror="alert(1)">\n- [Mở](javascript:alert(1))\n- `<br> **literal**`\n```\n<script>alert(1)</script>\n```');
  assert.doesNotMatch(html, /<(?:img|script|a)\b|href=|<code><br>/);
  assert.match(html, /&lt;img/);
  assert.match(html, /<code>&lt;br&gt; \*\*literal\*\*<\/code>/);
  assert.match(html, /<pre><code>&lt;script&gt;/);
});
test('getStageCriteria never shows PASS without an advisory result',()=>{
  for(const stage of ['mop','rules','impact','llm']){
    const list=ui.getStageCriteria(stage,{},null,{autocab:{}});
    assert.equal(list.length,1);
    assert.equal(list[0].status,'pending');
  }
  const stale=ui.getStageCriteria('rules',{},null,{autocab:{latest:{stale:true}}});
  assert.equal(stale[0].status,'pending');
});
test('rules criteria come from CAB groups and count only evaluated passes',()=>{
  const group=(name,status,extra={})=>({group:name,status,missing_fields:[],violations:[],passed_rules:[],recommendations:[],...extra});
  const advisory={findings:[],stages:[],cab_evaluation:{groups:[
    group('TIME_SEQUENCE','PASS',{passed_rules:['RULE-TIME-SEQ-01']}),
    group('HA','FAIL',{violations:[{rule_id:'RULE-GEN-01-PAIR',message:'Cả hai node',evidence:'PE1,PE2'}]}),
    group('CONCURRENCY','NOT_EVALUABLE',{missing_fields:['target_region']}),
    group('OCS_CHECKLIST','NOT_APPLICABLE'),
  ]}};
  const list=ui.getStageCriteria('rules',{},{advisory},{});
  assert.equal(list.length,4);
  assert.equal(list.summary,'QĐ 1703: 1 đạt · 1 vi phạm · 1 không áp dụng · 1 cần BO trả lời');
  // violations first, then questions for the BO, then passes; old results without `questions` still name the field
  assert.deepEqual(list.map(c=>c.status),['fail','unknown','pass','na']);
  assert.match(list[1].items[0].text,/target_region/);
  assert.equal(list[0].items[0].label,'RULE-GEN-01-PAIR');
});
test('impact without topology is not evaluated, not pass',()=>{
  const advisory={findings:[],stages:[{stage:'IMPACT',status:'NOT_EVALUABLE',evaluated_units:0,eligible_units:0,reasons:['Chưa nhập inventory']},
    {stage:'COORDINATION',status:'NOT_EVALUABLE',evaluated_units:0,eligible_units:0,reasons:['Chưa có nguồn lịch']}]};
  const list=ui.getStageCriteria('impact',{},{advisory},{});
  assert.deepEqual(list.map(c=>c.status),['skipped','skipped']);
});
test('mop criteria group findings by code and the summary never recommends approval',()=>{
  const advisory={findings:[
    {origin:'AUTOCAB_LINT',code:'RISK-NO-ISOLATION',severity:'ERROR',title:'Reload khi chưa cô lập',detail:'PE1: reload',step_uid:'s1',evidence_refs:[]},
    {origin:'AUTOCAB_LINT',code:'RISK-NO-ISOLATION',severity:'ERROR',title:'Reload khi chưa cô lập',detail:'PE2: reload',step_uid:'s2',evidence_refs:[]},
  ],stages:[{stage:'LINT',status:'COMPLETE',evaluated_units:5,eligible_units:5,reasons:[]}],summary:{status:'DISABLED',items:[],reasons:[]}};
  const mop=ui.getStageCriteria('mop',{},{advisory},{});
  assert.equal(mop.length,1);
  assert.equal(mop[0].status,'fail');
  assert.equal(mop[0].items.length,2);
  const text=JSON.stringify(ui.getStageCriteria('llm',{},{advisory},{}));
  assert.doesNotMatch(text,/ĐỦ ĐIỀU KIỆN PHÊ DUYỆT|TỪ CHỐI/);
});

test('AI review criteria: confirmed findings, unconfirmed hints, feedback state, and no approval wording',()=>{
  const advisory={findings:[
    {id:'ai:1',origin:'AUTOCAB_AI',code:'AI-UNCLEAR_IMPACT',severity:'WARNING',title:'Không mô tả bán kính ảnh hưởng',detail:'d | Nêu bởi: safety (3/3 lượt)',evidence_refs:[]},
    {id:'ai:2',origin:'AUTOCAB_AI',code:'AI-OTHER',severity:'INFO',title:'Gợi ý nhẹ',detail:'d',evidence_refs:[]}],
    stages:[],summary:{status:'DISABLED',items:[],reasons:[]},
    ai_review:{status:'COMPLETE',decision_hint:'REJECT',summary:'CR thêm tuyến.',reason_codes:['INCOMPLETE_DOCS'],uncertainties:['cần LLD'],calls:24,
      counts:{rule:3,llm_confirmed:1,hints:1,dropped_contradicted:1,dropped_unconfirmed:1,dropped_refuted:0,dropped_unverified:2}}};
  const d={autocab:{ai_feedback:{'ai:1':'FALSE'}}};
  const list=ui.getStageCriteria('llm',{},{advisory},d);
  const ids=list.map(c=>c.id);
  assert.ok(ids.includes('AI')&&ids.includes('AI-CONFIRMED')&&ids.includes('AI-HINTS'));
  const confirmed=list.find(c=>c.id==='AI-CONFIRMED');
  assert.equal(confirmed.items[0].fid,'ai:1');
  assert.equal(confirmed.items[0].fb,'FALSE');
  assert.match(confirmed.items[0].body,/Nêu bởi/);
  assert.equal(list.find(c=>c.id==='AI-HINTS').status,'info');
  assert.doesNotMatch(JSON.stringify(list),/ĐỦ ĐIỀU KIỆN PHÊ DUYỆT|NÊN DUYỆT/);
  const none=ui.getStageCriteria('llm',{},{advisory:{...advisory,ai_review:{status:'NOT_EVALUABLE',reasons:['Không có file nguồn']}}},d);
  assert.equal(none.find(c=>c.id==='AI').status,'unknown');
});

test('criteria queue: pending criteria ask the BO, settled ones are listed separately, and each shows its vote state',()=>{
  const advisory={findings:[],stages:[],summary:{status:'DISABLED',items:[],reasons:[]},ai_review:{status:'COMPLETE',counts:{rule:0,llm_confirmed:0,hints:0},calls:1}};
  const row=(id,status,myVote)=>({criterion_id:id,statement:'Tiêu chí '+id,instances:[{title:'Nhận định',evidence:'e',source:'llm'}],status,my_vote:myVote});
  const d={autocab:{criteria_queue:{
    pending:[row('crit-a',{counts:{REQUIRED:2,NOT_APPLICABLE:0,CONTEXTUAL:1},votes:3,confidence:0.4,settled:false,needs:3},null)],
    settled:[row('crit-b',{counts:{REQUIRED:6,NOT_APPLICABLE:0,CONTEXTUAL:0},votes:6,confidence:0.78,settled:true,state:'REQUIRED',needs:0},'REQUIRED')],
    thresholds:{min_votes:5,min_confidence:0.6}}}};
  const list=ui.getStageCriteria('llm',{},{advisory},d);
  const queue=list.find(c=>c.id==='CRITERIA-QUEUE'),settled=list.find(c=>c.id==='CRITERIA-SETTLED');
  assert.ok(queue&&settled);
  assert.match(queue.title,/cần BO chọn \(1\)/);
  assert.match(queue.desc,/5 CR/);
  assert.equal(queue.items[0].crit.criterion_id,'crit-a');
  assert.match(settled.title,/đã chốt \(1\)/);
  assert.equal(settled.items[0].crit.my_vote,'REQUIRED');
  const none=ui.getStageCriteria('llm',{},{advisory},{autocab:{}});
  assert.ok(!none.find(c=>c.id==='CRITERIA-QUEUE'));
});

test('criteria scoreboard: verdicts, violations of required criteria and passed criteria are separate groups',()=>{
  const advisory={findings:[],stages:[],summary:{status:'DISABLED',items:[],reasons:[]},ai_review:{status:'COMPLETE',counts:{rule:0,llm_confirmed:0,hints:0},calls:1}};
  const row=(id,verdict)=>({criterion_id:id,statement:'Tiêu chí '+id,verdict,reason:'lý do',method:'rule',instances:[],status:{counts:{},votes:0,confidence:0,settled:false,needs:5},my_vote:null});
  const d={autocab:{criteria_queue:{pending:[row('a','FAIL'),row('b','UNSURE')],violations:[row('c','FAIL')],passed:[row('d','PASS')],settled:[],thresholds:{min_votes:5,min_confidence:0.6}}}};
  const list=ui.getStageCriteria('llm',{},{advisory},d);
  const by=id=>list.find(c=>c.id===id);
  assert.match(by('CRITERIA-QUEUE').title,/cần BO chọn \(2\)/);
  assert.equal(by('CRITERIA-QUEUE').items[0].status,'warn');
  assert.equal(by('CRITERIA-QUEUE').items[1].status,'unknown');
  assert.equal(by('CRITERIA-VIOLATIONS').status,'fail');
  assert.match(by('CRITERIA-PASSED').title,/đạt \/ không áp dụng/);
  assert.equal(by('CRITERIA-PASSED').items[0].status,'pass');
  assert.ok(!by('CRITERIA-SETTLED'));
});
// Shape of CR_NORMAL_IP_20025594869: blocking MOP findings among hundreds of notes, rules waiting on the BO, no topology/schedule.
const sample={findings:[
  ...Array.from({length:3},(_,i)=>({origin:'BO_RULE',code:'INCOMPLETE_STEP',severity:'HIGH',title:'Bước thiếu dữ liệu',detail:'command',step_uid:'s'+i})),
  {origin:'AUTOCAB_LINT',code:'RISK-SERVICE-IMPACT',severity:'WARNING',title:'Lệnh có thể ảnh hưởng dịch vụ',detail:'x'},
  ...Array.from({length:264},(_,i)=>({origin:'BO_RULE',code:'ACTION_RULE_INFERRED',severity:'LOW',title:'Phân loại bằng rule',detail:'x',step_uid:'n'+i})),
  {origin:'AUTOCAB_LINT',code:'RISK-UNCLASSIFIED',severity:'INFO',title:'Lệnh chưa phân loại',detail:'x'}],
  stages:[{stage:'LINT',status:'COMPLETE',evaluated_units:274,eligible_units:274},
    {stage:'IMPACT',status:'NOT_EVALUABLE',evaluated_units:0,eligible_units:0,reasons:['Chưa nhập inventory offline có nguồn.']},
    {stage:'COORDINATION',status:'NOT_EVALUABLE',evaluated_units:0,eligible_units:0,reasons:['Chưa cung cấp lịch.']}],
  cab_evaluation:{groups:[
    {group:'BILLING',status:'PASS',violations:[],passed_rules:['RULE-BLACKOUT-BILLING'],missing_fields:[],questions:[],recommendations:[],auto_fields:['time_window'],evidence_refs:['GNOC:x:start_at']},
    {group:'ROLLBACK',status:'NOT_APPLICABLE',violations:[],passed_rules:[],missing_fields:[],questions:[],recommendations:[],auto_fields:['domain'],evidence_refs:['GNOC:x:scope']},
    {group:'HA',status:'NOT_EVALUABLE',violations:[],passed_rules:[],missing_fields:['is_active_standby_pair'],questions:['Có tác động vào cặp dự phòng Active/Standby?'],recommendations:[],auto_fields:[],evidence_refs:[]}]}};
test('MOP stage puts blocking findings first and folds notes into one card',()=>{
  const list=ui.getStageCriteria('mop',{},{advisory:sample},{});
  assert.deepEqual(list.map(c=>c.status),['fail','warn','info']);
  assert.equal(list[2].id,'NOTES');assert.equal(list[2].items.length,2);
  assert.match(list.summary,/^1 lỗi chặn · 1 cảnh báo · 2 nhóm ghi chú · 274 bước/);
  assert.deepEqual(ui.stageVerdict('mop',list),{cls:'failed',label:'1 lỗi chặn'});
});
test('rules stage asks the BO in words and shows what the machine took from GNOC',()=>{
  const list=ui.getStageCriteria('rules',{},{advisory:sample},{});
  assert.deepEqual(list.map(c=>c.id),['HA','BILLING','ROLLBACK']);
  assert.deepEqual(list[0].items.map(i=>[i.label,i.text]),[['BO cần trả lời','Có tác động vào cặp dự phòng Active/Standby?']]);
  assert.ok(list[1].items.some(i=>i.label==='Máy tự lấy'&&i.text.includes('GNOC:x:start_at')));
  assert.equal(list.summary,'QĐ 1703: 1 đạt · 0 vi phạm · 1 không áp dụng · 1 cần BO trả lời');
  assert.deepEqual(ui.stageVerdict('rules',list),{cls:'ask',label:'Cần BO trả lời 1 nhóm'});
});
test('impact stage without topology or schedule is grey, never "complete"',()=>{
  const list=ui.getStageCriteria('impact',{},{advisory:sample},{});
  assert.ok(list.every(c=>c.status==='skipped'));
  assert.deepEqual(ui.stageVerdict('impact',list),{cls:'neutral',label:'Không đánh giá – thiếu nguồn'});
  const conflict={...sample,stages:[{stage:'COORDINATION',status:'COMPLETE',evaluated_units:2,eligible_units:2}],coordination_evaluation:{conflicts:[{cr_id:'CR_B',targets:['PE'],services:[]}]}};
  assert.equal(ui.stageVerdict('impact',ui.getStageCriteria('impact',{},{advisory:conflict},{})).cls,'failed');
});
test('MOP findings name the Excel cell, node and command, fold shared template cells, and merge checkers on the same cells',()=>{
  const nodes=['N1','N2','N3','N4','N5','N6'];
  const steps=[...nodes.map((n,i)=>({uid:'t'+i,node:n,source:'Check Before Change!E17',command:'show system resources'})),
    {uid:'ctx',node:'SVI04',source:'Execute!E143',command:'vrf context APP_T5'},{uid:'r1',node:'SVI04',source:'Execute!E144',command:'no ip route 10.6.0.0/24 Vlan1 1.1.1.1'},
    {uid:'p',node:'AGG',source:'Execute!E5',command:'ip route-static <IP> 255.255.255.0 1.1.1.1'}];
  const advisory={findings:[
    ...nodes.map((n,i)=>({origin:'BO_RULE',code:'AMBIGUOUS_EXPECTED',severity:'MEDIUM',title:'Ngưỡng chưa có tên chỉ số',detail:"Điều kiện '>= 20'",step_uid:'t'+i,evidence_refs:['Check Before Change!E17']})),
    {origin:'AUTOCAB_LINT',code:'XCHK-AFTER-VRF',severity:'ERROR',title:'SVI04: thay đổi ở VRF APP_T5 (nghi gõ nhầm APP_T5 ↔ APP_T6)',detail:'Sửa E143',step_uid:'ctx',evidence_refs:['Execute!E143','Execute!E149']},
    {origin:'BO_RULE',code:'INCOMPLETE_STEP',severity:'HIGH',title:'Bước thiếu dữ liệu',detail:'command',step_uid:'p',evidence_refs:['Execute!E5']},
    {origin:'AUTOCAB_LINT',code:'XCHK-PLACEHOLDER',severity:'ERROR',title:'AGG: tham số mẫu chưa thay trong lệnh',detail:'còn <IP>',step_uid:'p',evidence_refs:['Execute!E5']},
    {origin:'BO_RULE',code:'WRITE_IN_CHECK',severity:'INFO',title:'Lưu cấu hình trong bước kiểm tra',detail:'copy',step_uid:'x',evidence_refs:['Check Before Change!E21']},
    {origin:'BO_RULE',code:'WRITE_IN_CHECK',severity:'WARNING',title:'Lệnh chuyển ngữ cảnh trong bước kiểm tra',detail:'end',step_uid:'y',evidence_refs:['Check Before Change!E9']}],
    stages:[{stage:'LINT',status:'COMPLETE',evaluated_units:9,eligible_units:9}]};
  const list=ui.getStageCriteria('mop',{},{advisory},{mops:[{steps}]});
  assert.equal(ui.stageVerdict('mop',list).label,'2 lỗi chặn');
  const vrf=list.find(c=>c.id==='XCHK-AFTER-VRF');
  assert.equal(vrf.title,'Kiểm tra sau xem sai VRF/bảng định tuyến');
  assert.deepEqual([vrf.items[0].label,vrf.items[0].text],['Execute!E143','SVI04 · `vrf context APP_T5`']);
  const placeholder=list.find(c=>c.id==='XCHK-PLACEHOLDER');
  assert.match(placeholder.desc,/cùng vấn đề: INCOMPLETE_STEP/);
  assert.ok(!list.some(c=>c.id==='INCOMPLETE_STEP'));
  const ambiguous=list.find(c=>c.id==='AMBIGUOUS_EXPECTED');
  assert.equal(ambiguous.items.length,1);
  assert.match(ambiguous.items[0].text,/^6 node: N1, N2, N3… · `show system resources`$/);
  assert.equal(list.find(c=>c.id==='WRITE_IN_CHECK').status,'warn');
  assert.ok(list.find(c=>c.id==='NOTES').items.some(i=>i.text==='Lưu cấu hình trong bước kiểm tra'));
  assert.doesNotMatch(JSON.stringify(list.map(c=>c.items)),/"label":"(?:t\d|ctx|p)"/);
});
test('a run in progress never shows the previous result as if it were this run',()=>{
  const previous={stale:false,findings:[{origin:'AUTOCAB_LINT',code:'XCHK-AFTER-VRF',severity:'ERROR',title:'old',detail:'old'}],stages:[],cab_evaluation:{groups:[]}};
  const job={status:'RUNNING',advisory:null,progress:[{step:'INTAKE',status:'COMPLETE'},{step:'POLICY',status:'COMPLETE'},{step:'CAB_RULES',status:'COMPLETE'},{step:'MOP',status:'RUNNING'}]};
  for(const stage of ['mop','rules','impact','llm']){
    const list=ui.getStageCriteria(stage,{},job,{autocab:{latest:previous}});
    assert.deepEqual(list.map(c=>c.status),['running']);
    assert.doesNotMatch(JSON.stringify(list),/old/);
  }
  const done={...job,status:'COMPLETE',advisory:previous};
  assert.equal(ui.getStageCriteria('mop',{},done,{}).find(c=>c.status==='fail').title,'Kiểm tra sau xem sai VRF/bảng định tuyến');
});
test('kb answers: reason is required only when the BO differs from a decided machine verdict',()=>{
  assert.match(ui.verdictCheck('FAIL','PASS',''),/lý do/);
  assert.match(ui.verdictCheck('FAIL','PASS','ok'),/lý do/);
  assert.equal(ui.verdictCheck('FAIL','FAIL',''),'');
  assert.equal(ui.verdictCheck('UNSURE','PASS',''),'');
  assert.equal(ui.verdictCheck('','FAIL',''),'');
  assert.match(ui.verdictCheck('FAIL','',''),/Chọn kết luận/);
});
test('kb "Phụ thuộc" needs a feature or a reason of at least 3 characters',()=>{
  assert.match(ui.dependCheck([],''),/Chọn đặc trưng/);
  assert.match(ui.dependCheck([],'ab'),/Chọn đặc trưng/);
  assert.equal(ui.dependCheck(['actions'],''),'');
  assert.equal(ui.dependCheck([],'Tùy lưu lượng'),'');
});
test('kb patch updates the matching queue item in every list',()=>{
  const q={pending:[{criterion_id:'a'}],violations:[],passed:[{criterion_id:'b'}],settled:[{criterion_id:'a'}]};
  ui.applyKbPatch(q,'a',{my_verdict:{bo_verdict:'PASS',reason:''}});
  assert.equal(q.pending[0].my_verdict.bo_verdict,'PASS');assert.equal(q.settled[0].my_verdict.bo_verdict,'PASS');assert.equal(q.passed[0].my_verdict,undefined);
  ui.applyKbPatch(null,'a',{});
});
test('criterion card shows the three verdict buttons, the reason box, and applicability only while unsettled',()=>{
  const base={criterion_id:'crit-x',statement:'Rollback phải đối xứng',verdict:'FAIL',method:'rule',instances:[],status:{counts:{REQUIRED:0,NOT_APPLICABLE:0,CONTEXTUAL:0},votes:0,confidence:0,settled:false}};
  const html=ui.critHtml(base);
  assert.equal((html.match(/data-kbverdict=/g)||[]).length,3);
  assert.match(html,/data-kbreason="verdict"/);assert.match(html,/data-kbapply="REQUIRED"/);assert.match(html,/data-kbapply="NOT_APPLICABLE"/);
  assert.match(html,/Phụ thuộc, cần nêu rõ/);assert.equal((html.match(/data-kbfeature=/g)||[]).length,6);
  assert.doesNotMatch(html,/data-critvote/);assert.doesNotMatch(html,/>Tùy</);
  const settled=ui.critHtml({...base,status:{...base.status,settled:true,state:'REQUIRED',votes:6,confidence:0.8}});
  assert.doesNotMatch(settled,/data-kbapply/);assert.match(settled,/data-kbverdict=/);
  const mine=ui.critHtml({...base,my_verdict:{bo_verdict:'PASS',reason:'Đã có <b>Guide</b>'},my_applicability:{choice:'CONTEXTUAL',depends_on:['actions'],reason:'x'}});
  assert.match(mine,/picked[^>]*data-kbverdict="PASS"/);assert.match(mine,/data-kbfeature="actions" checked/);assert.match(mine,/Đã có &lt;b&gt;Guide&lt;\/b&gt;/);
});
test('criteria queue description no longer offers a bare "Tùy" option',()=>{
  const advisory={findings:[],stages:[],cab_evaluation:{groups:[]},summary:{},ai_review:{status:'COMPLETE',criteria:[]}};
  const q={pending:[{criterion_id:'c',statement:'s',verdict:'FAIL',instances:[],status:{counts:{},settled:false}}],violations:[],passed:[],settled:[],thresholds:{min_votes:5,min_confidence:0.6}};
  const list=ui.getStageCriteria('llm',{},{advisory},{autocab:{criteria_queue:q}});
  const card=list.find(c=>c.id==='CRITERIA-QUEUE');
  assert.ok(card);assert.doesNotMatch(card.desc,/Bắt buộc \/ Không áp dụng \/ Tùy/);assert.match(card.desc,/nếu phụ thuộc thì nêu rõ/);
});
