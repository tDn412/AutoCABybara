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

from app.experimental.bo_ip_models import (
    BOIPNormalizedCR,
    AffectedNodeInfo,
    ChangeExecutorInfo,
    MaterialInfo,
    CommandStep,
    StepActionType,
)
from app.text import msg, prompt, term, terms

# Regex to detect a template placeholder with an unfilled variable
PLACEHOLDER_PATTERN = re.compile(
    r"(<[^>\n\r]{1,40}>|\[[a-zA-Z0-9_\-]{2,30}\]|\bx\.x\.x\.x\b|\bTODO\b|\bTBD\b|\bIP_GATEWAY\b|\bVLAN_ID\b|\bPORT_ID\b)",
    re.IGNORECASE,
)

EXCEL_FORMULA_ERRORS = {"#ref!", "#n/a", "#value!", "#name?", "#div/0!", "#null!", "#num!"}


def _load_env_if_needed():
    """Automatically load .env if not already present in os.environ"""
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
    Initialize an OpenAI-compatible LLM client.
    Defaults to the Modal Shared Endpoint (or Viettel On-Premise via environment variables).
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
    Safely normalize an Excel cell string:
    - Unicode NFKC normalization (folds en-dash, em-dash to hyphen, smart quotes, NBSP to space).
    - Strip line breaks \r\n, \r, \n, \t.
    - Detect and drop Excel formula error codes (#REF!, #N/A, #VALUE!).
    """
    if val is None:
        return ""
    raw = str(val).strip()
    if not raw:
        return ""

    # Check for a formula error code
    if raw.lower() in EXCEL_FORMULA_ERRORS or raw.startswith("#"):
        return ""

    # Unicode NFKC normalization
    normalized = unicodedata.normalize("NFKC", raw)
    # Replace line breaks \r\n, \r, \n with a space
    normalized = re.sub(r"[\r\n\t]+", " ", normalized).strip()
    return normalized


def get_cell_value_merged_safe(sheet, row: int, col: int) -> Any:
    """
    Safely read a cell value accounting for merged cells in openpyxl:
    If the cell falls inside a merged range and its own value is None, automatically
    find and return the value of that range's origin (top-left) cell.
    """
    val = sheet.cell(row, col).value
    if val is not None:
        return val

    # Check whether cell (row, col) falls inside any merged-cell range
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
    Use Python openpyxl to read the administrative/logistics sheets directly:
    hardened against merged cells, header rows that drift (scans up to row 35),
    #REF! formula errors, and extracts IP addresses accurately.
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

    # 1. Extract sheet: Affected Nodes / "Node mang AH"
    node_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in terms("parsers.bo_ip_extractor.affected_node_sheet_keywords"))),
        None,
    )
    if node_sheet:
        h_row, node_col, reg_col, ip_col = None, None, None, None
        # Scan up to row 35 so banners/disclaimers above do not block detection
        max_search = min(35, node_sheet.max_row + 1)
        for r in range(1, max_search):
            row_vals = [
                normalize_cell_str(get_cell_value_merged_safe(node_sheet, r, c)).lower()
                for c in range(1, min(16, node_sheet.max_column + 1))
            ]
            if any(k in v for v in row_vals for k in terms("parsers.bo_ip_extractor.node_header_keywords")):
                h_row = r
                for c_idx, v in enumerate(row_vals, 1):
                    if term("parsers.bo_ip_extractor.node_name_label") in v or (term("parsers.bo_ip_extractor.node_name_hint") in v and not node_col):
                        node_col = c_idx
                    elif term("parsers.bo_ip_extractor.region_hint") in v and not reg_col:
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

                if node_raw and node_raw.lower() not in terms("parsers.bo_ip_extractor.node_junk_values"):
                    # Extract the IP with a strict 4-octet IPv4 regex
                    ip_match = re.search(r"(\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b)", node_raw)
                    if ip_match and not ip_raw:
                        ip_raw = ip_match.group(1)
                        # Strip the IP portion out of the node name
                        node_name = re.sub(term("parsers.bo_ip_extractor.dash_class") + re.escape(ip_raw), "", node_raw).strip()
                    else:
                        node_name = node_raw

                    result["affected_nodes"].append(
                        AffectedNodeInfo(
                            node_name=node_name,
                            ip_address=ip_raw if ip_raw else None,
                            region=reg_raw or "KV1",
                        )
                    )

    # 2. Extract sheet: Tools / change tools
    tool_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in terms("parsers.bo_ip_extractor.tool_sheet_keywords"))),
        None,
    )
    if tool_sheet:
        for r in range(1, min(30, tool_sheet.max_row + 1)):
            for c in range(1, min(10, tool_sheet.max_column + 1)):
                val = normalize_cell_str(get_cell_value_merged_safe(tool_sheet, r, c))
                if any(kw in val.lower() for kw in ["gatepro", "ipms", "diff", "compare", "crt", "putty"]):
                    if val not in result["tools"]:
                        result["tools"].append(val)

    # 3. Extract sheet: Change Executors / executing staff list
    exec_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in terms("parsers.bo_ip_extractor.executor_sheet_keywords"))),
        None,
    )
    if exec_sheet:
        h_exec, name_col, role_col = None, None, None
        for r in range(1, min(15, exec_sheet.max_row + 1)):
            row_vals = [
                normalize_cell_str(get_cell_value_merged_safe(exec_sheet, r, c)).lower()
                for c in range(1, min(10, exec_sheet.max_column + 1))
            ]
            if any(k in v for v in row_vals for k in terms("parsers.bo_ip_extractor.name_header_keywords")):
                h_exec = r
                for c_idx, v in enumerate(row_vals, 1):
                    if any(k in v for k in terms("parsers.bo_ip_extractor.name_header_keywords")):
                        name_col = c_idx
                    elif term("parsers.bo_ip_extractor.role_hint") in v:
                        role_col = c_idx
                break

        start_r = (h_exec + 1) if h_exec else 4
        n_col = name_col or 2
        r_col = role_col or 5

        for r in range(start_r, min(start_r + 15, exec_sheet.max_row + 1)):
            name = normalize_cell_str(get_cell_value_merged_safe(exec_sheet, r, n_col))
            role = normalize_cell_str(get_cell_value_merged_safe(exec_sheet, r, r_col)) or msg("parsers.bo_ip_extractor.default_role")
            if name and name not in terms("parsers.bo_ip_extractor.name_junk_values"):
                result["executors"].append(
                    ChangeExecutorInfo(
                        full_name=name,
                        role=role,
                    )
                )

    # 4. Extract sheet: Materials & Devices
    mat_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in terms("parsers.bo_ip_extractor.material_sheet_keywords"))),
        None,
    )
    if mat_sheet:
        for r in range(3, min(15, mat_sheet.max_row + 1)):
            dev_name = normalize_cell_str(get_cell_value_merged_safe(mat_sheet, r, 2))
            vendor = normalize_cell_str(get_cell_value_merged_safe(mat_sheet, r, 3))
            qty = normalize_cell_str(get_cell_value_merged_safe(mat_sheet, r, 4))
            purpose = normalize_cell_str(get_cell_value_merged_safe(mat_sheet, r, 5))
            if dev_name and dev_name.lower() not in terms("parsers.bo_ip_extractor.device_junk_values"):
                result["materials"].append(
                    MaterialInfo(
                        device_name=dev_name,
                        vendor=vendor if vendor else None,
                        quantity=qty if qty else None,
                        purpose=purpose if purpose else None,
                    )
                )

    # 5. Extract sheet: IP KPI checking
    kpi_sheet = next(
        (wb[s] for s in wb.sheetnames if any(k in s.lower() for k in terms("parsers.bo_ip_extractor.kpi_sheet_keywords"))),
        None,
    )
    if kpi_sheet:
        for r in range(2, min(20, kpi_sheet.max_row + 1)):
            content = normalize_cell_str(get_cell_value_merged_safe(kpi_sheet, r, 3))
            req = normalize_cell_str(get_cell_value_merged_safe(kpi_sheet, r, 6))
            if content and content.lower() not in terms("parsers.bo_ip_extractor.kpi_junk_values"):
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
    Smart extraction without truncation (smart row compacting):
    - Reads all rows of the Execute / Check Before Change sheets (up to 300 rows).
    - Filters out blank rows, rows containing only 'OK'/'NOK', or repeated headers.
    - Normalizes Unicode and line breaks.
    """
    sections = []

    # 1. Read the MOP Excel file
    if os.path.exists(mop_xlsx_path):
        try:
            wb = openpyxl.load_workbook(mop_xlsx_path, data_only=True)
            target_sheets = [
                s for s in wb.sheetnames
                if any(k in s.lower() for k in terms("parsers.bo_ip_extractor.context_sheet_keywords"))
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

                    # Skip rows that only contain a status flag or a lone sequence number
                    if not non_empty:
                        continue
                    if len(non_empty) == 1 and (
                        non_empty[0].upper() in ["OK", "NOK", "N/A", "NONE"]
                        or non_empty[0].isdigit()
                    ):
                        continue

                    excel_content.append(f"Row {r}: " + " | ".join(non_empty))
                    row_count += 1

            sections.append(msg("parsers.bo_ip_extractor.mop_excel_header") + "\n" + "\n".join(excel_content))
        except Exception as e:
            sections.append(msg("parsers.bo_ip_extractor.mop_excel_error", error=e))

    # 2. Read the GUIDE Word file
    if os.path.exists(guide_docx_path):
        try:
            doc = docx.Document(guide_docx_path)
            guide_content = []
            for p in doc.paragraphs:
                text = normalize_cell_str(p.text)
                if text:
                    guide_content.append(text)

            for t_idx, table in enumerate(doc.tables):
                guide_content.append(msg("parsers.bo_ip_extractor.guide_table_header", index=t_idx))
                for row in table.rows:
                    row_cells = [normalize_cell_str(c.text) for c in row.cells]
                    row_str = " | ".join(c for c in row_cells if c)
                    if row_str.strip():
                        guide_content.append(row_str)

            sections.append(msg("parsers.bo_ip_extractor.guide_docx_header") + "\n" + "\n".join(guide_content))
        except Exception as e:
            sections.append(msg("parsers.bo_ip_extractor.guide_docx_error", error=e))

    return "\n\n".join(sections)


def _clean_thinking_tags(text: str) -> str:
    """Strip <think>...</think> tags if the model returns reasoning tokens"""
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
    Comprehensive, hardened extraction for a Manual BO IP CR package.
    Combines safe Python openpyxl parsing + LangChain DeepSeek + a placeholder filter.
    """
    # 1. Extract metadata from the administrative sheets with Python
    metadata = extract_mop_metadata_sheets(mop_xlsx_path)

    # 2. Prepare context for the LLM to extract CLI commands and semantics
    raw_context = extract_raw_mop_context(mop_xlsx_path, guide_docx_path)
    if not raw_context.strip():
        raise ValueError(msg("parsers.bo_ip_extractor.extraction_failed", mop_path=mop_xlsx_path, guide_path=guide_docx_path))

    llm_client = llm or get_bo_ip_llm()
    parser = JsonOutputParser(pydantic_object=BOIPNormalizedCR)

    prompt_template = ChatPromptTemplate.from_messages([
        (
            "system",
            prompt("bo_ip_cr_extraction_system")
        ),
        ("user", prompt("bo_ip_cr_extraction_user"))
    ])

    cleaner = RunnableLambda(_clean_thinking_tags)
    chain = prompt_template | llm_client | cleaner | parser

    result_dict = chain.invoke({
        "raw_content": raw_context,
        "format_instructions": parser.get_format_instructions(),
    })

    # 3. Sanitize execute_steps in case the output was truncated or has junk steps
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

    # 4. Build the Pydantic object and attach metadata from the administrative sheets
    normalized_cr = BOIPNormalizedCR(**result_dict)
    normalized_cr.affected_nodes = metadata.get("affected_nodes", [])
    normalized_cr.tools = metadata.get("tools", [])
    normalized_cr.executors = metadata.get("executors", [])
    normalized_cr.materials = metadata.get("materials", [])
    normalized_cr.kpi_thresholds = metadata.get("kpi_thresholds", [])
    normalized_cr.raw_mop_path = mop_xlsx_path
    normalized_cr.raw_guide_path = guide_docx_path

    # 4. Extra defense-in-depth layer: scan independently for placeholders with a Python regex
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
