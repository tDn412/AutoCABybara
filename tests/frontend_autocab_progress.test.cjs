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
  assert.equal(ui.steps.length,7);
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
