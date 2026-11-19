#!/usr/bin/env python3
"""Golden comparison set for `advisory.evaluation` (GĐ0 of docs/KE_HOACH_REFACTOR_AIOPS.md).

Same 29 CRs the two existing benchmark scripts use:
  - 13 real CRs, the CR_NORMAL_IP_* set scripts/measure_pipeline.py drives through the HTTP job API.
    Located here by reading cr_records in data/autocab.db (read-only) for their on-disk folder.
  - 16 seeded-fault CRs, CR_BM_M01..M16 under data/benchmarks/cases, the mutation set
    scripts/benchmark_layers.py scores (CR_BM_BASE is the clean baseline, not one of the 16).

For each CR this runs the real evaluation pipeline (app.advisor.service.AdvisorService.evaluate, the
same function every other entry point — the HTTP job endpoint, benchmark_layers.py, test_cab_sample_cases.py
— calls) directly in-process, in a throwaway CRRepository/ArtifactStore built from the CR's folder. No
server, no job queue, no thread pool.

LLM is off: AdvisoryCreateRequest.stages omits UNIT_REVIEW, AI_REVIEW and LLM. This is the only lever that
exists for this in the current code — gateway.settings().configured (LLM_MODEL_NAME/LLM_API_KEY unset) only
makes the UNIT_REVIEW stage self-skip; the AI_REVIEW stage's app.advisor.decision_opinion.ask_structured()
does not check `configured` before calling httpx, so leaving AI_REVIEW in `stages` would still try a real
request to the LLM gateway base URL even with no API key. Dropping both stages from the request is therefore
the only way to guarantee zero network calls; see the "LLM off-switch" note in the final report this script's
caller writes.

Everything else that feeds `advisory.evaluation` (DOCS, LINT, CAB_RULES, IMPACT + the always-on POLICY and
COORDINATION stages) is deterministic code over static inputs: the CR's own files, data/cab_rules_1703.json,
the DCIM/NIMS and GNOC mock fixtures (app/connectors/dcim.py, app/compat/gnoc_source.py), and the Check Before
comparison cache. Inputs that would otherwise depend on the machine are pinned while a CR is evaluated (see
_pinned_inputs): AUTOCAB_DCIM_SOURCE / AUTOCAB_GNOC_SOURCE forced to "mock", the in-process DCIM live state
(app/connectors/dcim_live.py) emptied, and the Check Before cache read from the frozen copy
tests/golden/check_before_cache.json instead of the developer's data/check_before_cache.db (which changes
whenever someone runs Check Before, and which get_cached_evaluation would otherwise open read-write). The
frozen copy is created once from data/check_before_cache.db (read-only) by --write when it is missing.
No network calls.

Usage:
  .venv/bin/python scripts/golden_evaluation.py --write   # (re)generate tests/golden/evaluation/*.json
  .venv/bin/python scripts/golden_evaluation.py --check   # compare against the stored golden files

Exit code on --check: 0 when every CR's evaluation matches the stored golden file, 1 otherwise (diffs printed
per CR). --write always exits 0 and reports how many CRs it wrote.

A second, independent golden set (--write-prompts / --check-prompts) covers what the above cannot: with
UNIT_REVIEW/AI_REVIEW dropped from `stages`, no LLM prompt is ever built, so a change to a prompt template,
to what evidence gets interpolated into one, or to which stage calls the LLM would move nothing the first
golden set checks. --write-prompts/--check-prompts run the *full* production stage list (PROMPT_STAGES) on
PROMPT_CRS with every LLM call faked (see PromptRecorder/_llm_faked) and record the exact system/user text
each call would have sent, instead of the response. See their docstrings for exactly what is and is not
covered.
"""
from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
import socket
import sqlite3
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.advisor import check_before_eval  # noqa: E402
from app.advisor import decision_opinion  # noqa: E402
from app.advisor import llm as advisor_llm  # noqa: E402
from app.advisor.criteria import CriteriaStore  # noqa: E402
from app.advisor.models import AdvisoryCreateRequest, BOSnapshot  # noqa: E402
from app.advisor.service import AdvisorService, canonical_hash  # noqa: E402
from app.advisor.versions import ENGINE_VERSION  # noqa: E402
from app.api.cab_brief import brief_for  # noqa: E402
from app.connectors import dcim, dcim_live, schedule  # noqa: E402
from app.cr import detail as cr_detail  # noqa: E402
from app.cr.repository import CRRepository  # noqa: E402
from app.cr.sources import upsert_folder_cr  # noqa: E402
from app.llm import gateway  # noqa: E402
from app.parsers import package_llm  # noqa: E402
from app.storage.artifact_store import ArtifactStore  # noqa: E402

GOLDEN_DIR = ROOT / "tests" / "golden" / "evaluation"
MANIFEST = GOLDEN_DIR / "manifest.json"
# Frozen Check Before comparison results ("<cr_id>@<source_revision>" -> CheckBeforeEvaluationResponse JSON) for the
# tracked CRs; kept outside GOLDEN_DIR so it is not mistaken for a per-CR golden file.
CHECK_BEFORE_FIXTURE = GOLDEN_DIR.parent / "check_before_cache.json"
LIVE_CHECK_BEFORE_DB = ROOT / "data" / "check_before_cache.db"

REAL_DB = ROOT / "data" / "autocab.db"
REAL_PREFIX = "CR_NORMAL_IP_"
MUTATION_DIR = ROOT / "data" / "benchmarks" / "cases"
MUTATION_PREFIX = "CR_BM_M"

# UNIT_REVIEW and AI_REVIEW (and the unused-by-default LLM phase-labelling stage) are the only stages that can
# call the LLM gateway; leaving them out is how this script turns AI off (see module docstring).
STAGES = ["DOCS", "LINT", "CAB_RULES", "IMPACT"]

# Full production stage list (app/api/cab_jobs.py's enqueue_autocab_job): only the prompt-golden mode below
# uses this -- it fakes the LLM instead of omitting the stages that call it, so it can see the prompts.
PROMPT_STAGES = ["DOCS", "LINT", "CAB_RULES", "IMPACT", "UNIT_REVIEW", "AI_REVIEW"]
PROMPT_DIR = ROOT / "tests" / "golden" / "prompts"
PROMPT_MANIFEST = PROMPT_DIR / "manifest.json"
# 2 real CRs + 1 seeded-fault CR, picked for rich MOP content (10-15 review units each -- see the `units:`
# counts a reviewer can reproduce with app.capabilities.scenario_review.review()) so every prompt-sending
# path actually fires at least once: UNIT_REVIEW's per-task review, AI_REVIEW's "intent"/"tests" perspectives,
# criteria canonicalisation (needs at least one LLM-sourced issue) and criteria_eval's LLM grading pass (needs
# at least one catalog criterion code cannot decide). Deliberately not CR_NORMAL_IP_20025531861 (8,802 steps,
# 7 MOPs, the largest CR in the set): same code paths, just a much bigger and slower prompt for no extra
# coverage.
PROMPT_CRS = ["CR_NORMAL_IP_20025603307", "CR_NORMAL_IP_20025647395", "CR_BM_M11"]


class MissingSource(RuntimeError):
    """A CR this script needs is not on disk; the caller must not fabricate one."""


def real_crs() -> dict[str, Path]:
    """cr_id -> source folder for every CR_NORMAL_IP_* record in data/autocab.db (read-only query)."""
    if not REAL_DB.is_file():
        raise MissingSource(f"data/autocab.db not found at {REAL_DB}")
    con = sqlite3.connect(f"file:{REAL_DB}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT cr_id, path FROM cr_records WHERE cr_id LIKE ? AND origin = 'LOCAL_FOLDER' ORDER BY cr_id",
            (REAL_PREFIX + "%",),
        ).fetchall()
    finally:
        con.close()
    out: dict[str, Path] = {}
    missing = []
    for cr_id, path in rows:
        folder = Path(path) if path else None
        if folder and folder.is_dir():
            out[cr_id] = folder
        else:
            missing.append((cr_id, path))
    if missing:
        raise MissingSource("CR folder(s) registered in autocab.db but not on disk: "
                            + ", ".join(f"{cr_id} -> {path}" for cr_id, path in missing))
    return out


def mutation_crs() -> dict[str, Path]:
    """cr_id -> folder for the 16 seeded-fault cases (CR_BM_M01..M16) scripts/benchmark_layers.py scores."""
    truth = MUTATION_DIR / "truth.json"
    if not truth.is_file():
        raise MissingSource(f"data/benchmarks/cases/truth.json not found at {truth}")
    cases = json.loads(truth.read_text(encoding="utf-8"))
    out: dict[str, Path] = {}
    missing = []
    for case in sorted(cases):
        if not case.startswith(MUTATION_PREFIX):
            continue  # CR_BM_BASE is the clean baseline, not one of the 16 seeded-fault cases
        folder = MUTATION_DIR / case
        if folder.is_dir():
            out[case] = folder
        else:
            missing.append(case)
    if missing:
        raise MissingSource("mutation case folder(s) listed in truth.json but not on disk: " + ", ".join(missing))
    return out


def all_crs() -> dict[str, Path]:
    crs = {}
    crs.update(real_crs())
    crs.update(mutation_crs())
    return crs


def freeze_check_before(cr_ids) -> None:
    """Copy the tracked CRs' rows of data/check_before_cache.db (opened read-only) to CHECK_BEFORE_FIXTURE."""
    rows = []
    if LIVE_CHECK_BEFORE_DB.is_file():
        con = sqlite3.connect(f"file:{LIVE_CHECK_BEFORE_DB}?mode=ro", uri=True)
        try:
            rows = con.execute("SELECT cr_id, source_revision, payload FROM check_before_eval_cache "
                               "ORDER BY cr_id, source_revision").fetchall()
        except sqlite3.OperationalError:
            rows = []
        finally:
            con.close()
    wanted = set(cr_ids)
    frozen = {f"{cr_id}@{revision}": json.loads(payload) for cr_id, revision, payload in rows if cr_id in wanted}
    CHECK_BEFORE_FIXTURE.write_text(dump(frozen), encoding="utf-8")


def _frozen_check_before():
    frozen = json.loads(CHECK_BEFORE_FIXTURE.read_text(encoding="utf-8")) if CHECK_BEFORE_FIXTURE.is_file() else {}

    def lookup(cr_id: str, source_revision: str):
        payload = frozen.get(f"{cr_id}@{source_revision or ''}")
        return check_before_eval.CheckBeforeEvaluationResponse.model_validate(payload) if payload else None
    return lookup


@contextmanager
def _pinned_inputs():
    """Pin every machine-dependent input of the evaluation for the duration of one CR (restored afterwards, so the
    pytest wrapper does not leak state into other tests)."""
    saved_env = {name: os.environ.get(name) for name in ("AUTOCAB_DCIM_SOURCE", "AUTOCAB_GNOC_SOURCE")}
    saved_lookup = check_before_eval.get_cached_evaluation
    saved_live = dcim_live._state
    try:
        for name in saved_env:
            os.environ[name] = "mock"
        # app.advisor.service imports get_cached_evaluation inside _documents(), so patching the module attribute works
        check_before_eval.get_cached_evaluation = _frozen_check_before()
        dcim_live._state = {"version": 0, "down": {}, "added": [], "events": []}
        yield
    finally:
        dcim_live._state = saved_live
        check_before_eval.get_cached_evaluation = saved_lookup
        for name, value in saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def evaluate_cr(cr_id: str, folder: Path, work: Path) -> tuple[dict, str]:
    """(advisory.evaluation, parse_id) for one CR. parse_id is the snapshot's digest of
    {source_revision, parsed} (app/compat/bo_canonical.py build_snapshot, ~line 61) -- tracked separately
    from `evaluation` because it is not itself a key inside `evaluation` (AdvisoryResult carries it
    alongside `evaluation`, see the `content` dict in app/advisor/service.py's evaluate()). Any change to
    what the parser extracts (not just to the deterministic stages' findings) changes this digest even when
    `evaluation` happens not to move, so comparing it catches a parser-only regression the evaluation diff
    would miss.
    """
    with _pinned_inputs():
        return _evaluate_cr(cr_id, folder, work)


def _evaluate_cr(cr_id: str, folder: Path, work: Path) -> tuple[dict, str]:
    """Run the real evaluation pipeline on one CR's folder, in a throwaway repo/artifact store.

    Mirrors the non-AI stages of the real job request built in app/api/cab_jobs.py's enqueue_autocab_job,
    and the exact code path app/advisor/service.py and scripts/benchmark_layers.py's context() use to read
    a CR off disk — upsert_folder_cr + cr_detail.Locator — so this reuses the evaluation logic rather than
    re-implementing it.
    """
    repo = CRRepository(work / "cr.db")
    artifacts = ArtifactStore(work / "artifacts")
    upsert_folder_cr(cr_id, folder, repo, artifacts)
    locator = cr_detail.Locator(lambda _id: folder, lambda: [], lambda: work)
    _source, snapshot_row, review = cr_detail.current_state(cr_id, repo, locator)
    snapshot = BOSnapshot.model_validate(snapshot_row)
    request = AdvisoryCreateRequest(
        snapshot_id=snapshot.snapshot_id, expected_source_revision=snapshot.source_revision,
        review_revision=review["revision"], confirmed_fields=review["fields"],
        step_corrections=review["steps"], topology=review["topology"],
        confirmed_effects=review["effects"],
        coordination=review["coordination"] or schedule.offline_coordination(dcim.inventory()),
        inventory=None if review["topology"] else dcim.document(),
        stages=STAGES,
    )
    # Mirrors app/main.py's app factory (~line 149), which always binds AdvisorService to brief_for so the
    # DOCS stage's "Hồ sơ" step cross-checks GNOC general information against the MOP; a bare AdvisorService()
    # here would silently skip BRIEF_* findings every real job also produces. Bound to this throwaway repo and
    # locator, so it reads only the GNOC mock fixture (app/compat/gnoc_source.py) -- the throwaway repo has no
    # BO-entered general info (GeneralInfoStore starts empty), matching a from-scratch evaluation.
    advisor = AdvisorService(brief_provider=lambda cid: brief_for(cid, repo, locator)[0])
    result = advisor.evaluate(snapshot, request, canonical_hash(request.model_dump(mode="json")))
    return result.evaluation, result.parse_id


# ---------------------------------------------------------------------------
# Prompt golden (--write-prompts / --check-prompts).
#
# The first golden set above runs with UNIT_REVIEW/AI_REVIEW dropped from `stages`, specifically so no prompt
# is ever built -- that is the only way it guarantees zero network calls (see the module docstring). Which
# means it cannot notice a change to a prompt template, to what evidence gets interpolated into one, or to
# which stage calls the LLM at all: none of that is reachable with those stages off. This second golden set
# runs PROMPT_STAGES (the real production list) on PROMPT_CRS with every LLM entry point patched to a
# PromptRecorder instead of an httpx call, so it can capture the exact request each call would have sent.
#
# Entry points found by reading every caller of app.llm.gateway.chat/complete/post_json and of
# app.advisor.decision_opinion._chat (AGENTS.md 4.6's "LLM" section: "mọi lời gọi đi qua app/llm/gateway.py"):
#   - app.llm.gateway.chat            -- app.capabilities.scenario_review.run_llm (UNIT_REVIEW stage)
#   - app.advisor.decision_opinion._chat
#       -- app.advisor.decision_opinion.ask_structured's one()/verify() (AI_REVIEW stage, "intent"/"tests")
#       -- the `chat` closure in app.advisor.service.AdvisorService._ai_review (criteria canonicalisation,
#          app.advisor.criteria.canonicalize -- only called when there is at least one LLM-sourced issue)
#       -- app.advisor.criteria_eval.evaluate's one() (dop._chat; dop is decision_opinion, same module object
#          -- only called when at least one catalog criterion is not decided by code)
#   - app.advisor.llm.post_json (imported by name, so patching gateway.post_json alone would not reach this)
#       -- app.advisor.llm.summarize (the SUMMARY stage's LLM pass; runs whenever "AI_REVIEW" is in `stages`)
#   - app.advisor.decision_opinion.post_json (same by-name-import situation)
#       -- app.advisor.decision_opinion.ask(): the older single-shot "global" strategy. Not on the path
#          AdvisorService._ai_review takes (it always calls ask_preset -> ask_structured -> _chat), so this
#          is patched defensively but never fires for PROMPT_CRS; 0 recorded calls under this caller is
#          expected, not a gap.
#   - app.parsers.package_llm.post_json (same by-name-import situation)
#       -- app.parsers.package_llm.annotate_package_steps, the "LLM" phase-labelling stage. Not in
#          PROMPT_STAGES (AGENTS.md 4.6: "không chạy mặc định"), so patched defensively but never fires here.
#   - app.llm.gateway.complete -- app.chat.service (chat Tổng quan). Not reachable from AdvisorService.evaluate
#     at all (it is a separate feature, its own router); not exercised or claimed by this golden set.
#   - app.cr.general_info.condense (gateway.chat, already covered by the gateway.chat patch above) -- only
#     called from the brief API's background condense task (app/api/cab_brief.py's _start_condense), never
#     from AdvisorService.evaluate's DOCS stage (which only reads a cached condensed brief via brief_for, see
#     the --write/--check brief_provider wiring above); not exercised or claimed by this golden set.
_FAKE_LLM_JSON = json.dumps({
    # Union of every key some caller's defensive `.get(key, default)` parsing looks for, so one fixed reply
    # is valid everywhere: ask_structured/scenario_review/criteria_eval want "issues"/"grades"/"verdict", the
    # criteria canonicaliser wants "mapping", cr/general_info wants "sections", summarize() wants "items",
    # decision_opinion.ask() (patched defensively, never actually called here) wants "decision".
    "issues": [], "mapping": [], "sections": {}, "grades": [], "items": [],
    "decision": "APPROVE", "verdict": "OK", "summary": "", "uncertainties": [],
    "reason_codes": [], "confidence": "low",
}, ensure_ascii=False)


class _FakeChatResponse:
    """Stands in for the httpx.Response the post_json()-calling sites parse with response.json()."""

    def __init__(self, content: str) -> None:
        self._content = content

    def json(self) -> dict:
        return {"choices": [{"message": {"content": self._content}}], "usage": {"total_tokens": 0}}


class PromptRecorder:
    """Captures the exact (system, user) text of every faked LLM call for one CR, instead of sending it.

    UNIT_REVIEW (scenario_review.review_now) and parts of AI_REVIEW (ask_structured's one()/verify(),
    criteria_eval's one()) run their LLM calls on a ThreadPoolExecutor, so `record` is lock-protected and
    `ordered()` sorts by content rather than call order -- completion order on a thread pool is not
    guaranteed to repeat run to run, so storing call order would make the golden file flaky. Content is
    already deterministic (checked by hand: no timestamps, no unordered-dict-derived text -- see the
    module's final report), so sorting by it is stable across runs and machines.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.records: list[dict] = []

    @staticmethod
    def _caller() -> str:
        # stack()[0] is _caller itself, [1] is record() (which calls _caller), [2] is fake_chat/fake_post_json
        # (which calls record()), [3] is the real call site (e.g. scenario_review.run_llm, or "one"/"chat" --
        # a function nested inside ask_structured, criteria_eval.evaluate or AdvisorService._ai_review; the
        # module qualifies which one).
        frame = inspect.stack()[3]
        module = frame.frame.f_globals.get("__name__", "?")
        return f"{module}.{frame.function}"

    def record(self, system: str, user: str) -> None:
        entry = {"caller": self._caller(),
                 "system_sha256": hashlib.sha256(system.encode("utf-8")).hexdigest(),
                 "user_sha256": hashlib.sha256(user.encode("utf-8")).hexdigest(),
                 "system": system, "user": user}
        with self._lock:
            self.records.append(entry)

    def ordered(self) -> list[dict]:
        return sorted(self.records, key=lambda r: (r["caller"], r["system_sha256"], r["user_sha256"]))

    def fake_chat(self, client, system: str, messages: list[dict], max_tokens: int = 4000, temperature: float = 0.0,
                 attempt_timeout: float = 100.0, attempts: int = 4) -> tuple[str, int]:
        """Replaces app.llm.gateway.chat and app.advisor.decision_opinion._chat (identical signature)."""
        self.record(system, messages[-1]["content"] if messages else "")
        return _FAKE_LLM_JSON, 0

    def fake_post_json(self, client, url, *, headers=None, payload=None, progress=None, attempts=3,
                       interactive=False) -> _FakeChatResponse:
        """Replaces app.{advisor.llm,advisor.decision_opinion,parsers.package_llm}.post_json."""
        messages = (payload or {}).get("messages", [])
        system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
        user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        self.record(system, user)
        return _FakeChatResponse(_FAKE_LLM_JSON)


@contextmanager
def _llm_faked(recorder: PromptRecorder):
    """Patch every LLM entry point listed above to `recorder`'s fakes; also prove zero real network calls by
    blocking socket.socket.connect for the duration (the fakes return before any httpx call touches a socket,
    so this should never actually trip -- it exists to catch a caller this script's author missed)."""
    env_names = ("LLM_MODEL_NAME", "LLM_API_KEY")
    saved_env = {name: os.environ.get(name) for name in env_names}
    saved_attrs = (
        (gateway, "chat", gateway.chat), (decision_opinion, "_chat", decision_opinion._chat),
        (advisor_llm, "post_json", advisor_llm.post_json),
        (decision_opinion, "post_json", decision_opinion.post_json),
        (package_llm, "post_json", package_llm.post_json),
    )
    original_connect = socket.socket.connect

    def _blocked_connect(self, *_args, **_kwargs):
        raise RuntimeError("golden_evaluation --write-prompts/--check-prompts attempted a real network "
                           "connection -- an LLM entry point was not faked")

    try:
        for name in env_names:
            os.environ[name] = "golden-fake-" + name.lower().replace("_", "-")
        gateway.chat = recorder.fake_chat
        decision_opinion._chat = recorder.fake_chat
        advisor_llm.post_json = recorder.fake_post_json
        decision_opinion.post_json = recorder.fake_post_json
        package_llm.post_json = recorder.fake_post_json
        socket.socket.connect = _blocked_connect
        yield
    finally:
        socket.socket.connect = original_connect
        for obj, attr, original in saved_attrs:
            setattr(obj, attr, original)
        for name, value in saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def capture_prompts(cr_id: str, folder: Path, work: Path, recorder: PromptRecorder) -> list[dict]:
    """Run the full production stage list on one CR with the LLM faked; return the ordered prompt records.

    Mirrors _evaluate_cr, plus the two bindings _evaluate_cr leaves out because STAGES never reaches them:
    folder_resolver (AI_REVIEW needs the CR's original files) and criteria_store (criteria canonicalisation
    and criteria_eval's LLM grading pass both need a catalog to grade against; a throwaway CriteriaStore is
    seeded with the same fixed catalog app/main.py's production store starts from).
    """
    recorder.records.clear()
    with _pinned_inputs():
        repo = CRRepository(work / "cr.db")
        artifacts = ArtifactStore(work / "artifacts")
        upsert_folder_cr(cr_id, folder, repo, artifacts)
        locator = cr_detail.Locator(lambda _id: folder, lambda: [], lambda: work)
        _source, snapshot_row, review = cr_detail.current_state(cr_id, repo, locator)
        snapshot = BOSnapshot.model_validate(snapshot_row)
        request = AdvisoryCreateRequest(
            snapshot_id=snapshot.snapshot_id, expected_source_revision=snapshot.source_revision,
            review_revision=review["revision"], confirmed_fields=review["fields"],
            step_corrections=review["steps"], topology=review["topology"],
            confirmed_effects=review["effects"],
            coordination=review["coordination"] or schedule.offline_coordination(dcim.inventory()),
            inventory=None if review["topology"] else dcim.document(),
            stages=PROMPT_STAGES,
        )
        advisor = AdvisorService(
            brief_provider=lambda cid: brief_for(cid, repo, locator)[0],
            criteria_store=CriteriaStore(work / "criteria.db"),
            review_db=work / "review.db",
            folder_resolver=lambda cid: folder,
        )
        advisor.evaluate(snapshot, request, canonical_hash(request.model_dump(mode="json")))
    return recorder.ordered()


# ---------------------------------------------------------------------------
# Normalisation: advisory.evaluation (app/advisor/evaluation.py build()) already contains no ids, timestamps,
# durations, job ids or absolute paths of its own (those live on the surrounding AdvisoryResult/job, which this
# script never serialises) — its "finding_ids" and problem "key"s are stable content hashes, not random uuids,
# and every list inside it is already built with sorted()/sort(key=...) by evaluation.py itself (see STEPS,
# problems_of, build() in app/advisor/evaluation.py), so there is nothing semantically-unordered left to
# re-sort. This function stays as a defensive pass in case a future evaluation.py stops being so, and to be
# the single place a reviewer checks when a new nondeterministic field shows up.
# ---------------------------------------------------------------------------
_DROP_KEYS = {"created_at", "evaluated_at", "updated_at", "synced_at", "job_id", "advisory_id", "snapshot_id",
              "parse_id", "duration", "duration_seconds", "seconds"}


def normalize(value):
    if isinstance(value, dict):
        out = {}
        for key in sorted(value):
            if key in _DROP_KEYS:
                continue
            out[key] = normalize(value[key])
        return out
    if isinstance(value, list):
        return [normalize(item) for item in value]
    if isinstance(value, str):
        for root in (str(ROOT), str(ROOT.parent)):
            if root in value:
                value = value.replace(root, "<ROOT>")
        return value
    return value


def golden_path(cr_id: str) -> Path:
    return GOLDEN_DIR / f"{cr_id}.json"


def dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def write_mode() -> int:
    crs = all_crs()
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    if not CHECK_BEFORE_FIXTURE.is_file():
        freeze_check_before(crs)
        print(f"froze Check Before cache rows into {CHECK_BEFORE_FIXTURE.relative_to(ROOT)}")
    written = 0
    with tempfile.TemporaryDirectory() as tmp:
        for cr_id, folder in crs.items():
            work = Path(tmp) / cr_id
            work.mkdir()
            evaluation, parse_id = evaluate_cr(cr_id, folder, work)
            golden_path(cr_id).write_text(dump({"parse_id": parse_id, "evaluation": normalize(evaluation)}),
                                          encoding="utf-8")
            written += 1
            print(f"wrote {cr_id}", flush=True)
    for stale in GOLDEN_DIR.glob("*.json"):
        if stale.name != "manifest.json" and stale.stem not in crs:
            print(f"stale golden file (CR no longer in either set): {stale.name} -- remove by hand if expected")
    MANIFEST.write_text(dump({"engine_version": ENGINE_VERSION, "stages": STAGES, "cr_count": len(crs),
                             "cr_ids": sorted(crs)}), encoding="utf-8")
    print(f"write: {written} CR(s), engine_version={ENGINE_VERSION}")
    return 0


def check_mode() -> int:
    crs = all_crs()
    if not MANIFEST.is_file():
        print("check: no manifest.json -- run --write first", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    failures = []
    if not CHECK_BEFORE_FIXTURE.is_file():
        failures.append(f"no frozen Check Before cache at {CHECK_BEFORE_FIXTURE} -- CRs with a Check Before result will differ")
    if manifest.get("engine_version") != ENGINE_VERSION:
        failures.append(f"ENGINE_VERSION changed: golden={manifest.get('engine_version')} current={ENGINE_VERSION} "
                        "-- golden set is stale, rerun --write (only once the version bump itself is reviewed)")
    if manifest.get("stages") != STAGES:
        failures.append(f"stage list changed: golden={manifest.get('stages')} current={STAGES} "
                        "-- golden set is stale relative to this script, rerun --write")
    if manifest.get("cr_ids") != sorted(crs):
        failures.append(f"CR set changed: golden has {manifest.get('cr_count')} CR(s), "
                        f"disk/db now has {len(crs)} -- golden set is stale relative to the manifest, rerun --write")
    with tempfile.TemporaryDirectory() as tmp:
        for cr_id, folder in crs.items():
            path = golden_path(cr_id)
            if not path.is_file():
                failures.append(f"{cr_id}: no golden file at {path} -- run --write")
                continue
            expected = json.loads(path.read_text(encoding="utf-8"))
            if set(expected) != {"parse_id", "evaluation"}:
                failures.append(f"{cr_id}: golden file predates the parse_id field -- run --write")
                continue
            work = Path(tmp) / cr_id
            work.mkdir()
            evaluation, parse_id = evaluate_cr(cr_id, folder, work)
            actual = normalize(evaluation)
            if actual != expected["evaluation"]:
                failures.append(f"{cr_id}: evaluation differs from golden file")
                print(f"\n--- {cr_id} diff (expected golden vs actual) ---")
                _print_diff(expected["evaluation"], actual)
            if parse_id != expected["parse_id"]:
                failures.append(f"{cr_id}: parse_id differs from golden file "
                                f"(golden={expected['parse_id']} actual={parse_id}) -- the parser output changed")
    missing_golden = {p.stem for p in GOLDEN_DIR.glob("*.json")} - set(crs) - {"manifest"}
    for cr_id in sorted(missing_golden):
        print(f"note: golden file {cr_id}.json has no matching CR in either set (stale or renamed)")
    if failures:
        print(f"\ncheck: FAILED ({len(failures)} issue(s))")
        for f in failures:
            print(" -", f)
        return 1
    print(f"check: ok ({len(crs)} CR(s) match their golden file)")
    return 0


def _print_diff(expected, actual, path: str = "") -> None:
    """Minimal recursive diff printer; good enough for a handful of CRs, not meant to replace a real differ."""
    if type(expected) is not type(actual):
        print(f"  {path or '.'}: type {type(expected).__name__} -> {type(actual).__name__}")
        return
    if isinstance(expected, dict):
        for key in sorted(set(expected) | set(actual)):
            sub = f"{path}.{key}" if path else key
            if key not in expected:
                print(f"  {sub}: <missing in golden> -> {actual[key]!r}")
            elif key not in actual:
                print(f"  {sub}: {expected[key]!r} -> <missing in actual>")
            elif expected[key] != actual[key]:
                _print_diff(expected[key], actual[key], sub)
    elif isinstance(expected, list):
        if len(expected) != len(actual):
            print(f"  {path}: list length {len(expected)} -> {len(actual)}")
        for i, (e, a) in enumerate(zip(expected, actual)):
            if e != a:
                _print_diff(e, a, f"{path}[{i}]")
    else:
        print(f"  {path}: {expected!r} -> {actual!r}")


def prompt_path(cr_id: str) -> Path:
    return PROMPT_DIR / f"{cr_id}.json"


def write_prompts_mode() -> int:
    crs = all_crs()
    missing = [cr_id for cr_id in PROMPT_CRS if cr_id not in crs]
    if missing:
        raise MissingSource("prompt-golden CR(s) not found in either set: " + ", ".join(missing))
    PROMPT_DIR.mkdir(parents=True, exist_ok=True)
    recorder = PromptRecorder()
    written = 0
    with _llm_faked(recorder), tempfile.TemporaryDirectory() as tmp:
        for cr_id in PROMPT_CRS:
            work = Path(tmp) / cr_id
            work.mkdir()
            calls = capture_prompts(cr_id, crs[cr_id], work, recorder)
            prompt_path(cr_id).write_text(dump(calls), encoding="utf-8")
            written += 1
            print(f"wrote {cr_id}: {len(calls)} LLM call(s)", flush=True)
    PROMPT_MANIFEST.write_text(dump({"engine_version": ENGINE_VERSION, "stages": PROMPT_STAGES,
                                     "cr_ids": PROMPT_CRS}), encoding="utf-8")
    print(f"write-prompts: {written} CR(s), engine_version={ENGINE_VERSION}")
    return 0


def check_prompts_mode() -> int:
    crs = all_crs()
    missing = [cr_id for cr_id in PROMPT_CRS if cr_id not in crs]
    if missing:
        raise MissingSource("prompt-golden CR(s) not found in either set: " + ", ".join(missing))
    if not PROMPT_MANIFEST.is_file():
        print("check-prompts: no manifest.json -- run --write-prompts first", file=sys.stderr)
        return 1
    manifest = json.loads(PROMPT_MANIFEST.read_text(encoding="utf-8"))
    failures = []
    if manifest.get("engine_version") != ENGINE_VERSION:
        failures.append(f"ENGINE_VERSION changed: golden={manifest.get('engine_version')} current={ENGINE_VERSION} "
                        "-- prompt golden set is stale, rerun --write-prompts")
    if manifest.get("stages") != PROMPT_STAGES:
        failures.append(f"stage list changed: golden={manifest.get('stages')} current={PROMPT_STAGES} "
                        "-- prompt golden set is stale, rerun --write-prompts")
    if manifest.get("cr_ids") != PROMPT_CRS:
        failures.append(f"CR set changed: golden={manifest.get('cr_ids')} current={PROMPT_CRS} "
                        "-- prompt golden set is stale, rerun --write-prompts")
    recorder = PromptRecorder()
    with _llm_faked(recorder), tempfile.TemporaryDirectory() as tmp:
        for cr_id in PROMPT_CRS:
            path = prompt_path(cr_id)
            if not path.is_file():
                failures.append(f"{cr_id}: no prompt golden file at {path} -- run --write-prompts")
                continue
            expected = json.loads(path.read_text(encoding="utf-8"))
            work = Path(tmp) / cr_id
            work.mkdir()
            actual = capture_prompts(cr_id, crs[cr_id], work, recorder)
            if actual != expected:
                failures.append(f"{cr_id}: prompts differ from golden file")
                print(f"\n--- {cr_id} prompt diff (expected golden vs actual) ---")
                _print_diff(expected, actual)
    if failures:
        print(f"\ncheck-prompts: FAILED ({len(failures)} issue(s))")
        for f in failures:
            print(" -", f)
        return 1
    print(f"check-prompts: ok ({len(PROMPT_CRS)} CR(s) match their prompt golden file)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", action="store_true", help="regenerate the golden files")
    group.add_argument("--check", action="store_true", help="compare current evaluation against the golden files")
    group.add_argument("--write-prompts", action="store_true", help="regenerate the prompt golden files (tests/golden/prompts)")
    group.add_argument("--check-prompts", action="store_true", help="compare current LLM prompts against the prompt golden files")
    args = ap.parse_args()
    try:
        if args.write:
            return write_mode()
        if args.check:
            return check_mode()
        if args.write_prompts:
            return write_prompts_mode()
        return check_prompts_mode()
    except MissingSource as error:
        print(f"missing CR source data: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
