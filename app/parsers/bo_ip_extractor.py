import os
import re
import json
import unicodedata
import openpyxl
import docx
from pathlib import Path
from typing import Optional, Dict, Any, List

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.runnables import RunnableLambda

from app.rules.bo_ip_models import (
    BOIPNormalizedCR,
    AffectedNodeInfo,
    ChangeExecutorInfo,
    MaterialInfo,
    CommandStep,
    StepActionType,
)

# Regex phát hiện template placeholder chưa điền biến
PLACEHOLDER_PATTERN = re.compile(
    r"(<[^>\n\r]{1,40}>|\[[a-zA-Z0-9_\-]{2,30}\]|\bx\.x\.x\.x\b|\bTODO\b|\bTBD\b|\bIP_GATEWAY\b|\bVLAN_ID\b|\bPORT_ID\b)",
    re.IGNORECASE,
)

EXCEL_FORMULA_ERRORS = {"#ref!", "#n/a", "#value!", "#name?", "#div/0!", "#null!", "#num!"}


def _load_env_if_needed():
    """Tự động đọc .env nếu chưa có trong os.environ"""
    env_path = Path(".env")
    if env_path.exists():
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k not in os.environ:
                        os.environ[k] = v


def get_bo_ip_llm() -> ChatOpenAI:
    """
    Khởi tạo LLM Client tương thích chuẩn OpenAI.
    Mặc định kết nối tới Modal Shared Endpoint (hoặc Viettel On-Premise qua biến môi trường).
    """
    _load_env_if_needed()
    base_url = os.getenv("LLM_BASE_URL", "https://api.modal.com/v1")
    api_key = os.getenv("LLM_API_KEY", "dummy-key")
    model_name = os.getenv("LLM_MODEL_NAME", "deepseek-ai/DeepSeek-V4.1-Flash")

    return ChatOpenAI(
        base_url=base_url,
        api_key=api_key,
        model=model_name,
        temperature=0.0,
        max_tokens=8192,
    )


def normalize_cell_str(val: Any) -> str:
    """
    Chuẩn hóa chuỗi ô Excel an toàn:
    - Chuyển đổi Unicode NFKC (chuẩn hóa En-dash, Em-dash sang hyphen, smart quotes, NBSP sang space).
    - Strip sạch ngắt dòng \r\n, \r, \n, \t.
    - Phát hiện và loại bỏ mã lỗi công thức Excel (#REF!, #N/A, #VALUE!).
    """
    if val is None:
        return ""
    raw = str(val).strip()
    if not raw:
        return ""

    # Kiểm tra mã lỗi công thức
    if raw.lower() in EXCEL_FORMULA_ERRORS or raw.startswith("#"):
        return ""

    # Chuẩn hóa Unicode NFKC
    normalized = unicodedata.normalize("NFKC", raw)
    # Thay thế các dạng ngắt dòng \r\n, \r, \n bằng space
    normalized = re.sub(r"[\r\n\t]+", " ", normalized).strip()
    return normalized


def get_cell_value_merged_safe(sheet, row: int, col: int) -> Any:
    """
    Đọc giá trị ô an toàn với Merged Cells trong openpyxl:
    Nếu ô nằm trong vùng merge và có giá trị None, tự động tìm và trả về
    giá trị của ô gốc (top-left cell) của vùng merge.
    """
    val = sheet.cell(row, col).value
    if val is not None:
        return val

    # Kiểm tra xem ô (row, col) có nằm trong vùng merged cell nào không
    for merged_range in sheet.merged_cells.ranges:
        if (
            merged_range.min_row <= row <= merged_range.max_row
            and merged_range.min_col <= col <= merged_range.max_col
        ):
            top_left_val = sheet.cell(merged_range.min_row, merged_range.min_col).value
            if top_left_val is not None:
                return top_left_val
    return None


def extract_mop_metadata_sheets(mop_xlsx_path: str) -> Dict[str, Any]:
    """
    Sử dụng Python openpyxl đọc trực tiếp các sheet quản trị & hậu cần:
    Được gia cố chống Merged Cells, Header lệch dòng (quét tới dòng 35),
    lỗi công thức #REF!, và phân tách IP chuẩn xác.
    """
    result: Dict[str, Any] = {
        "affected_nodes": [],
        "tools": [],
        "executors": [],
        "materials": [],
        "kpi_thresholds": [],
    }

    if not os.path.exists(mop_xlsx_path):
        return result

    try:
        wb = openpyxl.load_workbook(mop_xlsx_path, data_only=True)
    except Exception:
        return result

    # 1. Trích xuất Sheet: Affected Nodes / Node mạng AH
    node_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in ["affected node", "node mạng ah", "node tac dong", "ds thiet bi"])),
        None,
    )
    if node_sheet:
        h_row, node_col, reg_col, ip_col = None, None, None, None
        # Quét sâu tới 35 dòng để không bị chặn bởi các banner / disclaimer phía trên
        max_search = min(35, node_sheet.max_row + 1)
        for r in range(1, max_search):
            row_vals = [
                normalize_cell_str(get_cell_value_merged_safe(node_sheet, r, c)).lower()
                for c in range(1, min(16, node_sheet.max_column + 1))
            ]
            if any("tên node" in v or "stt" in v or "hostname" in v for v in row_vals):
                h_row = r
                for c_idx, v in enumerate(row_vals, 1):
                    if "tên node tác động" in v or ("tên node" in v and not node_col):
                        node_col = c_idx
                    elif "khu vực" in v and not reg_col:
                        reg_col = c_idx
                    elif "ip" in v and not ip_col:
                        ip_col = c_idx
                if node_col:
                    break

        if h_row and node_col:
            for r in range(h_row + 1, min(h_row + 30, node_sheet.max_row + 1)):
                node_raw = normalize_cell_str(get_cell_value_merged_safe(node_sheet, r, node_col))
                reg_raw = normalize_cell_str(get_cell_value_merged_safe(node_sheet, r, reg_col)) if reg_col else "KV1"
                ip_raw = normalize_cell_str(get_cell_value_merged_safe(node_sheet, r, ip_col)) if ip_col else ""

                if node_raw and node_raw.lower() not in ["none", "n/a", "tên node mạng ảnh hưởng"]:
                    # Tách IP bằng regex 4 octet IPv4 chuẩn xác
                    ip_match = re.search(r"(\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b)", node_raw)
                    if ip_match and not ip_raw:
                        ip_raw = ip_match.group(1)
                        # Loại bỏ phần IP khỏi node name
                        node_name = re.sub(r"[\s\-–—]+" + re.escape(ip_raw), "", node_raw).strip()
                    else:
                        node_name = node_raw

                    result["affected_nodes"].append(
                        AffectedNodeInfo(
                            node_name=node_name,
                            ip_address=ip_raw if ip_raw else None,
                            region=reg_raw or "KV1",
                        )
                    )

    # 2. Trích xuất Sheet: Tools / Công cụ tác động
    tool_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in ["tool", "công cụ"])),
        None,
    )
    if tool_sheet:
        for r in range(1, min(30, tool_sheet.max_row + 1)):
            for c in range(1, min(10, tool_sheet.max_column + 1)):
                val = normalize_cell_str(get_cell_value_merged_safe(tool_sheet, r, c))
                if any(kw in val.lower() for kw in ["gatepro", "ipms", "diff", "compare", "crt", "putty"]):
                    if val not in result["tools"]:
                        result["tools"].append(val)

    # 3. Trích xuất Sheet: Change Executors / DS nhân sự tác động
    exec_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in ["executor", "nhân sự"])),
        None,
    )
    if exec_sheet:
        h_exec, name_col, role_col = None, None, None
        for r in range(1, min(15, exec_sheet.max_row + 1)):
            row_vals = [
                normalize_cell_str(get_cell_value_merged_safe(exec_sheet, r, c)).lower()
                for c in range(1, min(10, exec_sheet.max_column + 1))
            ]
            if any("họ và tên" in v or "họ tên" in v for v in row_vals):
                h_exec = r
                for c_idx, v in enumerate(row_vals, 1):
                    if "họ và tên" in v or "họ tên" in v:
                        name_col = c_idx
                    elif "vai trò" in v:
                        role_col = c_idx
                break

        start_r = (h_exec + 1) if h_exec else 4
        n_col = name_col or 2
        r_col = role_col or 5

        for r in range(start_r, min(start_r + 15, exec_sheet.max_row + 1)):
            name = normalize_cell_str(get_cell_value_merged_safe(exec_sheet, r, n_col))
            role = normalize_cell_str(get_cell_value_merged_safe(exec_sheet, r, r_col)) or "Thực hiện"
            if name and name not in ["-", "None", "Họ và tên"]:
                result["executors"].append(
                    ChangeExecutorInfo(
                        full_name=name,
                        role=role,
                    )
                )

    # 4. Trích xuất Sheet: Materials & Devices / Vật tư thiết bị
    mat_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in ["material", "vật tư", "thiết bị"])),
        None,
    )
    if mat_sheet:
        for r in range(3, min(15, mat_sheet.max_row + 1)):
            dev_name = normalize_cell_str(get_cell_value_merged_safe(mat_sheet, r, 2))
            vendor = normalize_cell_str(get_cell_value_merged_safe(mat_sheet, r, 3))
            qty = normalize_cell_str(get_cell_value_merged_safe(mat_sheet, r, 4))
            purpose = normalize_cell_str(get_cell_value_merged_safe(mat_sheet, r, 5))
            if dev_name and dev_name.lower() not in ["-", "none", "tên thiết bị", "n/a"]:
                result["materials"].append(
                    MaterialInfo(
                        device_name=dev_name,
                        vendor=vendor if vendor else None,
                        quantity=qty if qty else None,
                        purpose=purpose if purpose else None,
                    )
                )

    # 5. Trích xuất Sheet: IP KPI checking
    kpi_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in ["kpi", "chỉ tiêu"])),
        None,
    )
    if kpi_sheet:
        for r in range(2, min(20, kpi_sheet.max_row + 1)):
            content = normalize_cell_str(get_cell_value_merged_safe(kpi_sheet, r, 3))
            req = normalize_cell_str(get_cell_value_merged_safe(kpi_sheet, r, 6))
            if content and content.lower() not in ["none", "nội dung thực hiện"]:
                summary = f"{content}: {req}" if req else content
                if summary not in result["kpi_thresholds"]:
                    result["kpi_thresholds"].append(summary[:140])

    return result


def extract_raw_mop_context(
    mop_xlsx_path: str,
    guide_docx_path: str,
    max_total_rows: int = 300,
) -> str:
    """
    Trích xuất thông minh không cắt cụt (Smart Row Compacting):
    - Đọc toàn bộ các dòng của sheet Execute / Check Before Change (lên tới 300 dòng).
    - Lọc bỏ dòng trống, dòng chỉ chứa 'OK'/'NOK', hoặc tiêu đề lặp.
    - Chuẩn hóa Unicode và ngắt dòng.
    """
    sections = []

    # 1. Đọc MOP Excel
    if os.path.exists(mop_xlsx_path):
        try:
            wb = openpyxl.load_workbook(mop_xlsx_path, data_only=True)
            target_sheets = [
                s for s in wb.sheetnames
                if any(k in s.lower() for k in ["execute", "thực hiện thay đổi", "check before", "kiểm tra trước", "check after", "kiểm tra sau"])
            ]
            if not target_sheets:
                target_sheets = wb.sheetnames[:2]

            excel_content = []
            row_count = 0
            for sname in target_sheets:
                sheet = wb[sname]
                excel_content.append(f"\n--- Sheet: {sname} ---")
                for r in range(1, sheet.max_row + 1):
                    if row_count >= max_total_rows:
                        break

                    raw_cells = [
                        normalize_cell_str(get_cell_value_merged_safe(sheet, r, c))
                        for c in range(1, min(16, sheet.max_column + 1))
                    ]
                    non_empty = [c for c in raw_cells if c]

                    # Bỏ qua các dòng chỉ chứa cờ trạng thái hoặc số STT đơn độc
                    if not non_empty:
                        continue
                    if len(non_empty) == 1 and (
                        non_empty[0].upper() in ["OK", "NOK", "N/A", "NONE"]
                        or non_empty[0].isdigit()
                    ):
                        continue

                    excel_content.append(f"Row {r}: " + " | ".join(non_empty))
                    row_count += 1

            sections.append("=== DỮ LIỆU BƯỚC THAO TÁC MOP EXCEL ===\n" + "\n".join(excel_content))
        except Exception as e:
            sections.append(f"=== LỖI ĐỌC MOP EXCEL: {e} ===")

    # 2. Đọc GUIDE Word
    if os.path.exists(guide_docx_path):
        try:
            doc = docx.Document(guide_docx_path)
            guide_content = []
            for p in doc.paragraphs:
                text = normalize_cell_str(p.text)
                if text:
                    guide_content.append(text)

            for t_idx, table in enumerate(doc.tables):
                guide_content.append(f"\n--- Bảng {t_idx} trong GUIDE ---")
                for row in table.rows:
                    row_cells = [normalize_cell_str(c.text) for c in row.cells]
                    row_str = " | ".join(c for c in row_cells if c)
                    if row_str.strip():
                        guide_content.append(row_str)

            sections.append("=== NỘI DUNG HƯỚNG DẪN GUIDE DOCX ===\n" + "\n".join(guide_content))
        except Exception as e:
            sections.append(f"=== LỖI ĐỌC GUIDE DOCX: {e} ===")

    return "\n\n".join(sections)


def _clean_thinking_tags(text: str) -> str:
    """Xóa bỏ các thẻ <think>...</think> nếu model trả về reasoning tokens"""
    if hasattr(text, "content"):
        raw = text.content
    else:
        raw = str(text)

    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    return cleaned


def extract_bo_ip_cr(
    mop_xlsx_path: str,
    guide_docx_path: str,
    llm: Optional[ChatOpenAI] = None,
) -> BOIPNormalizedCR:
    """
    Bóc tách toàn diện và gia cố an toàn cho hồ sơ CR Manual BO IP.
    Kết hợp Python Openpyxl an toàn + LangChain DeepSeek + Bộ lọc Placeholder.
    """
    # 1. Trích xuất metadata từ các sheet quản trị bằng Python
    metadata = extract_mop_metadata_sheets(mop_xlsx_path)

    # 2. Chuẩn bị ngữ cảnh cho LLM bóc tách các lệnh CLI và ngữ nghĩa
    raw_context = extract_raw_mop_context(mop_xlsx_path, guide_docx_path)
    if not raw_context.strip():
        raise ValueError(f"Không thể trích xuất nội dung từ: {mop_xlsx_path} hoặc {guide_docx_path}")

    llm_client = llm or get_bo_ip_llm()
    parser = JsonOutputParser(pydantic_object=BOIPNormalizedCR)

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """Bạn là Chuyên gia Kỹ thuật và Đánh giá Thay đổi (CAB) Mảng IP thuộc Trung tâm Vận hành Khai thác Toàn cầu (TT VHKTTC) - Viettel VTNet.
Nhiệm vụ của bạn là phân tích nội dung kịch bản thô trích xuất từ file MOP Excel và file Hướng dẫn GUIDE Word của một Change Request (CR) Manual, sau đó chuẩn hóa thành dữ liệu có cấu trúc.

HÃY TUÂN THỦ CÁC QUY TẮC PHÂN TÍCH CHUYÊN GIA SAU:
1. ĐÁNH GIÁ ẢNH HƯỞNG DỊCH VỤ (has_service_impact):
   - Nếu ghi: "Không", "Không ảnh hưởng", "Không ảnh hưởng DV", "Dự kiến không ảnh hưởng" -> has_service_impact = False
   - Nếu ghi: "Ảnh hưởng dịch vụ trong lúc cắt chuyển", "Mất kết nối tạm thời", "Nháy link" -> has_service_impact = True kèm mô tả chi tiết.

2. ĐÁNH GIÁ THAO TÁC REBOOT & CÔ LẬP (has_reboot & has_isolation_before_reboot):
   - Tìm xem kịch bản có lệnh reload, reboot, restart node hoặc card không -> has_reboot = True.
   - NẾU CÓ REBOOT: Bắt buộc kiểm tra xem trong các bước TRƯỚC lệnh reboot có lệnh shutdown interface uplink (Port-channel, TenGigE, ge-...) để cô lập thiết bị không -> has_isolation_before_reboot = True.

3. ĐÁNH GIÁ TIỀN KIỂM VÀ HẬU KIỂM (has_pre_check & has_post_check):
   - has_pre_check = True nếu có các lệnh kiểm tra sức khỏe thiết bị trước khi thay đổi (show processes cpu, display alarm, show interface...).
   - has_post_check = True nếu có các lệnh kiểm tra xác nhận sau khi tác động.

4. PHÁT HIỆN BIẾN CHƯA ĐIỀN (has_unfilled_placeholders):
   - Tìm xem trong các câu lệnh có chứa placeholder bị bỏ quên chưa thay thế biến không: dạng <...>, [...], x.x.x.x, TODO, TBD...
   - Nếu có: has_unfilled_placeholders = True và liệt kê vào unfilled_placeholders_list.

5. KHUNG GIỜ TÁC ĐỘNG THỰC TẾ:
   - Trích xuất planned_start_time (VD: '00:00:00') và planned_end_time (VD: '03:30:00') từ tài liệu nếu có.

6. XÁC NHẬN LÃNH ĐẠO PHÒNG DUYỆT (approver_lead):
   - Trích xuất username hoặc email của Lãnh đạo phòng duyệt nếu có trong tài liệu (chuẩn hóa về chữ thường).
   - NẾU TÀI LIỆU ĐỂ TRỐNG HOẶC KHÔNG CÓ: Bắt buộc trả về null. TUYỆT ĐỐI KHÔNG TỰ BỊA RA TÊN NGƯỜI DUYỆT.

7. BÓC TÁCH BƯỚC LỆNH (execute_steps):
   - Phân loại action_type: PRE_CHECK, POST_CHECK, CONFIG, ISOLATION (shutdown uplink), RESTORE (no shutdown), REBOOT.
   - Ghép đúng lệnh Rollback tương ứng ở cột đối diện.

OUTPUT BẮT BUỘC THEO JSON SCHEMA SAU:
{format_instructions}
"""
        ),
        ("user", "NỘI DUNG TÀI LIỆU MOP & GUIDE THÔ:\n{raw_content}")
    ])

    cleaner = RunnableLambda(_clean_thinking_tags)
    chain = prompt | llm_client | cleaner | parser

    result_dict = chain.invoke({
        "raw_content": raw_context,
        "format_instructions": parser.get_format_instructions(),
    })

    # 3. Vệ sinh danh sách execute_steps phòng trường hợp output bị cắt hoặc có bước rác
    raw_steps = result_dict.get("execute_steps", [])
    clean_steps = []
    if isinstance(raw_steps, list):
        for s in raw_steps:
            if isinstance(s, dict):
                cmd = str(s.get("command") or "").strip()
                desc = str(s.get("action_desc") or "").strip()
                if not cmd and not desc:
                    continue
                s["command"] = cmd
                s["action_desc"] = desc or cmd
                if not s.get("node_ip_or_name"):
                    s["node_ip_or_name"] = "N/A"
                clean_steps.append(s)
        result_dict["execute_steps"] = clean_steps

    # 4. Tạo đối tượng Pydantic và gắn metadata từ các sheet quản trị
    normalized_cr = BOIPNormalizedCR(**result_dict)
    normalized_cr.affected_nodes = metadata.get("affected_nodes", [])
    normalized_cr.tools = metadata.get("tools", [])
    normalized_cr.executors = metadata.get("executors", [])
    normalized_cr.materials = metadata.get("materials", [])
    normalized_cr.kpi_thresholds = metadata.get("kpi_thresholds", [])
    normalized_cr.raw_mop_path = mop_xlsx_path
    normalized_cr.raw_guide_path = guide_docx_path

    # 4. Lớp bảo vệ bổ sung (Defense-in-depth): Dùng Regex Python quét độc lập Placeholders
    found_placeholders = set(normalized_cr.unfilled_placeholders_list)
    for step in normalized_cr.execute_steps:
        matches = PLACEHOLDER_PATTERN.findall(step.command)
        if matches:
            step.has_unfilled_placeholder = True
            step.unfilled_placeholders = matches
            found_placeholders.update(matches)

    if found_placeholders:
        normalized_cr.has_unfilled_placeholders = True
        normalized_cr.unfilled_placeholders_list = sorted(list(found_placeholders))

    return normalized_cr
