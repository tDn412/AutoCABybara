import os
import sys
import json
import base64
from pathlib import Path
from datetime import datetime

# Đảm bảo import từ thư mục gốc dự án
sys.path.insert(0, os.path.abspath("."))

from app.mop.parser import MOPParser
from app.parsers.bo_ip_extractor import extract_mop_metadata_sheets
from app.intake.service import CRPackageService
from app.intake.models import CRPackageCreateRequest, FileArtifactUpload
from app.rules.cab_deterministic_engine import DeterministicCABEngine
from app.rules.cab_models import (
    CREvaluationRequest,
    TimeWindow,
    CoreSafeguards,
    DomainType,
    RiskLevel,
)

def run_parser_audit():
    print("=" * 85)
    print("AUTOCAB PARSER AUDIT & BENCHMARK TRÊN TOÀN BỘ KHO FILE MẪU")
    print("=" * 85)
    
    parser = MOPParser()
    intake_service = CRPackageService()
    
    # 1. Tìm toàn bộ các tệp MOP Excel
    data_dir = Path("BO_IP/CAB mock data")
    xlsx_files = sorted(list(data_dir.rglob("*.xlsx")))
    # Loại bỏ file tạm lock
    xlsx_files = [f for f in xlsx_files if not f.name.startswith(".~lock")]
    
    print(f"\n[1] TÌM THẤY TỔNG CỘNG {len(xlsx_files)} FILE EXCEL TRONG KHO MẪU:")
    for f in xlsx_files:
        print(f"  - {f.relative_to(data_dir)} ({f.stat().st_size:,} bytes)")

    # 2. Chạy MOPParser trên từng tệp Excel
    print("\n" + "=" * 85)
    print("[2] KẾT QUẢ PARSE CHI TIẾT TỪNG FILE BẰNG MOPParser & SO SÁNH VỚI BO IP EXTRACTOR")
    print("=" * 85)
    
    file_results = []
    
    for f in xlsx_files:
        rel_path = str(f.relative_to(data_dir))
        print(f"\n>>> ĐANG PARSE: {rel_path}")
        with open(f, "rb") as fp:
            content = fp.read()
            
        # Parse bằng MOPParser (Production Parser)
        wb_details = parser.parse_workbook_details(content, mop_id=f.stem, title=f.name)
        meta = wb_details.get("metadata", {})
        nodes = wb_details.get("nodes", [])
        pre_checks = wb_details.get("pre_checks", [])
        exec_steps = wb_details.get("execution_steps", [])
        rb_steps = wb_details.get("rollback_steps", [])
        post_checks = wb_details.get("post_checks", [])
        kpis = wb_details.get("kpi_metrics", [])
        paired = wb_details.get("paired_commands", [])
        
        # Parse bằng extract_mop_metadata_sheets (Module bóc tách chuyên sâu BO IP)
        bo_meta = extract_mop_metadata_sheets(str(f))
        bo_nodes = bo_meta.get("affected_nodes", [])
        bo_kpis = bo_meta.get("kpi_thresholds", [])
        bo_executors = bo_meta.get("executors", [])
        bo_tools = bo_meta.get("tools", [])
        
        # Thẩm định với Deterministic CAB Engine nếu có node
        cab_evaluation = None
        target_node_names = [n.get("name") for n in nodes if n.get("name")] or [bn.node_name for bn in bo_nodes if bn.node_name]
        
        if target_node_names:
            time_win = TimeWindow(
                t0_schedulable=datetime(2026, 10, 1, 0, 0),
                t1_execution_start=datetime(2026, 10, 1, 0, 30),
                t2_post_check_done=datetime(2026, 10, 1, 1, 15),
                t3_work_end=datetime(2026, 10, 1, 2, 0),
            )
            
            # Map domain string sang DomainType enum
            domain_str = meta.get("domain", "IP").upper()
            d_type = DomainType.IP_BROADBAND
            if "IT" in domain_str or "APP" in domain_str:
                d_type = DomainType.IT_SYSTEMS
            
            has_rb = len(rb_steps) >= len(exec_steps) if exec_steps else True
            
            cab_req = CREvaluationRequest(
                cr_id=f.stem,
                title=meta.get("title") or f.name,
                domain=d_type,
                target_nodes=target_node_names,
                target_region="KV1",
                risk_level=RiskLevel.R3_MEDIUM,
                time_window=time_win,
                core_safeguards=CoreSafeguards(
                    has_rollback_plan=has_rb,
                    has_pre_post_check=bool(pre_checks and post_checks),
                    has_mop_guide=True,
                    has_contact_list=bool(bo_executors),
                ),
                is_isolated_no_load=False,
                is_active_standby_pair=True,
                simultaneous_active_standby=False,
                switchover_tested=True,
                concurrent_nodes_in_region=1,
                total_nodes_in_region=10,
                rollback_duration_minutes=meta.get("rollback_time_minutes", 10),
            )
            cab_res = DeterministicCABEngine.evaluate(cab_req)
            cab_verdict = {
                "decision": cab_res.decision.value,
                "is_blocked": cab_res.is_blocked,
                "approval_level": cab_res.approval_level_required,
                "violations_count": len(cab_res.violations),
                "violations": [f"[{v.severity.value}] {v.rule_id}: {v.description}" for v in cab_res.violations],
                "passed_rules_count": len(cab_res.passed_rules),
            }
        else:
            cab_verdict = {"decision": "NO_NODES", "is_blocked": True, "violations": ["Không bóc tách được node mạng đích"]}

        summary_item = {
            "file": rel_path,
            "title": meta.get("title"),
            "domain": meta.get("domain"),
            "action": meta.get("action"),
            "mop_parser": {
                "nodes_count": len(nodes),
                "nodes": [f"{n.get('name')} ({n.get('ip')})" for n in nodes[:3]],
                "pre_checks": len(pre_checks),
                "execution_steps": len(exec_steps),
                "rollback_steps": len(rb_steps),
                "post_checks": len(post_checks),
                "kpi_metrics": len(kpis),
                "paired_commands": len(paired),
                "rollback_symmetry_percent": round(len(rb_steps) / len(exec_steps) * 100, 1) if exec_steps else 0,
            },
            "bo_ip_extractor": {
                "nodes_count": len(bo_nodes),
                "nodes": [f"{bn.node_name} ({bn.ip_address})" for bn in bo_nodes[:3]],
                "executors_count": len(bo_executors),
                "tools_count": len(bo_tools),
                "kpi_thresholds": len(bo_kpis),
            },
            "cab_verdict": cab_verdict
        }
        file_results.append(summary_item)
        
        print(f"  * Tiêu đề nhận diện : {meta.get('title')}")
        print(f"  * Phân mạng (Domain) : {meta.get('domain')} | Hành động: {meta.get('action')}")
        print(f"  * Nodes (MOPParser)  : {len(nodes)} node -> {[n.get('name') for n in nodes[:3]]}")
        print(f"  * Nodes (BOIP Extr)  : {len(bo_nodes)} node -> {[bn.node_name for bn in bo_nodes[:3]]}")
        print(f"  * Lệnh (MOPParser)   : Pre={len(pre_checks)} | Exec={len(exec_steps)} | Rollback={len(rb_steps)} | Post={len(post_checks)} | KPI={len(kpis)}")
        print(f"  * Đối xứng Rollback  : {summary_item['mop_parser']['rollback_symmetry_percent']}%")
        print(f"  * QĐ 1703 Thẩm định  : {cab_verdict.get('decision')} (Vi phạm: {cab_verdict.get('violations_count', 0)}, Đạt: {cab_verdict.get('passed_rules_count', 0)})")
        for v in cab_verdict.get("violations", []):
            print(f"      [!] {v}")

    # 3. Chạy End-to-End Package Intake Service trên 2 thư mục trọn vẹn: CR Manual và CR VIPA
    print("\n" + "=" * 85)
    print("[3] KIỂM THỬ END-TO-END CR PACKAGE INTAKE SERVICE TRÊN 2 GÓI HỒ SƠ THỰC TẾ")
    print("=" * 85)
    
    packages = ["CR Manual", "CR VIPA"]
    package_evaluations = {}
    
    for pkg_name in packages:
        pkg_dir = data_dir / pkg_name
        if not pkg_dir.exists():
            continue
        print(f"\n>>> TEST PACKAGE: {pkg_name}")
        pkg_files = list(pkg_dir.glob("*"))
        upload_files = []
        for pf in pkg_files:
            if pf.is_file() and not pf.name.startswith(".~lock"):
                content = pf.read_bytes()
                upload_files.append(FileArtifactUpload(
                    filename=pf.name,
                    relative_path=pf.name,
                    size_bytes=len(content),
                    content_base64=base64.b64encode(content).decode("ascii")
                ))
        
        req = CRPackageCreateRequest(
            package_name=f"Hồ sơ {pkg_name}",
            source_system="PORTAL_UPLOAD",
            files=upload_files
        )
        created_pkg = intake_service.create(req)
        print(f"  * Khởi tạo gói: ID={created_pkg.package_id} | Inferred CR ID={created_pkg.inferred_cr_id} | Kind={created_pkg.package_kind}")
        print(f"  * Trạng thái hồ sơ ban đầu : {created_pkg.status.value}")
        print(f"  * Độ hoàn thiện (Completeness): {created_pkg.completeness_percent}% | Thành phần thiếu: {created_pkg.missing_components}")
        print(f"  * Bảng phân loại tài liệu (File Inventory):")
        for art in created_pkg.artifacts:
            print(f"      - {art.filename[:45]:<45} -> {art.purpose.value:<15} [{art.support_status.value}]")
            
        # Xử lý process()
        proc_res = intake_service.process(created_pkg.package_id)
        if proc_res:
            print(f"  * Sau khi Process():")
            print(f"      - Trạng thái gói sau xử lý : {proc_res.package.status.value}")
            print(f"      - Số Node mạng đích trích được: {len(proc_res.target_nodes)}")
            print(f"      - Cặp lệnh Thực thi/Rollback   : {len(proc_res.paired_commands)}")
            print(f"      - Chỉ số đo kiểm KPI          : {len(proc_res.kpi_metrics)}")
            print(f"      - Chặn chuyển Review Queue     : {proc_res.ready_for_review_queue} (Blockers: {proc_res.review_blockers})")
            package_evaluations[pkg_name] = {
                "package_id": created_pkg.package_id,
                "inferred_cr_id": created_pkg.inferred_cr_id,
                "completeness": created_pkg.completeness_percent,
                "status": proc_res.package.status.value,
                "target_nodes": len(proc_res.target_nodes),
                "paired_commands": len(proc_res.paired_commands),
                "kpi_metrics": len(proc_res.kpi_metrics),
                "blockers": proc_res.review_blockers
            }

    # 4. Xuất kết quả tổng hợp
    out_json = "docs/parser_audit_results_2026.json"
    with open(out_json, "w", encoding="utf-8") as fp:
        json.dump({
            "files_audit": file_results,
            "packages_audit": package_evaluations
        }, fp, ensure_ascii=False, indent=2)
    print(f"\n[OK] ĐÃ XUẤT TOÀN BỘ KẾT QUẢ AUDIT VÀO: {out_json}")

if __name__ == "__main__":
    run_parser_audit()
