const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../app/static/cab/bundle-ui.js'), 'utf8');
const escape = value => String(value ?? '').replace(/[&<>"']/g, char =>
  ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));
const context = {e: escape, badge: (_, label) => `<span>${escape(label)}</span>`};
vm.createContext(context);
vm.runInContext(source + '\nglobalThis.testAssessmentHtml = testAssessmentHtml;', context);

test('assessment appears beside its checklist result with escaped evidence', () => {
  const html = context.testAssessmentHtml({uid: 'step-1'}, {test_evaluations: {'step-1': {
    evaluation_id: 'test-eval-1', expected_source: 'Sheet1!F5', evaluated_at: '2026-10-07T10:00:00Z',
    result: {status: 'COMPLETE', verdict: 'FAIL', reason: 'Peer is Idle.',
      evidence: [{capture_id: 'after', quote: '<script>alert(1)</script>'}]}
  }}, test_evaluation_reviews: {'test-eval-1': [{decision: 'REJECT', actor: 'Engineer', reason: 'Wrong <node>'}]}});
  assert.match(html, /LLM: không đạt/);
  assert.match(html, /Sheet1!F5/);
  assert.match(html, /&lt;script&gt;/);
  assert.match(html, /Wrong &lt;node&gt;/);
  assert.match(html, /data-evaluation-id="test-eval-1"/);
  assert.doesNotMatch(html, /<script>/);
  assert.equal(context.testAssessmentHtml({uid: 'other'}, {test_evaluations: {}}), '');
});

test('checklist table keeps the verdict in the existing actual-result cell', () => {
  context.state = {tab: 'tests'};
  const target = {innerHTML: '', querySelectorAll: () => []};
  const record = {uid: 'step-1', sequence: '', service: '', scale: '', system: '',
    conditions: '', region: '', province: '', case: 'show version', method: 'show version',
    action: 'Check node status', missing_fields: [], expected: 'Version 21', actual: '',
    status: 'NOT_RUN', source: 'Sheet1!2', expected_source: 'Sheet1!F2', actual_source: 'Sheet1!H2'};
  context.renderBundleTab(target, {tests: [{filename: 'Checklist.xlsx', purpose: 'CHECKLIST',
    warnings: [], cases: [record]}], test_evaluations: {'step-1': {
    evaluation_id: 'test-eval-1', expected_source: 'Sheet1!F2', evaluated_at: '2026-10-07T10:00:00Z',
    result: {status: 'COMPLETE', verdict: 'FAIL', reason: 'Wrong version', evidence: []}
  }}});
  assert.equal((target.innerHTML.match(/<th>/g) || []).length, 6);
  assert.match(target.innerHTML, /Mô tả: Check node status/);
  assert.match(target.innerHTML, /LLM: không đạt/);
  assert.match(target.innerHTML, /Wrong version/);
});
