(function exposeImpactAnimation(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.ImpactAnimation = api;
})(typeof globalThis !== "undefined" ? globalThis : this, () => {
  const RULE_ORDER = [
    "CHANGE_EFFECT",
    "HOST_TO_VM",
    "VM_TO_SERVICE_INSTANCE",
    "SERVICE_REPLICA_AVAILABILITY",
    "HARD_DEPENDENCY_FAILURE",
  ];

  const RULE_TITLES = {
    CHANGE_EFFECT: "Seed the change effect",
    HOST_TO_VM: "Propagate Host → VM",
    VM_TO_SERVICE_INSTANCE: "Propagate VM → Service Instance",
    SERVICE_REPLICA_AVAILABILITY: "Evaluate service availability",
    HARD_DEPENDENCY_FAILURE: "Propagate hard dependency failure",
  };

  function lastEvidence(entity) {
    return entity.evidence?.[entity.evidence.length - 1] || { rule: "UNKNOWN", details: {} };
  }

  function entityNames(entities) {
    return entities.map((entity) => entity.name || entity.id).join(", ");
  }

  function describeStep(rule, entities) {
    if (rule === "CHANGE_EFFECT") {
      const changes = entities.map((entity) => {
        const evidence = lastEvidence(entity);
        return `${evidence.details?.action || "Change"} marks ${entity.name || entity.id} ${entity.impact}`;
      });
      return `${changes.join("; ")}. These nodes seed the propagation frontier.`;
    }

    if (rule === "HOST_TO_VM") {
      return `Follow incoming RUNS_ON relationships. Hosted VMs become UNAVAILABLE: ${entityNames(entities)}.`;
    }

    if (rule === "VM_TO_SERVICE_INSTANCE") {
      return `Follow incoming RUNS_ON relationships. Service instances become UNAVAILABLE: ${entityNames(entities)}.`;
    }

    if (rule === "SERVICE_REPLICA_AVAILABILITY") {
      return entities.map((entity) => {
        const details = lastEvidence(entity).details || {};
        const total = details.total_instances ?? "?";
        const remaining = details.remaining_instances ?? "?";
        const minimum = details.minimum_available_replicas ?? "?";
        return `${entity.name || entity.id}: ${remaining}/${total} replicas remain; minimum ${minimum} → ${entity.impact}`;
      }).join(". ") + ".";
    }

    if (rule === "HARD_DEPENDENCY_FAILURE") {
      return `Follow reverse hard DEPENDS_ON relationships only. Dependent services become UNAVAILABLE: ${entityNames(entities)}.`;
    }

    return `Reveal calculated impact for ${entityNames(entities)}.`;
  }

  function buildAnimationSteps(impact) {
    if (Array.isArray(impact?.steps) && impact.steps.length) {
      return impact.steps.map((step, index) => ({
        index,
        rule: step.rule_id || "UNKNOWN",
        title: RULE_TITLES[step.rule_id] || `${step.phase || "Propagation"}: ${step.rule_id || "calculated impact"}`,
        description: step.reason || `Reveal calculated impact for ${step.to_entity || "the affected entity"}.`,
        entityIds: step.to_entity ? [step.to_entity] : [],
      }));
    }
    const affected = impact?.affected_entities || [];
    const groups = new Map();

    for (const entity of affected) {
      const rule = lastEvidence(entity).rule || "UNKNOWN";
      if (!groups.has(rule)) groups.set(rule, []);
      groups.get(rule).push(entity);
    }

    const orderedRules = [
      ...RULE_ORDER.filter((rule) => groups.has(rule)),
      ...[...groups.keys()].filter((rule) => !RULE_ORDER.includes(rule)).sort(),
    ];

    return orderedRules.map((rule, index) => {
      const entities = groups.get(rule);
      return {
        index,
        rule,
        title: RULE_TITLES[rule] || "Reveal calculated impact",
        description: describeStep(rule, entities),
        entityIds: entities.map((entity) => entity.id),
      };
    });
  }

  function buildImpactPathEdges(impact, steps) {
    const stepByEntity = new Map();
    for (const step of steps) {
      for (const entityId of step.entityIds) stepByEntity.set(entityId, step.index);
    }

    const pairs = new Map();
    const addPath = (path, fallbackStep) => {
      if (!Array.isArray(path)) return;
      for (let index = 0; index < path.length - 1; index += 1) {
        const source = path[index];
        const target = path[index + 1];
        const key = `${source}\u0000${target}`;
        const stepIndex = stepByEntity.get(target) ?? fallbackStep;
        const current = pairs.get(key);
        if (!current || stepIndex < current.stepIndex) {
          pairs.set(key, { source, target, stepIndex });
        }
      }
    };

    for (const entity of impact?.affected_entities || []) {
      const fallbackStep = stepByEntity.get(entity.id) ?? 0;
      addPath(entity.path, fallbackStep);
      for (const evidence of entity.evidence || []) {
        for (const path of Object.values(evidence.details?.unavailable_paths || {})) {
          addPath(path, fallbackStep);
        }
      }
    }

    return [...pairs.values()]
      .sort((left, right) => left.stepIndex - right.stepIndex || left.source.localeCompare(right.source) || left.target.localeCompare(right.target))
      .map((edge, index) => ({ ...edge, id: `impact-${index}-${edge.source}-${edge.target}` }));
  }

  return { RULE_ORDER, buildAnimationSteps, buildImpactPathEdges };
});
