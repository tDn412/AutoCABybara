"""Identify evaluation inputs without storing secrets."""
import hashlib
import os
from pathlib import Path
from app.advisor.llm import load_project_env

ROOT = Path(__file__).resolve().parents[2]
FILES = ('app/advisor/service.py', 'app/advisor/policy.py', 'app/advisor/cab_adapter.py',
         'app/advisor/coordination.py', 'app/advisor/review_analysis.py', 'app/advisor/topology.py', 'app/advisor/llm.py', 'app/mop/linter.py', 'app/advisor/decision_opinion.py', 'app/mop/command_risk.py', 'app/mop/crosscheck.py', 'app/compat/bo_parser.py',
         'app/parsers/package_llm.py', 'app/rules/cab_deterministic_engine.py',
         'data/cab_rules_1703.json')


def current_versions():
    load_project_env()
    digest = hashlib.sha256()
    for name in FILES:
        path = ROOT / name
        digest.update(name.encode())
        digest.update(path.read_bytes() if path.is_file() else b'MISSING')
    policy = ROOT / 'docs' / 'standards' / 'QUY_DINH_CAB_1703_VTNET.md'
    return {'engine':digest.hexdigest(), 'policy':hashlib.sha256(policy.read_bytes()).hexdigest() if policy.is_file() else 'MISSING',
            'llm_model':os.getenv('LLM_MODEL_NAME','').strip(),
            'llm_endpoint':hashlib.sha256(os.getenv('LLM_BASE_URL','https://inference.us-west.modal.direct/v1').strip().encode()).hexdigest()}
