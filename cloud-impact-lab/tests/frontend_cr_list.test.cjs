const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../app/static/app.js"), "utf8");
const context = vm.createContext({
  document: { readyState: "loading", addEventListener() {} },
  console,
  setTimeout,
});
vm.runInContext(source, context);

test("CR stages follow approval and lifecycle, not triage risk", () => {
  context.cases = [
    { approval_status: "PENDING", status: "SCHEDULED", triage_status: "RED" },
    { approval_status: "APPROVED", status: "IN_PROGRESS", triage_status: "RED" },
    { approval_status: "REJECTED", status: "SCHEDULED", triage_status: "GREEN" },
    { approval_status: "APPROVED", status: "COMPLETED", triage_status: "YELLOW" },
  ];
  const stages = vm.runInContext("cases.map(crLifecycleStage)", context);
  assert.deepEqual([...stages], ["waiting", "processing", "closed", "closed"]);
});

test("CR list includes stored records missing from the review snapshot", () => {
  context.crs = [{ id: "CR-001", approval_status: "PENDING" }, { id: "CR-002", approval_status: "REJECTED" }];
  context.queue = { items: [{ cr_id: "CR-001", triage_status: "RED" }] };
  vm.runInContext("state.crs = crs", context);
  const rows = vm.runInContext("allCrListItems(queue).map(({ cr_id, triage_status }) => [cr_id, triage_status])", context);
  assert.deepEqual(JSON.parse(JSON.stringify(rows)), [["CR-001", "RED"], ["CR-002", null]]);
});

test("graph icons are embedded SVGs for infrastructure and CR nodes", () => {
  for (const type of ["Host", "VM", "Service", "Rack", "Site", "Database", "CR"]) {
    context.type = type;
    const uri = vm.runInContext("graphIcon(type)", context);
    assert.match(uri, /^data:image\/svg\+xml;utf8,/);
    assert.match(decodeURIComponent(uri.split(",")[1]), /<svg[^>]+><(rect|circle|ellipse|path)/);
  }
});
