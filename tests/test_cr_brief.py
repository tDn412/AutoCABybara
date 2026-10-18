"""5W1H brief of the GNOC general information: parsing, checks, LLM shortening and API."""
import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.advisor.store import AdvisorStore
from app.api import cab_compat
from app.cr import general_info as gi
from app.cr.brief import GeneralInfo, build_brief, collapse_nodes, parse_sections
from app.cr.repository import CRRepository

DESCRIPTION = (Path(__file__).parent / "fixtures" / "cr_brief" / "CR_NORMAL_IP_20025649359.description.txt").read_text(encoding="utf-8")
LEAVES = ["GVM9104_CLOUD_NX93180_LEAF_%d" % i for i in range(15, 25)]
FIELDS = dict(title="[VIPA+SAP] Khai báo tag bổ sung vlan150 và 1552 trên Cloud GVM theo chỉ đạo PGĐ Phong",
              cr_start="26/09/2026 00:00:00", cr_end="26/09/2026 04:30:00", exec_start="26/09/2026 01:15:00",
              exec_end="26/09/2026 01:45:00", impact_level="Trung Bình", service_impact="Không",
              impact_type="Đêm [00:00:00 - 04:30:00]", executor="nghiabv1 (Bùi Văn Nghĩa)", creator="namnv80 (Nguyễn Văn Nam)")


def real(**overrides):
    return GeneralInfo(**{**FIELDS, "description": DESCRIPTION, **overrides})


def codes(brief):
    return {w.code for w in brief.warnings}


def test_real_cr_splits_into_all_six_sections_with_sources():
    brief = build_brief("CR", real(), LEAVES)
    assert brief.status == "COMPLETE"
    by = {s.key: s for s in brief.sections}
    assert all(s.state == "EXTRACTED" for s in brief.sections)
    assert "vlan150 và 1552" in by["what"].text
    assert by["why"].text == "theo chỉ đạo PGĐ Phong"
    assert by["where"].text == "GVM9104_CLOUD_NX93180_LEAF_{15…24} (10 node)"
    assert "CR_GUIDE" in by["how"].text and "Hiển thị" not in " ".join(by["how"].sources)
    assert "Cửa sổ CR: 26/09/2026 00:00–04:30" in by["when"].facts and "Thực thi: 26/09/2026 01:15–01:45" in by["when"].facts
    assert any("nghiabv1" in fact for fact in by["who"].facts)
    assert all(src in DESCRIPTION for s in brief.sections for src in s.sources)       # every source line is real text


def test_real_cr_raises_the_inconsistencies_a_reviewer_should_see():
    brief = build_brief("CR", real(), LEAVES)
    assert codes(brief) == {"WHEN_TEXT_VS_CR_WINDOW", "IMPACT_TEXT_VS_LEVEL", "WHY_DIRECTIVE_ONLY"}
    impact = next(w for w in brief.warnings if w.code == "IMPACT_TEXT_VS_LEVEL")
    assert impact.evidence[0] == "Dịch vụ ảnh hưởng: không ảnh hưởng dịch vụ"            # original text, not folded


def test_where_is_compared_with_the_mop_both_ways():
    brief = build_brief("CR", real(), LEAVES[1:] + ["GVM9104_CLOUD_NX93180_LEAF_30"])
    warnings = {w.code: w for w in brief.warnings}
    assert warnings["WHERE_NODE_NOT_IN_MOP"].evidence == ["GVM9104_CLOUD_NX93180_LEAF_15 (1 node)"]
    assert warnings["MOP_NODE_NOT_IN_WHERE"].evidence == ["GVM9104_CLOUD_NX93180_LEAF_30 (1 node)"]


def test_execution_outside_window_and_service_flag_contradiction():
    brief = build_brief("CR", real(exec_end="26/09/2026 05:10:00", service_impact="Có", impact_level=""), LEAVES)
    assert {"EXEC_OUTSIDE_CR_WINDOW", "IMPACT_TEXT_VS_FLAG"} <= codes(brief)
    assert "IMPACT_TEXT_VS_LEVEL" not in codes(brief)


def test_variants_without_numbers_or_accents_and_with_missing_sections():
    text = ("Noi dung cong viec (What):\nMo rong VLAN 300 tren LEAF_A_01\n\n"
            "Nguyen nhan (Why):\nKhach hang moi can them dich vu\n\n"
            "Cach thuc thuc hien (How):\n* Theo GUIDE\n")
    sections = parse_sections(text)
    assert set(sections) == {"what", "why", "how"}
    brief = build_brief("CR", GeneralInfo(description=text), [])
    by = {s.key: s for s in brief.sections}
    assert brief.status == "PARTIAL" and by["when"].state == "MISSING" and by["when"].text == "Chưa có thông tin."
    assert {w.section for w in brief.warnings if w.code == "MISSING_SECTION"} == {"when", "where", "who"}
    assert "WHY_DIRECTIVE_ONLY" not in codes(brief)                                    # a real reason is not flagged


def test_free_text_without_the_template_still_gives_a_what_and_fields_fill_the_rest():
    brief = build_brief("CR", GeneralInfo(description="Nâng cấp IOS cho 2 switch core", cr_start="01/10/2026 00:00", cr_end="01/10/2026 03:00"), [])
    by = {s.key: s for s in brief.sections}
    assert by["what"].text == "Nâng cấp IOS cho 2 switch core"
    assert by["when"].state == "FROM_FIELDS" and by["when"].text.startswith("Cửa sổ CR: 01/10/2026 00:00–03:00")


def test_node_ranges_never_hide_gaps():
    assert collapse_nodes(["X_LEAF_1", "X_LEAF_2", "X_LEAF_3"]) == "X_LEAF_{1…3} (3 node)"
    assert collapse_nodes(["X_LEAF_1", "X_LEAF_3", "OTHER_NODE"]) == "X_LEAF_{1,3}, OTHER_NODE (3 node)"


# ---- LLM shortening ---------------------------------------------------------

def llm_client(sections):
    def handler(request):
        body = {"choices": [{"message": {"content": json.dumps({"sections": sections})}}], "usage": {"total_tokens": 9}}
        return httpx.Response(200, json=body)
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def llm_on(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://gw.test/v1")
    monkeypatch.setenv("LLM_MODEL_NAME", "m")
    monkeypatch.setenv("LLM_API_KEY", "k")


def test_condense_keeps_only_sentences_quoting_their_own_section(llm_on):
    brief = build_brief("CR", real(), LEAVES)
    result = gi.condense(brief, client=llm_client({
        "what": {"sentences": [{"text": "Khai báo thêm VLAN 150 và 1552 trên Cloud GVM.", "quote": "Khai báo tag bổ sung vlan150 và 1552"}]},
        "why": {"sentences": [{"text": "Để tăng băng thông.", "quote": "tăng băng thông khách hàng"}]},          # invented: dropped
        "how": {"sentences": [{"text": "Theo CR_GUIDE.", "quote": "theo chỉ đạo PGĐ Phong"}]},                 # quote from another section: dropped
        "when": {"sentences": [{"text": "Cửa sổ 00:00–04:30.", "quote": "Cửa sổ CR: 26/09/2026 00:00–04:30"}]},  # field facts are valid sources
        "where": {"sentences": [{"text": "Các LEAF 22, 23…", "quote": "GVM9104_CLOUD_NX93180_LEAF_22"}]},     # device list stays rule-based
    }))
    assert result["status"] == "COMPLETE" and set(result["sections"]) == {"what", "when"} and result["dropped"] == 3
    shown = gi.apply(build_brief("CR", real(), LEAVES), result)
    by = {s.key: s for s in shown.sections}
    assert by["what"].state == "CONDENSED" and by["what"].rule_text.startswith("[VIPA+SAP]")
    assert by["why"].state == "EXTRACTED" and by["why"].text == "theo chỉ đạo PGĐ Phong"           # rule text kept
    assert by["where"].text == "GVM9104_CLOUD_NX93180_LEAF_{15…24} (10 node)"
    assert "where" not in gi._request(build_brief("CR", real(), LEAVES))
    assert shown.warnings == build_brief("CR", real(), LEAVES).warnings                       # LLM never touches the checks


def test_condense_failures_never_raise(llm_on, monkeypatch):
    brief = build_brief("CR", real(), LEAVES)
    assert gi.condense(brief, client=llm_client({"what": {"sentences": [{"text": "x", "quote": "not in source"}]}}))["status"] == "FAILED"
    broken = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401)))
    assert gi.condense(brief, client=broken)["status"] == "FAILED"
    monkeypatch.setenv("LLM_API_KEY", "")
    assert gi.condense(brief)["status"] == "UNAVAILABLE"


# ---- API ----------------------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    repo = CRRepository(tmp_path / "autocab.db")
    repo.upsert_cr("CR_NORMAL_IP_20025649359", "LOCAL_UPLOAD", "CR_NORMAL_IP_20025649359", title="CR thật", origin="LOCAL_UPLOAD",
                   path=str(tmp_path / "missing.xlsx"), filename="missing.xlsx")
    app = FastAPI()
    app.include_router(cab_compat.router)
    app.state.cr_repository = repo
    app.state.advisor_store = AdvisorStore(tmp_path / "advisor.db")
    with TestClient(app, headers={"Host": "127.0.0.1:8000", "X-CAB-Demo": "1"}) as c:
        yield c


URL = "/api/crs/CR_NORMAL_IP_20025649359"


def payload(**extra):
    return {**FIELDS, "description": DESCRIPTION, "actor": "BO IP", **extra}


def test_api_without_llm_gives_the_rule_brief_and_keeps_history(client, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    assert client.get(URL + "/brief").json()["status"] == "NOT_AVAILABLE"
    assert client.post(URL + "/brief/condense").status_code == 409
    saved = client.post(URL + "/general-info", json=payload())
    assert saved.status_code == 201
    body = saved.json()
    assert body["status"] == "COMPLETE" and body["entered_by"] == "BO IP" and body["llm"]["status"] == "UNAVAILABLE"
    assert {w["code"] for w in body["warnings"]} >= {"WHEN_TEXT_VS_CR_WINDOW", "WHY_DIRECTIVE_ONLY"}
    client.post(URL + "/general-info", json=payload(impact_level="Thấp"))
    view = client.get(URL + "/general-info").json()
    assert len(view["history"]) == 2 and view["latest"]["info"]["impact_level"] == "Thấp" and view["defaults"]["title"] == "CR thật"
    assert client.post(URL + "/brief/condense").status_code == 503


def test_api_runs_the_llm_in_the_background_and_caches_it(client, monkeypatch, llm_on):
    calls = []

    def fake(brief, **_):
        calls.append(brief.input_hash)
        return {"status": "COMPLETE", "model": "m", "dropped": 0,
                "sections": {"what": [{"text": "Khai báo VLAN 150/1552.", "quote": "Khai báo tag bổ sung vlan150 và 1552"}]}}

    monkeypatch.setattr(gi, "condense", fake)
    saved = client.post(URL + "/general-info", json=payload()).json()
    assert saved["llm"]["status"] == "PENDING"
    brief = client.get(URL + "/brief").json()                       # background task already ran inside TestClient
    assert brief["llm"]["status"] == "COMPLETE" and brief["sections"][0]["state"] == "CONDENSED"
    assert client.post(URL + "/brief/condense").json()["llm"]["status"] == "COMPLETE"   # cached: no new call
    assert client.post(URL + "/brief/condense?refresh=true").json()["llm"]["status"] == "PENDING"
    assert len(calls) == 2


def test_api_validation_and_unknown_cr(client):
    assert client.post(URL + "/general-info", json=payload(description="")).status_code == 422
    assert client.post(URL + "/general-info", json={k: v for k, v in payload().items() if k != "actor"}).status_code == 422
    assert client.get("/api/crs/CR_UNKNOWN/brief").status_code == 404
    assert client.post(URL + "/general-info", json=payload(), headers={"X-CAB-Demo": ""}).status_code == 403


def test_report_markdown_includes_the_brief(monkeypatch):
    from app.cr.brief import to_markdown
    monkeypatch.setenv("LLM_API_KEY", "")
    text = to_markdown(build_brief("CR", real(), LEAVES))
    assert text.startswith("## Tóm tắt 5W1H") and "**Why · Vì sao**: theo chỉ đạo PGĐ Phong" in text and "### Cần xem lại" in text
    assert "Chưa nhập" in to_markdown(build_brief("CR", None, []))


# ---- GNOC record as the source --------------------------------------------------

@pytest.fixture
def gnoc_record(tmp_path, monkeypatch):
    from app.compat import gnoc_source
    record = {"title": FIELDS["title"], "description": DESCRIPTION, "start_at": FIELDS["cr_start"], "end_at": FIELDS["cr_end"],
              "impact": "Trung Bình", "service_impact_flag": "Không", "executor": FIELDS["executor"], "creator": FIELDS["creator"]}
    mock = tmp_path / "gnoc_api_mock.json"
    mock.write_text(json.dumps({"CR_NORMAL_IP_20025649359": record}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(gnoc_source, "MOCK_FILE", mock)
    monkeypatch.delenv("AUTOCAB_GNOC_SOURCE", raising=False)
    return record


def test_api_uses_the_gnoc_record_until_the_bo_enters_its_own(client, gnoc_record, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "")
    brief = client.get(URL + "/brief").json()
    assert brief["status"] == "COMPLETE" and brief["source"] == "GNOC_API" and "GNOC API" in brief["entered_by"]
    assert brief["llm"]["status"] == "UNAVAILABLE"
    assert client.get(URL + "/general-info").json()["defaults"]["description"] == DESCRIPTION
    saved = client.post(URL + "/general-info", json=payload(impact_level="Thấp")).json()
    assert saved["source"] == "BO_ENTERED" and saved["entered_by"] == "BO IP"


def test_api_condenses_a_gnoc_brief_on_first_view_only(client, gnoc_record, monkeypatch, llm_on):
    calls = []

    def fake(brief, **_):
        calls.append(brief.input_hash)
        return {"status": "COMPLETE", "model": "m", "dropped": 0, "sections": {}}

    monkeypatch.setattr(gi, "condense", fake)
    assert client.get(URL + "/brief").json()["llm"]["status"] == "PENDING"
    assert client.get(URL + "/brief").json()["llm"]["status"] == "COMPLETE"
    assert len(calls) == 1


def test_every_demo_gnoc_record_gives_a_complete_brief():
    from app.compat import gnoc_source
    records = json.loads(gnoc_source.MOCK_FILE.read_text(encoding="utf-8"))
    for cr_id, record in records.items():
        info = GeneralInfo.model_validate(gnoc_source.general_info(cr_id))
        assert build_brief(cr_id, info, [n["name"] for n in record["nodes"]]).status == "COMPLETE", cr_id
