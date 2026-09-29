from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from app.advisor.models import AdvisoryCreateRequest, AdvisoryFinding, AdvisoryResult, BOSnapshot, StageResult
from app.mop.linter import MOPLinter
from app.mop.models import MOPBundle, MOPStep, MOPStepType
from app.parsers.package_llm import annotate_package_steps
from app.advisor.cab_adapter import evaluate_confirmed_fields
from app.advisor.topology import analyze_target


def canonical_hash(value) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


PHASE_MAP = {
    "before": MOPStepType.PRE_CHECK,
    "change": MOPStepType.EXECUTION,
    "after": MOPStepType.POST_CHECK,
    "rollback": MOPStepType.ROLLBACK,
}


class AdvisorService:
    def __init__(self) -> None:
        self.linter = MOPLinter()

    def evaluate(self, snapshot: BOSnapshot, request: AdvisoryCreateRequest, request_hash: str) -> AdvisoryResult:
        findings: list[AdvisoryFinding] = []
        stages: list[StageResult] = []
        scripts = deepcopy(snapshot.parsed.get("scripts", []))
        for script in scripts:
            for step in script.get('steps', []):
                correction = request.step_corrections.get(step['uid'], {})
                if set(correction) - {'phase', 'node', 'ip', 'action'}:
                    raise ValueError('Unsupported step correction')
                step.update(correction)
        cab_evaluation = {}
        impact_evaluation = []

        for script in scripts:
            for item in script.get("findings", []):
                findings.append(AdvisoryFinding(
                    id=f"bo:{script['artifact_uid']}:{item.get('id', canonical_hash(item)[:12])}",
                    origin="BO_RULE", code=item.get("code", "BO_FINDING"), severity=item.get("severity", "INFO"),
                    title=item.get("title", "Phát hiện parser BO"), detail=item.get("detail", ""),
                    step_uid=next((step.get("uid") for step in script.get("steps", []) if step.get("source") == item.get("source") and step.get("node") == item.get("node")), None),
                    evidence_refs=[item.get("source")] if item.get("source") else [],
                ))

        if "LINT" in request.stages:
            lint_units = 0
            for script in scripts:
                grouped = {kind: [] for kind in MOPStepType}
                step_uids: dict[int, str] = {}
                for number, raw in enumerate(script.get("steps", []), 1):
                    phase = PHASE_MAP.get(raw.get("phase"))
                    if phase is None:
                        continue
                    grouped[phase].append(MOPStep(
                        step_no=number, step_type=phase, title=raw.get("action") or raw.get("task_name") or raw.get("command", ""),
                        command=raw.get("command"), target=raw.get("node"), expected_output=raw.get("expected"),
                    ))
                    step_uids[number] = raw.get("uid")
                    lint_units += 1
                result = self.linter.lint_bundle(MOPBundle(
                    mop_id=script["artifact_uid"], title=script.get("mop_code") or script.get("filename") or "MOP",
                    pre_checks=grouped[MOPStepType.PRE_CHECK], execution_steps=grouped[MOPStepType.EXECUTION],
                    post_checks=grouped[MOPStepType.POST_CHECK], rollback_steps=grouped[MOPStepType.ROLLBACK],
                ))
                for item in result.findings:
                    step_uid = step_uids.get(item.step_number) if item.step_number else None
                    findings.append(AdvisoryFinding(
                        id=f"lint:{script['artifact_uid']}:{item.id}", origin="AUTOCAB_LINT",
                        code=item.category.value, severity=item.severity.value,
                        title=item.message, detail=item.suggestion or item.evidence or item.message,
                        step_uid=step_uid, evidence_refs=[step_uid] if step_uid else [script["artifact_uid"]],
                    ))
            stages.append(StageResult(stage="LINT", status="COMPLETE", evaluated_units=lint_units, eligible_units=lint_units))
        else:
            stages.append(StageResult(stage="LINT", status="DISABLED"))

        if "CAB_RULES" in request.stages:
            cab_evaluation = evaluate_confirmed_fields(request.confirmed_fields)
            groups = cab_evaluation['groups']
            evaluated = sum(g['status'] != 'NOT_EVALUABLE' for g in groups)
            reasons = [g['group'] + ': ' + ', '.join(g['missing_fields']) for g in groups if g['missing_fields']]
            for group in groups:
                for violation in group['violations']:
                    findings.append(AdvisoryFinding(
                        id='cab:' + violation['rule_id'], origin='AUTOCAB_CAB', code=violation['rule_id'],
                        severity=violation['severity'], title=violation['message'],
                        detail=violation['evidence'], evidence_refs=group['evidence_refs'],
                    ))
            stages.append(StageResult(stage='CAB_RULES',
                status='COMPLETE' if evaluated == len(groups) else 'PARTIAL' if evaluated else 'NOT_EVALUABLE',
                evaluated_units=evaluated, eligible_units=len(groups), reasons=reasons))
        else:
            stages.append(StageResult(stage="CAB_RULES", status="DISABLED"))
        if "LLM" in request.stages:
            commands = []
            sources = {}
            for script in scripts:
                for step in script.get("steps", []):
                    uid = step.get("uid")
                    if not uid or not step.get("command"):
                        continue
                    sources[uid] = step.get("source")
                    commands.append({
                        "source_ref": uid, "phase": step.get("phase"),
                        "description": step.get("action") or step.get("task_name") or "",
                        "command": step.get("command", ""), "expected_output": step.get("expected", ""),
                    })
            llm = annotate_package_steps(commands)
            stage_status = {
                "COMPLETE": "COMPLETE", "PARTIAL": "PARTIAL", "FAILED": "FAILED",
                "SKIPPED": "NOT_EVALUABLE", "UNAVAILABLE": "NOT_EVALUABLE",
            }.get(llm.status, "FAILED")
            stages.append(StageResult(
                stage="LLM", status=stage_status, evaluated_units=llm.annotated_steps,
                eligible_units=llm.total_steps, reasons=llm.warnings,
            ))
            for annotation in llm.annotations:
                findings.append(AdvisoryFinding(
                    id=f"llm:{annotation.source_ref}", origin="AUTOCAB_LLM", code="LLM_STEP_ANNOTATION",
                    severity="INFO", title=annotation.action_description,
                    detail=(f"Gợi ý {annotation.action_kind}; phase={annotation.phase_suggestion or 'UNKNOWN'}; "
                            f"confidence={annotation.confidence:.2f}; evidence: {annotation.evidence_quote}"),
                    step_uid=annotation.source_ref,
                    evidence_refs=[annotation.source_ref] + ([sources[annotation.source_ref]] if sources.get(annotation.source_ref) else []),
                ))
        if "IMPACT" in request.stages:
            if request.topology is None:
                stages.append(StageResult(stage='IMPACT', status='NOT_EVALUABLE', reasons=['Chưa nhập inventory offline có nguồn.']))
            else:
                for script in scripts:
                    for step in script.get('steps', []):
                        if step.get('phase') != 'change':
                            continue
                        record = request.confirmed_effects.get(step['uid'], {})
                        effect = record.get('value', 'UNKNOWN') if record.get('state') == 'CONFIRMED' and record.get('evidence_refs') else 'UNKNOWN'
                        target = {'name': step.get('node'), 'ip': step.get('ip'),
                                  'site': record.get('site'), 'vrf': record.get('vrf')}
                        impact_evaluation.append({'step_uid': step['uid'],
                            **analyze_target(target, effect, request.topology)})
                completed = sum(item['status'] in ('ASSESSED_OFFLINE', 'NO_AVAILABILITY_PROPAGATION') for item in impact_evaluation)
                stages.append(StageResult(stage='IMPACT',
                    status='COMPLETE' if impact_evaluation and completed == len(impact_evaluation) else 'PARTIAL' if completed else 'NOT_EVALUABLE',
                    evaluated_units=completed, eligible_units=len(impact_evaluation),
                    reasons=[] if completed == len(impact_evaluation) and completed else ['Cần xác nhận mapping và loại tác động cho các bước chưa đánh giá.']))

        status = "PARTIAL" if any(stage.status in {"NOT_EVALUABLE", "PARTIAL", "FAILED"} for stage in stages) else "COMPLETE"
        advisory_id = "advisory-" + str(uuid5(NAMESPACE_URL, f"autocab-bo:{request_hash}"))
        content = {
            "advisory_id": advisory_id, "snapshot_id": snapshot.snapshot_id, "source_cr_id": snapshot.source_cr_id,
            "source_revision": snapshot.source_revision, "parse_id": snapshot.parse_id,
            "review_revision": request.review_revision, "status": status,
            "stages": [stage.model_dump(mode="json") for stage in stages],
            "findings": [item.model_dump(mode="json") for item in findings],
            "cab_evaluation": cab_evaluation,
            "impact_evaluation": impact_evaluation,
        }
        return AdvisoryResult(**content, created_at=datetime.now(timezone.utc), result_hash=canonical_hash(content))
