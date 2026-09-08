const test = require("node:test");
const assert = require("node:assert/strict");

const { buildAnimationSteps, buildImpactPathEdges } = require("../app/static/impact_animation.js");

function entity(id, name, type, impact, path, rule, details = {}) {
  return {
    id,
    name,
    type,
    impact,
    path,
    evidence: [{ rule, to_entity: id, details }],
  };
}

const impact = {
  affected_entities: [
    entity("host:17", "compute-17", "Host", "UNAVAILABLE", ["host:17"], "CHANGE_EFFECT", { action: "REBOOT" }),
    entity("vm:01", "payment-vm-01", "VM", "UNAVAILABLE", ["host:17", "vm:01"], "HOST_TO_VM"),
    entity("instance:01", "payment-01", "ServiceInstance", "UNAVAILABLE", ["host:17", "vm:01", "instance:01"], "VM_TO_SERVICE_INSTANCE"),
    entity(
      "service:payment",
      "Payment",
      "Service",
      "DEGRADED",
      ["host:17", "vm:01", "instance:01", "service:payment"],
      "SERVICE_REPLICA_AVAILABILITY",
      { total_instances: 3, remaining_instances: 2, minimum_available_replicas: 2 },
    ),
  ],
};

test("builds propagation waves in deterministic rule order", () => {
  const steps = buildAnimationSteps(impact);
  assert.deepEqual(steps.map((step) => step.rule), [
    "CHANGE_EFFECT",
    "HOST_TO_VM",
    "VM_TO_SERVICE_INSTANCE",
    "SERVICE_REPLICA_AVAILABILITY",
  ]);
  assert.deepEqual(steps.map((step) => step.entityIds), [
    ["host:17"],
    ["vm:01"],
    ["instance:01"],
    ["service:payment"],
  ]);
});

test("explains the replica threshold in the service step", () => {
  const serviceStep = buildAnimationSteps(impact).at(-1);
  assert.match(serviceStep.description, /2\/3 replicas remain; minimum 2 → DEGRADED/);
});

test("deduplicates path edges and reveals each edge with its target step", () => {
  const steps = buildAnimationSteps(impact);
  const edges = buildImpactPathEdges(impact, steps);
  assert.deepEqual(edges.map(({ source, target, stepIndex }) => ({ source, target, stepIndex })), [
    { source: "host:17", target: "vm:01", stepIndex: 1 },
    { source: "vm:01", target: "instance:01", stepIndex: 2 },
    { source: "instance:01", target: "service:payment", stepIndex: 3 },
  ]);
});

test("groups parallel targets into one propagation wave", () => {
  const parallel = structuredClone(impact);
  parallel.affected_entities.splice(1, 0, entity("host:22", "compute-22", "Host", "UNAVAILABLE", ["host:22"], "CHANGE_EFFECT", { action: "REBOOT" }));
  const steps = buildAnimationSteps(parallel);
  assert.deepEqual(steps[0].entityIds, ["host:17", "host:22"]);
});
