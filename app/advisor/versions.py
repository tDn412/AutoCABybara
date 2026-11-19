"""Identify evaluation inputs without storing secrets.

An advisory is stale when any of these differ from the ones it was computed with:
- ENGINE_VERSION: bumped by hand when a change alters findings, severities, verdicts, prompts or parsing
  (see AGENTS.md section 4.6). Refactors, comments and logging do not bump it, so a hotfix during the pilot does
  not invalidate every review and block "Approve" until a rerun.
- rules / policy: content hashes of the rule data and the CAB policy text (data changes always count).
- llm_model / llm_endpoint: the model that wrote the LLM parts.
The hash of the evaluation code is still recorded on each advisory (`engine_code`) for audit, but not compared.
"""
import hashlib
from pathlib import Path

from app.llm.gateway import settings

ENGINE_VERSION = "2026.10.21.1"

ROOT = Path(__file__).resolve().parents[2]
CODE_FILES = ('app/advisor/service.py', 'app/advisor/policy.py', 'app/advisor/cab_adapter.py',
              'app/advisor/coordination.py', 'app/advisor/review_analysis.py', 'app/advisor/topology.py', 'app/advisor/llm.py',
              'app/mop/linter.py', 'app/advisor/decision_opinion.py', 'app/advisor/criteria.py', 'app/advisor/criteria_eval.py',
              'app/mop/command_risk.py', 'app/mop/crosscheck.py', 'app/compat/bo_parser.py', 'app/compat/bo_canonical.py',
              'app/parsers/package_llm.py', 'app/kb/precedents.py', 'app/kb/context_features.py', 'app/rules/cab_deterministic_engine.py', 'app/capabilities/blast_radius.py',
              'app/advisor/evaluation.py', 'app/capabilities/scenario_review.py', 'app/parsers/manual_package.py', 'app/compat/bo_bundles.py',
              'app/context/cr_context.py', 'app/cr/brief.py')
RULES = ROOT / 'data' / 'cab_rules_1703.json'
POLICY = ROOT / 'docs' / 'standards' / 'QUY_DINH_CAB_1703_VTNET.md'


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else 'MISSING'


def code_fingerprint() -> str:
    """Hash of the evaluation code, for audit records only."""
    digest = hashlib.sha256()
    for name in CODE_FILES:
        path = ROOT / name
        digest.update(name.encode())
        digest.update(path.read_bytes() if path.is_file() else b'MISSING')
    return digest.hexdigest()


def current_versions() -> dict[str, str]:
    llm = settings()
    return {'engine': ENGINE_VERSION, 'rules': _file_hash(RULES), 'policy': _file_hash(POLICY),
            'llm_model': llm.model, 'llm_endpoint': hashlib.sha256(llm.base_url.encode()).hexdigest()}
