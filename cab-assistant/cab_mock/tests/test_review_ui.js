const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const context=vm.createContext({e:value=>String(value).replaceAll('<','&lt;')});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/review-ui.js'),'utf8'),context);

test('corrections update effective steps and node filters while preserving source',()=>{
  const raw={uid:'s1',node:'old',ip:'1.1.1.1',phase:'change',action:'original',command:'show version',source_phase:'change'};
  const data={mops:[{filename:'mop.xlsx',steps:[raw]}],autocab:{review:{steps:{s1:{node:'new',ip:'2.2.2.2',phase:'before',action:'<edited>',command:'reboot'}}}}};
  const result=context.effectiveMops(data)[0];
  assert.equal(result.steps[0].node,'new');
  assert.equal(result.steps[0].phase,'before');
  assert.equal(result.steps[0].command,'show version');
  assert.equal(result.steps[0].source_phase,'change');
  assert.equal(result.nodes[0].name,'new');
  assert.equal(result.nodes[0].ip,'2.2.2.2');
  assert.equal(raw.node,'old');
  assert.equal(result.steps[0].review_original,raw);
  assert.match(context.correctionEvidence(result.steps[0]),/original/);
});

test('unreviewed steps remain available without an advisor result',()=>{
  const raw={uid:'s2',node:'PE',command:'show version'};
  const result=context.effectiveMops({mop:{steps:[raw]}})[0];
  assert.equal(result.steps[0],raw);
  assert.equal(context.correctionEvidence(raw),'');
});

test('large findings and multi-MOP views use progressive disclosure',()=>{
  const findings=Array.from({length:250},(_,index)=>({id:index}));
  assert.deepEqual(Array.from(context.limitedFindings(findings,100)).map(item=>item.id),Array.from({length:100},(_,index)=>index));
  assert.equal(context.scenarioIndexRequired('all'),true);
  assert.equal(context.scenarioIndexRequired('mop-01.xlsx'),false);
});
