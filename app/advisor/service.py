from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from collections import Counter
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from app.advisor.models import AdvisoryCreateRequest, AdvisoryFinding, AdvisoryResult, BOSnapshot, StageResult
from app.mop.linter import MOPLinter
from app.mop.models import MOPBundle, MOPStep, MOPStepType
from app.parsers.package_llm import annotate_package_steps
from app.advisor.cab_adapter import evaluate_confirmed_fields
from app.advisor.topology import analyze_target
from app.advisor.policy import retrieve_policy
from app.advisor.coordination import evaluate_coordination
from app.advisor.llm import summarize
from app.advisor.versions import current_versions
from app.advisor.review_analysis import contextualize, review_groups, summary_sources, coverage_by_phase, NOTES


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

    def evaluate(self, snapshot: BOSnapshot, request: AdvisoryCreateRequest, request_hash: str, progress=None) -> AdvisoryResult:
        def start(step, message):
            if progress:
                progress.start(step, message)

        def finish(step, message, outcome="COMPLETE"):
            if progress:
                progress.finish(step, message, outcome)

        start("INTAKE", "Đang kiểm tra snapshot và kết quả parse của hồ sơ.")
        phase_coverage = {}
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

        findings = contextualize(findings, scripts)
        count = sum(len(script.get("steps", [])) for script in scripts)
        finish("INTAKE", f"Đã kiểm tra {len(scripts)} MOP, {count} bước; tái sử dụng bản parse theo snapshot.")
        start("POLICY", "Đang kiểm tra nguồn quy định áp dụng.")
        policy_evaluation = retrieve_policy(snapshot, request.confirmed_fields)
        finish("POLICY", f"Truy xuất {len(policy_evaluation['clauses'])} đoạn quy định có dẫn chiếu; BO cần xác nhận phạm vi áp dụng.", policy_evaluation['status'])
        stages.append(StageResult(stage="POLICY", status=policy_evaluation['status'],
                                  evaluated_units=len(policy_evaluation['clauses']), eligible_units=len(policy_evaluation['clauses']),
                                  reasons=policy_evaluation['reasons']))

        start("CAB_RULES", "Đang đối chiếu các trường có xác nhận và bằng chứng với bộ quy tắc CAB.")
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
        cab_stage = next(item for item in stages if item.stage == "CAB_RULES")
        cab_outcome = "VIOLATIONS" if any(f.origin == "AUTOCAB_CAB" for f in findings) else cab_stage.status
        finish("CAB_RULES", f"Đã đánh giá {cab_stage.evaluated_units}/{cab_stage.eligible_units} nhóm điều kiện.", cab_outcome)
        start("MOP", "Đang rà soát pre-check, thao tác, post-check và rollback.")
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
            if progress:
                progress.emit("MOP", f"Đang yêu cầu LLM chú giải {len(commands)} bước có nguồn; chờ phản hồi.", code="LLM_REQUEST")
            if progress:
                llm = annotate_package_steps(commands,
                    progress=lambda message, level: progress.emit("MOP", message, level=level, code="LLM_PROGRESS"),
                    cache=lambda key, producer: progress.cached("MOP", key, producer))
            else:
                llm = annotate_package_steps(commands)
            if progress:
                progress.emit("MOP", f"LLM đã chú giải {llm.annotated_steps}/{llm.total_steps} bước.", code="LLM_RESULT", evaluated=llm.annotated_steps, total=llm.total_steps)
                for warning in llm.warnings:
                    progress.emit("MOP", warning, level="WARN", code="LLM_WARNING")
            phase_coverage = coverage_by_phase(scripts, llm.annotations)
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
        mop_stages = [item for item in stages if item.stage in {"LINT", "LLM"}]
        mop_outcome = "PARTIAL" if any(item.status in {"PARTIAL", "NOT_EVALUABLE", "FAILED"} for item in mop_stages) else "COMPLETE"
        if mop_outcome == "COMPLETE" and any(f.origin == "AUTOCAB_LINT" and f.severity in {"HIGH", "CRITICAL", "ERROR"} for f in findings):
            mop_outcome = "VIOLATIONS"
        finish("MOP", "Đã hoàn tất rà soát MOP; các phát hiện có liên kết nguồn.", mop_outcome)
        start("IMPACT", "Đang đối chiếu thiết bị và loại tác động với topology có nguồn.")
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
                    status='COMPLETE' if impact_evaluation and completed == len(impact_evaluation) and request.topology.coverage_complete else 'PARTIAL' if completed else 'NOT_EVALUABLE',
                    evaluated_units=completed, eligible_units=len(impact_evaluation),
                    reasons=([] if completed == len(impact_evaluation) and completed else ['Cần xác nhận mapping và loại tác động cho các bước chưa đánh giá.']) + ([] if request.topology.coverage_complete else ['Topology chưa xác nhận bao phủ đầy đủ phạm vi; không kết luận không có ảnh hưởng ngoài nguồn.'])))

        impact_stage = next((item for item in stages if item.stage == "IMPACT"), None)
        finish("IMPACT", ("; ".join(impact_stage.reasons) or "Đã đánh giá trên topology offline có nguồn.") if impact_stage else "Không yêu cầu phân tích ảnh hưởng.", impact_stage.status if impact_stage else "DISABLED")
        start("COORDINATION", "Đang kiểm tra nguồn lịch và CR liên quan.")
        coordination_evaluation = evaluate_coordination(snapshot.source_cr_id, request.coordination, request.topology)
        for conflict in coordination_evaluation['conflicts']:
            findings.append(AdvisoryFinding(id='coordination:'+conflict['cr_id'], origin='AUTOCAB_CAB',
                code='SCHEDULE_OVERLAP', severity='HIGH', title='Chồng chéo với '+conflict['cr_id'],
                detail='Trùng thời gian và thiết bị/dịch vụ: '+', '.join(conflict['targets']+conflict['services']+conflict.get('shared_dependencies',[])),
                evidence_refs=conflict['evidence_refs']))
        stages.append(StageResult(stage='COORDINATION',status=coordination_evaluation['status'],reasons=coordination_evaluation['reasons']))
        finish("COORDINATION", f"Phát hiện {len(coordination_evaluation['conflicts'])} chồng chéo trong nguồn lịch cung cấp." if request.coordination else coordination_evaluation['reasons'][0], coordination_evaluation['status'])
        start("SUMMARY", "Đang tổng hợp phát hiện và lưu hồ sơ đánh giá.")
        status = "PARTIAL" if any(stage.status in {"NOT_EVALUABLE", "PARTIAL", "FAILED"} for stage in stages) else "COMPLETE"
        summary_evidence = summary_sources(findings, stages, policy_evaluation['clauses'])
        summary = {'status':'DISABLED','items':[],'reasons':['Không yêu cầu LLM.']}
        if 'LLM' in request.stages:
            producer = lambda: summarize(summary_evidence, progress=(lambda message, level: progress.emit('SUMMARY',message,level=level,code='LLM_SUMMARY')) if progress else None)
            summary = progress.cached('SUMMARY', 'llm-summary', producer) if progress else producer()
        summary['phase_coverage'] = phase_coverage
        summary['groups'] = review_groups(findings)
        summary['alert_count'] = sum(f.code not in NOTES for f in findings)
        summary['note_count'] = sum(f.code in NOTES for f in findings)
        summary['stage_coverage'] = [stage.model_dump(mode='json') for stage in stages]
        summary['findings_count'] = len(findings)
        summary['severity_counts'] = dict(Counter(finding.severity for finding in findings))
        summary['missing_inputs'] = [reason for stage in stages for reason in stage.reasons] + (summary.get('reasons',[]) if 'LLM' in request.stages else [])
        summary['scope'] = 'Hỗ trợ BO xem xét trên nguồn hồ sơ và dữ liệu được cung cấp; không phải phê duyệt CAB.'
        # Independent executions may produce different LLM output; never collide
        # with a prior execution's immutable result identity.
        execution_key = progress.job_id if progress else request_hash
        advisory_id = "advisory-" + str(uuid5(NAMESPACE_URL, f"autocab-bo:{execution_key}"))
        content = {
            "advisory_id": advisory_id, "snapshot_id": snapshot.snapshot_id, "source_cr_id": snapshot.source_cr_id,
            "source_revision": snapshot.source_revision, "parse_id": snapshot.parse_id,
            "review_revision": request.review_revision, "status": status,
            "stages": [stage.model_dump(mode="json") for stage in stages],
            "findings": [item.model_dump(mode="json") for item in findings],
            "cab_evaluation": cab_evaluation,
            "impact_evaluation": impact_evaluation,
            "policy_evaluation": policy_evaluation,
            "coordination_evaluation": coordination_evaluation,
            "summary": summary,
            "evaluation_versions": request.evaluation_versions or current_versions(),
        }
        result = AdvisoryResult(**content, created_at=datetime.now(timezone.utc), result_hash=canonical_hash(content))
        finish("SUMMARY", f"Đã tổng hợp {len(findings)} phát hiện; kết quả hỗ trợ BO xem xét.", status)
        return result
