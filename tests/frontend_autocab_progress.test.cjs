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
  assert.equal(list.summary,'QĐ 1703: 1/3 đạt · 1 vi phạm · 1 thiếu dữ liệu');
  assert.deepEqual(list.map(c=>c.status),['pass','fail','unknown','na']);
  assert.match(list[2].items[0].text,/target_region/);
  assert.equal(list[1].items[0].label,'RULE-GEN-01-PAIR');
});
test('impact without topology is unknown, not pass',()=>{
  const advisory={findings:[],stages:[{stage:'IMPACT',status:'NOT_EVALUABLE',evaluated_units:0,eligible_units:0,reasons:['Chưa nhập inventory']},
    {stage:'COORDINATION',status:'NOT_EVALUABLE',evaluated_units:0,eligible_units:0,reasons:['Chưa có nguồn lịch']}]};
  const list=ui.getStageCriteria('impact',{},{advisory},{});
  assert.deepEqual(list.map(c=>c.status),['unknown','unknown']);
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
