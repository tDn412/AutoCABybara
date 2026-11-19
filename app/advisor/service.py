from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from collections import Counter
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from app.advisor.models import AdvisoryCreateRequest, AdvisoryFinding, AdvisoryResult, BOSnapshot, StageResult
from app.mop.linter import MOPLinter
from app.mop.command_risk import assess_steps
from app.mop.crosscheck import analyze as crosscheck
from app.mop.models import MOPBundle, MOPStep, MOPStepType
from app.parsers.package_llm import annotate_package_steps
from app.advisor.cab_adapter import evaluate_confirmed_fields
from app.compat.bo_canonical import source_fields
from app.advisor.topology import analyze_target
from app.capabilities import blast_radius
from app.connectors.dcim import Inventory
from app.advisor.policy import retrieve_policy
from app.advisor.coordination import evaluate_coordination
from app.advisor.llm import summarize
from app.advisor import criteria as criteria_mod
from app.advisor import criteria_eval
from app.connectors import dcim
from app.kb import precedents as kb_precedents
from app.kb.context_features import features as kb_features
from app.kb.schemas import bucket_keys
from app.advisor import decision_opinion
from app.advisor.versions import code_fingerprint, current_versions
from app.advisor.review_analysis import contextualize, review_groups, summary_sources, coverage_by_phase, NOTES
from app.advisor import evaluation as evaluation_mod
from app.capabilities import scenario_review
from app.context import cr_context
from app.llm import gateway
from app.storage.llm_cache import LLMCache
from app.text import msg, term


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
    def __init__(self, folder_resolver=None, criteria_store=None, review_db=None, brief_provider=None) -> None:
        self.linter = MOPLinter()
        # SQLite file of the LLM result cache shared with the "Scenario review" tab (app/storage/llm_cache.py)
        self.review_db = review_db
        # source_cr_id -> CRBrief (5W1H of the GNOC general information, app/cr/brief.py) or None
        self.brief_provider = brief_provider
        # canonical criteria + BO votes; without it findings are not mapped to criteria and nothing is suppressed
        self.criteria_store = criteria_store
        # source_cr_id -> folder with the original Office files (None when only parser output exists); needed by the AI review
        self.folder_resolver = folder_resolver

    def evaluate(self, snapshot: BOSnapshot, request: AdvisoryCreateRequest, request_hash: str, progress=None) -> AdvisoryResult:
        def start(step, message):
            if progress:
                progress.start(step, message)

        def finish(step, message, outcome="COMPLETE"):
            if progress:
                progress.finish(step, message, outcome)

        start("INTAKE", msg("advisor.service.intake_start_message"))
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
                    title=item.get("title", msg("advisor.service.bo_parser_finding_default_title")), detail=item.get("detail", ""),
                    step_uid=next((step.get("uid") for step in script.get("steps", []) if step.get("source") == item.get("source") and step.get("node") == item.get("node")), None),
                    evidence_refs=[item.get("source")] if item.get("source") else [],
                ))

        findings = contextualize(findings, scripts)
        if "DOCS" in request.stages:
            stages.append(self._documents(snapshot, findings))
        count = sum(len(script.get("steps", [])) for script in scripts)
        finish("INTAKE", msg("advisor.service.intake_finish_message", scripts_count=len(scripts), steps_count=count))
        # Impact on the DCIM inventory when the BO entered no topology; computed first because its inventory
        # facts (redundancy pairs, region counts) also feed the QD 1703 rules.
        inventory = Inventory(request.inventory) if request.inventory and request.topology is None else None
        coordination_topology = request.topology or (inventory.offline_topology() if inventory else None)
        coordination_evaluation = evaluate_coordination(snapshot.source_cr_id, request.coordination, coordination_topology)
        blast = blast_radius.analyze(snapshot.source_cr_id, scripts, inventory, coordination_evaluation) if inventory else {}
        # facts copied from GNOC/MOP/DCIM feed the rules directly; a reviewer's confirmation overrides them
        rule_fields = {**source_fields(snapshot.model_dump(mode="json")), **blast.get('rule_fields', {}), **request.confirmed_fields}
        start("POLICY", msg("advisor.service.policy_start_message"))
        policy_evaluation = retrieve_policy(snapshot, rule_fields)
        finish("POLICY", msg("advisor.service.policy_finish_message", clauses_count=len(policy_evaluation['clauses'])), policy_evaluation['status'])
        stages.append(StageResult(stage="POLICY", status=policy_evaluation['status'],
                                  evaluated_units=len(policy_evaluation['clauses']), eligible_units=len(policy_evaluation['clauses']),
                                  reasons=policy_evaluation['reasons']))

        start("CAB_RULES", msg("advisor.service.cab_rules_start_message"))
        if "CAB_RULES" in request.stages:
            cab_evaluation = evaluate_confirmed_fields(rule_fields)
            groups = cab_evaluation['groups']
            evaluated = sum(g['status'] != 'NOT_EVALUABLE' for g in groups)
            reasons = [g['group'] + ': ' + '; '.join(g['questions']) for g in groups if g['questions']]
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
        finish("CAB_RULES", msg("advisor.service.cab_rules_finish_message", evaluated=cab_stage.evaluated_units, eligible=cab_stage.eligible_units), cab_outcome)
        start("MOP", msg("advisor.service.mop_start_message"))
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
            for script in scripts:
                for risk in assess_steps(script.get("steps", [])):
                    findings.append(AdvisoryFinding(
                        id=f"risk:{script['artifact_uid']}:{risk.code}:{risk.step_uid}", origin="AUTOCAB_LINT",
                        code=risk.code, severity=risk.severity, title=risk.title, detail=risk.detail,
                        step_uid=risk.step_uid, evidence_refs=[risk.step_uid] if risk.step_uid else [script["artifact_uid"]],
                    ))
            for script in scripts:
                for item in crosscheck(script.get("steps", []), script.get("nodes", []), snapshot.parsed.get("tests"), snapshot.parsed.get("guides")):
                    findings.append(AdvisoryFinding(
                        id=f"xchk:{script['artifact_uid']}:{item.code}:{item.step_uid or hashlib.sha256(item.title.encode()).hexdigest()[:10]}",
                        origin="AUTOCAB_LINT", code=item.code, severity=item.severity, title=item.title, detail=item.detail,
                        step_uid=item.step_uid, evidence_refs=list(item.refs) or [script["artifact_uid"]],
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
                progress.emit("MOP", msg("advisor.service.mop_llm_request_message", commands_count=len(commands)), code="LLM_REQUEST")
            if progress:
                llm = annotate_package_steps(commands,
                    progress=lambda message, level: progress.emit("MOP", message, level=level, code="LLM_PROGRESS"),
                    cache=lambda key, producer: progress.cached("MOP", key, producer))
            else:
                llm = annotate_package_steps(commands)
            if progress:
                progress.emit("MOP", msg("advisor.service.mop_llm_result_message", annotated=llm.annotated_steps, total=llm.total_steps), code="LLM_RESULT", evaluated=llm.annotated_steps, total=llm.total_steps)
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
                    detail=msg("advisor.service.llm_step_annotation_detail", action_kind=annotation.action_kind,
                               phase=annotation.phase_suggestion or 'UNKNOWN', confidence=annotation.confidence,
                               evidence_quote=annotation.evidence_quote),
                    step_uid=annotation.source_ref,
                    evidence_refs=[annotation.source_ref] + ([sources[annotation.source_ref]] if sources.get(annotation.source_ref) else []),
                ))
        mop_stages = [item for item in stages if item.stage in {"LINT", "LLM"}]
        mop_outcome = "PARTIAL" if any(item.status in {"PARTIAL", "NOT_EVALUABLE", "FAILED"} for item in mop_stages) else "COMPLETE"
        if mop_outcome == "COMPLETE" and any(f.origin == "AUTOCAB_LINT" and f.severity in {"HIGH", "CRITICAL", "ERROR"} for f in findings):
            mop_outcome = "VIOLATIONS"
        finish("MOP", msg("advisor.service.mop_finish_message"), mop_outcome)
        start("IMPACT", msg("advisor.service.impact_start_message"))
        if "IMPACT" in request.stages:
            if request.topology is None and blast:
                impact_evaluation = [{'step_uid': (row['step_uids'] or [None])[0], 'node': row['node'], 'asset_id': row['asset_id'],
                                      'resolution': row['resolution'], 'effect': row['effect'], 'effect_basis': row['effect_basis'],
                                      'redundancy': row['redundancy'], 'change_steps': row['change_steps'],
                                      'status': 'ASSESSED_OFFLINE' if row['asset_id'] else 'UNKNOWN'}
                                     for row in blast['nodes'] if row['change_steps']]
                summary_ = blast['summary']
                resolved = sum(item['status'] == 'ASSESSED_OFFLINE' for item in impact_evaluation)
                reasons = ([msg("advisor.service.impact_not_found_reason", count=summary_['not_found'])] if summary_['not_found'] else []) + \
                          ([msg("advisor.service.impact_unverified_links_reason", count=len(blast['unverified_links']))] if blast['unverified_links'] else []) + \
                          [msg("advisor.service.impact_inferred_reason_prefix", source=blast['source'])
                           + ('.' if blast['coverage_complete'] else msg("advisor.service.impact_coverage_incomplete_suffix"))]
                stages.append(StageResult(stage='IMPACT', status='PARTIAL' if reasons[:-1] or not blast['coverage_complete'] else 'COMPLETE',
                                          evaluated_units=resolved, eligible_units=len(impact_evaluation), reasons=reasons))
                for warning in blast['warnings']:
                    if warning['code'] == 'SCHEDULE_CONFLICT':
                        continue  # reported by the coordination stage below
                    findings.append(AdvisoryFinding(id=f"impact:{warning['code']}:{canonical_hash(warning['refs'])[:10]}", origin='AUTOCAB_CAB',
                        code='IMPACT_' + warning['code'], severity='WARNING' if warning['severity'] == 'HIGH' else 'INFO',
                        title=msg("advisor.service.impact_warning_title_prefix") + warning['message'].split(';')[0][:120], detail=warning['message'],
                        evidence_refs=[f'DCIM:{ref}' for ref in warning['refs'][:10]]))
            elif request.topology is None:
                stages.append(StageResult(stage='IMPACT', status='NOT_EVALUABLE', reasons=[msg("advisor.service.impact_no_inventory_reason")]))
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
                    reasons=([] if completed == len(impact_evaluation) and completed else [msg("advisor.service.impact_mapping_unconfirmed_reason")]) + ([] if request.topology.coverage_complete else [msg("advisor.service.impact_topology_incomplete_reason")])))

        impact_stage = next((item for item in stages if item.stage == "IMPACT"), None)
        finish("IMPACT", ("; ".join(impact_stage.reasons) or msg("advisor.service.impact_default_finish_message")) if impact_stage else msg("advisor.service.impact_disabled_message"), impact_stage.status if impact_stage else "DISABLED")
        start("COORDINATION", msg("advisor.service.coordination_start_message"))
        for conflict in coordination_evaluation['conflicts']:
            findings.append(AdvisoryFinding(id='coordination:'+conflict['cr_id'], origin='AUTOCAB_CAB',
                code='SCHEDULE_OVERLAP', severity='HIGH', title=msg("advisor.service.coordination_overlap_title_prefix")+conflict['cr_id'],
                detail=msg("advisor.service.coordination_overlap_detail_prefix")+', '.join((inventory.asset(x).get('name', x) if inventory else x) for x in conflict['targets']+conflict['services']+conflict.get('shared_dependencies',[])),
                evidence_refs=conflict['evidence_refs']))
        stages.append(StageResult(stage='COORDINATION',status=coordination_evaluation['status'],reasons=coordination_evaluation['reasons']))
        finish("COORDINATION", msg("advisor.service.coordination_finish_message", count=len(coordination_evaluation['conflicts'])) if request.coordination else coordination_evaluation['reasons'][0], coordination_evaluation['status'])
        ai_review = {}
        if "UNIT_REVIEW" in request.stages:
            start("AI_REVIEW", msg("advisor.service.unit_review_start_message"))
            stages.append(self._unit_review(snapshot, findings, request, progress))
        if "AI_REVIEW" in request.stages:
            ai_review = self._ai_review(snapshot, findings, stages, progress, start, finish)
        start("SUMMARY", msg("advisor.service.summary_start_message"))
        status = "PARTIAL" if any(stage.status in {"NOT_EVALUABLE", "PARTIAL", "FAILED"} for stage in stages) else "COMPLETE"
        summary_evidence = summary_sources(findings, stages, policy_evaluation['clauses'])
        summary = {'status':'DISABLED','items':[],'reasons':[msg("advisor.service.summary_llm_not_requested_reason")]}
        llm_summary = bool({'LLM', 'AI_REVIEW'} & set(request.stages))
        if llm_summary:
            producer = lambda: summarize(summary_evidence, progress=(lambda message, level: progress.emit('SUMMARY',message,level=level,code='LLM_SUMMARY')) if progress else None)
            summary = progress.cached('SUMMARY', 'llm-summary', producer) if progress else producer()
        summary['phase_coverage'] = phase_coverage
        summary['groups'] = review_groups(findings)
        summary['alert_count'] = sum(f.code not in NOTES for f in findings)
        summary['note_count'] = sum(f.code in NOTES for f in findings)
        summary['stage_coverage'] = [stage.model_dump(mode='json') for stage in stages]
        summary['findings_count'] = len(findings)
        summary['severity_counts'] = dict(Counter(finding.severity for finding in findings))
        summary['missing_inputs'] = [reason for stage in stages for reason in stage.reasons] + (summary.get('reasons',[]) if llm_summary else [])
        summary['scope'] = msg("advisor.service.summary_scope_note")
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
            "blast_radius": blast,
            "summary": summary,
            "ai_review": ai_review,
            "evaluation": evaluation_mod.build([f.model_dump(mode="json") for f in findings], [s.model_dump(mode="json") for s in stages],
                                               cab_evaluation, blast, coordination_evaluation, scripts, inventory),
            "evaluation_versions": request.evaluation_versions or current_versions(),
            "engine_code": code_fingerprint(),
        }
        result = AdvisoryResult(**content, created_at=datetime.now(timezone.utc), result_hash=canonical_hash(content))
        finish("SUMMARY", msg("advisor.service.summary_finish_message", count=len(findings)), status)
        return result


    def _documents(self, snapshot, findings) -> StageResult:
        """Docs: checks across the files of the CR folder, the 5W1H brief against the MOP, and the Check Before log
        comparison when one was run for this revision."""
        package = snapshot.parsed.get("package_findings", [])
        for item in package:
            findings.append(AdvisoryFinding(
                id=f"docs:{item.get('code')}:{canonical_hash([item.get('source'), item.get('detail')])[:12]}", origin="AUTOCAB_DOCS",
                code=str(item.get("code", "PACKAGE")), severity=str(item.get("severity", "MEDIUM")), title=str(item.get("title", "")),
                detail=str(item.get("detail", "")), evidence_refs=[item["source"]] if item.get("source") else []))
        reasons, units = [], len(package)
        brief = None
        if self.brief_provider:
            try:
                brief = self.brief_provider(snapshot.source_cr_id)
            except Exception as error:  # noqa: BLE001 - the brief is one input among several
                reasons.append(msg("advisor.service.brief_read_failed_reason", error_type=type(error).__name__))
        if brief is not None and brief.status != "NOT_AVAILABLE":
            units += 1
            for warning in brief.warnings:
                findings.append(AdvisoryFinding(
                    id=f"docs:BRIEF_{warning.code}:{canonical_hash([warning.section, warning.message])[:12]}", origin="AUTOCAB_DOCS",
                    code="BRIEF_" + warning.code, severity="INFO" if warning.code == "MISSING_SECTION" else "MEDIUM",
                    title=warning.message, detail="; ".join(warning.evidence) or warning.message,
                    evidence_refs=[f"{term('advisor.service.gnoc_brief_ref_prefix')}{warning.section}"]))
        elif self.brief_provider:
            reasons.append(msg("advisor.service.no_gnoc_brief_reason"))
        from app.advisor.check_before_eval import get_cached_evaluation
        checked = get_cached_evaluation(snapshot.source_cr_id, snapshot.source_revision)
        if checked is None:
            reasons.append(msg("advisor.service.no_check_before_result_reason"))
        else:
            units += 1
            for item in checked.items:
                if item.verdict == "FAIL":
                    findings.append(AdvisoryFinding(
                        id=f"checkbefore:{item.step_id}", origin="AUTOCAB_AI" if item.evaluated_by == "LLM_ADVISOR" else "AUTOCAB_LINT",
                        code="CHECK_BEFORE_FAIL", severity="WARNING", title=msg("advisor.service.check_before_fail_title", node=item.node),
                        detail=(item.reason or "") + (f" | {item.evidence_quote}" if item.evidence_quote else ""),
                        evidence_refs=[item.source] if item.source else []))
        return StageResult(stage="DOCS", status="COMPLETE" if not reasons else "PARTIAL", evaluated_units=units, eligible_units=units, reasons=reasons)

    def _unit_review(self, snapshot, findings, request, progress) -> StageResult:
        """LLM review of each MOP task (capabilities/scenario_review), sharing its cache with the tab. Never blocking."""
        def log(level, code, message, data=None):
            if progress:
                progress.emit("AI_REVIEW", message, level=level, code=code, data=data)
        if self.review_db is None or not gateway.settings().configured:
            reason = msg("advisor.service.unit_review_skipped_reason")
            log("WARN", "UNIT_REVIEW_SKIPPED", reason)
            return StageResult(stage="UNIT_REVIEW", status="NOT_EVALUABLE", reasons=[reason])
        ctx = cr_context.from_snapshot(snapshot.model_dump(mode="json"))
        inventory = Inventory(request.inventory) if request.inventory else dcim.inventory()
        cache = LLMCache(self.review_db, scenario_review.KIND, scenario_review.PROMPT_VERSION)
        units = [u for u in scenario_review.review_now(ctx, inventory, cache, log) if u["kind"] in ("TASK", "NODE_GROUP")]
        done, failed = 0, []
        for unit in units:
            llm = unit.get("llm") or {}
            if llm.get("status") != "COMPLETE":
                failed.append(f"{unit['name']}: {llm.get('reason') or llm.get('status') or msg('advisor.service.unit_no_result_fallback')}")
                continue
            done += 1
            for issue in llm.get("issues", []):
                node = issue.get("node") or ""
                findings.append(AdvisoryFinding(
                    id="unit:" + canonical_hash([unit["id"], issue.get("ref"), issue.get("problem")])[:16], origin="AUTOCAB_AI",
                    code="UNIT-" + issue["type"], severity="WARNING" if issue.get("severity") in ("HIGH", "MEDIUM") else "INFO",
                    title=(f"{node}: " if node else "") + str(issue.get("problem", ""))[:160],
                    detail=msg("advisor.service.unit_review_detail_prefix", name=unit['name']) + str(issue.get("problem", ""))
                           + (msg("advisor.service.unit_review_suggestion_suffix", suggestion=issue['suggestion']) if issue.get("suggestion") else ""),
                    evidence_refs=[issue["source"]] if issue.get("source") else []))
        log("INFO", "UNIT_REVIEW_DONE", msg("advisor.service.unit_review_done_log", done=done, total=len(units)))
        status = "COMPLETE" if done == len(units) else "PARTIAL" if done else "FAILED"
        return StageResult(stage="UNIT_REVIEW", status=status if units else "COMPLETE", evaluated_units=done, eligible_units=len(units), reasons=failed[:5])

    def _precedents(self, snapshot, store) -> dict:
        """Prior BO decisions for each criterion on CRs of the same kind (by context features); empty when none exist yet."""
        try:
            parsed = snapshot.parsed
            ctx = {"gnoc": parsed.get("gnoc") or {}, "mops": parsed.get("scripts", []),
                   "nodes": [n for script in parsed.get("scripts", []) for n in script.get("nodes", [])]}
            keys = bucket_keys(kb_features(ctx, dcim.inventory()))
            return kb_precedents.for_criteria(store.path, [c["id"] for c in store.list()], keys, exclude_cr=snapshot.source_cr_id)
        except Exception:  # noqa: BLE001 - precedents are an extra hint only; grade as usual on failure
            return {}

    def _ai_review(self, snapshot, findings, stages, progress, start, finish) -> dict:
        """Code-verified facts + LLM questions, every step written to the run log; LLM findings can never block."""
        start("AI_REVIEW", msg("advisor.service.ai_review_start_message"))
        folder = self.folder_resolver(snapshot.source_cr_id) if self.folder_resolver else None
        if folder is None:
            reason = msg("advisor.service.ai_review_no_folder_reason")
            stages.append(StageResult(stage="AI_REVIEW", status="NOT_EVALUABLE", reasons=[reason]))
            finish("AI_REVIEW", reason, "NOT_EVALUABLE")
            return {"status": "NOT_EVALUABLE", "reasons": [reason]}

        def log(level, code, message, data=None):
            if progress:
                progress.emit("AI_REVIEW", message, level=level, code=code, data=data)

        def produce():
            # measured on the mutation benchmark (scripts/benchmark_layers.py): the CR-wide questions add what no other
            # step finds (title/intent vs commands, tests); node order and pairs are covered by code and the per-task review
            return decision_opinion.ask_preset(folder, "structured", log=log, perspectives=["intent", "tests"])
        result = progress.cached("AI_REVIEW", "ai-review", produce) if progress else produce()
        if result.get("status") != "COMPLETE":
            reasons = result.get("reasons") or [msg("advisor.service.ai_review_no_valid_opinion_reason")]
            stages.append(StageResult(stage="AI_REVIEW", status="FAILED", reasons=reasons))
            finish("AI_REVIEW", msg("advisor.service.ai_review_incomplete_prefix") + "; ".join(reasons), "FAILED")
            return {"status": result.get("status", "FAILED"), "reasons": reasons}
        opinion = result["opinion"]
        issues = opinion["issues"]
        cr_id = snapshot.source_cr_id
        store = self.criteria_store
        llm_issues = [i for i in issues if i["source"].startswith("llm")]
        criterion_of: dict[int, str] = {}
        suppressed = 0
        if store is not None:
            def chat(system, user):
                import httpx
                with httpx.Client(timeout=httpx.Timeout(150, connect=10)) as client:
                    return decision_opinion._chat(client, system, [{"role": "user", "content": user}], 3500)[0]
            ids = criteria_mod.canonicalize([{"title": i["title"], "detail": i["detail"], "category": i["category"]} for i in llm_issues], store, chat=chat, log=log)
            criterion_of = {id(item): cid for item, cid in zip(llm_issues, ids)}
            distinct = len(set(ids))
            log("INFO", "AI_CRITERIA", msg("advisor.service.ai_criteria_canon_log", count=len(llm_issues), distinct=distinct), {"criteria": sorted(set(ids))})
        by_criterion: dict[str, dict] = {}

        def note(cid, finding_id, title, evidence, source):
            row = by_criterion.setdefault(cid, {"criterion_id": cid, "instances": []})
            row["instances"].append({"finding_id": finding_id, "title": title, "evidence": evidence, "source": source})

        # deterministic, non-blocking findings can also be voted on; a settled "not applicable" lowers them to information
        if store is not None:
            for f in findings:
                cid = criteria_mod.CODE_TO_CRITERION.get(f.code)
                if cid and f.severity == "WARNING" and f.origin != "AUTOCAB_AI":
                    f.criterion_id = cid
                    state = store.status(cid)["state"]
                    if state == "NOT_APPLICABLE" and not criteria_mod.audit_surfaces(cid, cr_id):
                        f.severity = "INFO"
                        f.detail = msg("advisor.service.criterion_not_applicable_prefix") + f.detail
                    note(cid, f.id, f.title, f.refs[0] if getattr(f, "refs", None) else (f.evidence_refs[0] if f.evidence_refs else ""), "rule")
        for item in llm_issues:
            confirmed = item.get("confirmed", True)
            cid = criterion_of.get(id(item))
            severity = "WARNING" if confirmed else "INFO"
            detail = item["detail"] + (" | " + " \u2192 ".join(item.get("trail", [])) if item.get("trail") else "")
            if cid and store is not None:
                state = store.status(cid)["state"]
                if state == "NOT_APPLICABLE" and not criteria_mod.audit_surfaces(cid, cr_id):
                    suppressed += 1
                    log("INFO", "AI_SUPPRESSED", msg("advisor.service.ai_suppressed_log", title=item['title'][:90]), {"criterion_id": cid})
                    continue
                if state == "REQUIRED":
                    severity, detail = "WARNING", msg("advisor.service.criterion_required_prefix") + detail
                elif state == "CONTEXTUAL":
                    severity, detail = "INFO", msg("advisor.service.criterion_contextual_prefix") + detail
            fid = "ai:" + canonical_hash([item["title"], item["evidence"]])[:16]
            findings.append(AdvisoryFinding(id=fid, origin="AUTOCAB_AI", code="AI-" + item["category"], severity=severity, title=item["title"],
                                            detail=detail, evidence_refs=[item["evidence"]], criterion_id=cid))
            if cid:
                note(cid, fid, item["title"], item["evidence"], "llm")
        criteria_rows = []
        for cid, row in by_criterion.items():
            meta = store.get(cid) if store is not None else None
            if meta:
                criteria_rows.append({**row, "statement": meta["statement"], "category": meta["category"]})
        scoreboard: list[dict] = []
        if store is not None:
            def grade():
                return criteria_eval.evaluate(folder, store.list(), log=log, precedents=self._precedents(snapshot, store))
            try:
                scoreboard = progress.cached("AI_REVIEW", "ai-criteria-eval", grade) if progress else grade()
            except Exception as error:  # noqa: BLE001 - grading is best effort; the findings above are still valid
                log("WARN", "AI_CRITERIA_FAILED", msg("advisor.service.ai_criteria_grading_failed_log", error_type=type(error).__name__), None)
        llm_confirmed = sum(1 for i in llm_issues if i.get("confirmed", True))
        hints = sum(1 for i in llm_issues if not i.get("confirmed", True))
        asked, failed = result.get("question_calls", result.get("calls", 0)), result.get("failed_calls", 0)
        # every question failing (gateway down) is not a review that found nothing
        ai_status = "FAILED" if asked and failed >= asked else "PARTIAL" if failed else "COMPLETE"
        ai_reasons = [msg("advisor.service.ai_review_call_failures_reason", failed=failed, asked=asked)] if failed else []
        stages.append(StageResult(stage="AI_REVIEW", status=ai_status, evaluated_units=asked - failed, eligible_units=asked, reasons=ai_reasons))
        finish("AI_REVIEW", msg("advisor.service.ai_review_finish_message", rule_issues=result.get('rule_issues', 0), llm_confirmed=llm_confirmed, hints=hints)
               + (" " + ai_reasons[0] if ai_reasons else ""), ai_status)
        return {"status": "COMPLETE", "preset": result.get("preset"), "model": result.get("model"), "decision_hint": opinion["decision"],
                "reason_codes": opinion["reason_codes"], "summary": opinion["summary"], "uncertainties": opinion["uncertainties"],
                "counts": {"rule": result.get("rule_issues", 0), "llm_confirmed": llm_confirmed, "hints": hints,
                           "dropped_contradicted": result.get("dropped_contradicted", 0), "dropped_unconfirmed": result.get("dropped_unconfirmed", 0),
                           "dropped_refuted": result.get("dropped_refuted", 0), "dropped_unverified": opinion["dropped_unverified_issues"]},
                "tokens": result.get("tokens", 0), "calls": result.get("calls", 0), "issues": issues, "criteria": criteria_rows, "scoreboard": scoreboard, "suppressed_by_criteria": suppressed,
                "dropped": [{"title": c["title"], "votes": c["votes"], "verdicts": c["verdicts"], "contradicted": c["contradicted"]}
                            for c in result.get("candidates", []) if c.get("contradicted") or (c.get("verdicts") and c["verdicts"].count("FALSE") * 2 > len(c["verdicts"]))][:30]}
