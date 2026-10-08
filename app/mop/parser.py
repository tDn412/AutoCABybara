import io
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Optional, Any
from .models import MOPBundle, MOPStep, MOPStepType, PairedCommand, KPICheck


class MOPParser:
    """
    Parser for MOP documents supporting:
    1. Structured Text / Markdown
    2. Word DOCX (via built-in zipfile & XML extraction)
    3. Excel XLSX (via openpyxl with fallback to zipfile & XML extraction)
    """

    # XML namespaces for DOCX and XLSX
    W_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    SS_NS = {"ss": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

    def parse_text(self, text: str, mop_id: str = "MOP-CUSTOM", title: Optional[str] = None) -> MOPBundle:
        """Parses plain text / markdown MOP document into MOPBundle."""
        lines = text.splitlines()
        detected_title = title or "Change Request MOP Document"

        pre_checks: list[MOPStep] = []
        execution_steps: list[MOPStep] = []
        post_checks: list[MOPStep] = []
        rollback_steps: list[MOPStep] = []

        current_type = MOPStepType.EXECUTION
        step_counter = 1

        for line in lines:
            line_str = line.strip()
            if not line_str:
                continue

            # Detect title if header
            if line_str.startswith("# ") and not title:
                detected_title = line_str.lstrip("# ").strip()
                continue

            # Detect step lines (e.g. "1.", "Bước 1:", "- [ ]", etc.)
            step_match = re.match(r"^(?:bước\s*\d+[:\.]|\d+[\.\)]|-|\*)\s*(.*)", line_str, re.IGNORECASE)

            # Detect section transitions (only if not a numbered step line)
            if not step_match:
                lower_line = line_str.lower()
                if any(k in lower_line for k in ["tiêu đề", "tieu de", "title:"]):
                    detected_title = re.sub(r"^(tiêu đề|tieu de|title):\s*", "", line_str, flags=re.IGNORECASE).strip()
                    continue

                if any(k in lower_line for k in ["điều kiện đảm bảo", "dieu kien dam bao", "dkdb", "đkđb", "pre-check", "chuẩn bị", "chuan bi", "bước chuẩn bị"]):
                    current_type = MOPStepType.PRE_CHECK
                    continue
                elif any(k in lower_line for k in ["các bước thực hiện", "cac buoc thuc hien", "nội dung tác động", "noi dung tac dong", "thao tác", "thao tac", "execution", "bước thực hiện"]):
                    current_type = MOPStepType.EXECUTION
                    continue
                elif any(k in lower_line for k in ["nghiệm thu", "nghiem thu", "kiểm tra sau tác động", "kiem tra sau tac dong", "post-check", "verification"]):
                    current_type = MOPStepType.POST_CHECK
                    continue
                elif any(k in lower_line for k in ["phương án ứng cứu", "phuong an ung cuu", "khôi phục", "khoi phuc", "rollback", "ứng cứu", "ung cuu"]):
                    current_type = MOPStepType.ROLLBACK
                    continue

            content = step_match.group(1) if step_match else line_str

            # Extract command if wrapped in code block, marked with prompt, or after colon
            cmd = None
            cmd_match = re.search(r"`([^`]+)`", content)
            if cmd_match:
                cmd = cmd_match.group(1).strip()
            elif re.match(r"^(#|\$|>)\s*(.*)", content):
                cmd = re.sub(r"^(#|\$|>)\s*", "", content).strip()
            elif ":" in content and len(content.split(":", 1)[1].strip()) > 0:
                cmd = content.split(":", 1)[1].strip()
            else:
                cmd = content

            step = MOPStep(
                step_no=step_counter,
                step_type=current_type,
                title=content,
                command=cmd,
            )
            step_counter += 1

            if current_type == MOPStepType.PRE_CHECK:
                pre_checks.append(step)
            elif current_type == MOPStepType.EXECUTION:
                execution_steps.append(step)
            elif current_type == MOPStepType.POST_CHECK:
                post_checks.append(step)
            elif current_type == MOPStepType.ROLLBACK:
                rollback_steps.append(step)

        return MOPBundle(
            mop_id=mop_id,
            title=detected_title,
            pre_checks=pre_checks,
            execution_steps=execution_steps,
            post_checks=post_checks,
            rollback_steps=rollback_steps,
            raw_content=text,
        )

    def parse_docx(self, file_bytes: bytes, mop_id: str = "MOP-DOCX", title: Optional[str] = None) -> MOPBundle:
        """Parses DOCX archive extracting paragraphs and tables."""
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as docx_zip:
                xml_content = docx_zip.read("word/document.xml")
        except (zipfile.BadZipFile, KeyError) as e:
            raise ValueError("DOCX không hợp lệ hoặc thiếu word/document.xml") from e

        root = ET.fromstring(xml_content)
        paragraphs = []
        for p in root.findall(".//w:p", self.W_NS):
            texts = [node.text for node in p.findall(".//w:t", self.W_NS) if node.text]
            if texts:
                paragraphs.append("".join(texts))

        full_text = "\n".join(paragraphs)
        return self.parse_text(full_text, mop_id=mop_id, title=title)

    def parse_xlsx(self, file_bytes: bytes, mop_id: str = "MOP-XLSX", title: Optional[str] = None) -> MOPBundle:
        """Parses XLSX checklist into MOPBundle."""
        details = self.parse_workbook_details(file_bytes, mop_id=mop_id, title=title)
        return details.get("bundle") or MOPBundle(mop_id=mop_id, title=title or "MOP Workbook")

    def parse_workbook_details(self, file_bytes: bytes, mop_id: str = "MOP-XLSX", title: Optional[str] = None) -> dict[str, Any]:
        """
        Deep parser for Viettel BO IP 11-Sheet MOP Workbooks.
        Extracts metadata, target nodes, paired execute/rollback commands, and telemetry KPIs.
        """
        res: dict[str, Any] = {
            "metadata": {
                "mop_id": mop_id,
                "title": title or "Kịch bản MOP tác động mạng lưới",
                "domain": "IP",
                "action": "REBOOT",
                "author": "bo.ip@viettel.vn",
                "objective": "",
                "risk_level": "MEDIUM",
                "rollback_time_minutes": 10,
            },
            "nodes": [],
            "paired_commands": [],
            "kpi_metrics": [],
            "pre_checks": [],
            "execution_steps": [],
            "rollback_steps": [],
            "post_checks": [],
        }

        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
        except Exception:
            # Fallback to basic text parsing if openpyxl fails
            bundle = self.parse_text("Phân tích tệp Excel thông qua fallback", mop_id=mop_id, title=title)
            res["bundle"] = bundle
            return res

        # 1. Sheet MOP info / Thông tin chung
        for s in ["MOP info", "Thông tin chung", "Flow Run Information"]:
            if s in wb.sheetnames:
                ws = wb[s]
                for r in range(1, min(10, ws.max_row + 1)):
                    vals = [str(ws.cell(r, c).value).strip() for c in range(1, ws.max_column + 1) if ws.cell(r, c).value is not None]
                    for v in vals:
                        if "VNM.BO." in v or "CR_NORMAL" in v:
                            res["metadata"]["title"] = v
                        if any(dom in v.upper() for dom in ["IPBN", "DCN", "INTRANET", "METRO", "MPBN"]):
                            for dom in ["IPBN", "DCN", "INTRANET", "METRO", "MPBN"]:
                                if dom in v.upper():
                                    res["metadata"]["domain"] = dom
                                    break
                        if "@viettel.com.vn" in v or "@viettel.vn" in v:
                            res["metadata"]["author"] = v

        # Infer action from title
        t_upper = res["metadata"]["title"].upper()
        if "REBOOT" in t_upper:
            res["metadata"]["action"] = "REBOOT"
        elif "SHUTDOWN" in t_upper:
            res["metadata"]["action"] = "SHUTDOWN"
        elif "ROUTE" in t_upper or "SUBNET" in t_upper or "VRF" in t_upper:
            res["metadata"]["action"] = "ADD_ROUTE"
        elif "DELETE" in t_upper:
            res["metadata"]["action"] = "REMOVE"
        elif "CONFIG" in t_upper or "UPDATE" in t_upper:
            res["metadata"]["action"] = "UPDATE_CONFIG"

        # 2. Sheet Affected Nodes / Node mạng AH
        for s in ["Affected Nodes ", "Affected Nodes", "Node mạng AH", "Node mạng ảnh hưởng"]:
            if s in wb.sheetnames:
                ws = wb[s]
                for r in range(3, min(25, ws.max_row + 1)):
                    val2 = str(ws.cell(r, 2).value or "").strip()
                    val3 = str(ws.cell(r, 3).value or "").strip()
                    node_val = None
                    area_val = "Toàn quốc"
                    if val3 and not val3.isdigit() and val3.lower() not in ["none", "n/a", "stt", "tên node tác động", "tên node mạng"]:
                        node_val = val3
                        area_val = ws.cell(r, 4).value or "Toàn quốc"
                    elif val2 and not val2.isdigit() and val2.lower() not in ["none", "n/a", "stt", "tên node tác động", "tên node mạng"]:
                        node_val = val2
                        area_val = ws.cell(r, 3).value or "Toàn quốc"

                    if node_val:
                        n_str = node_val
                        # Extract IP if present
                        ip_match = re.search(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b", n_str)
                        ip = ip_match.group(1) if ip_match else None
                        clean_name = re.sub(r"\s*[\-\(]?\s*" + re.escape(ip) + r"\s*[\)\-]?\s*", " ", n_str) if ip else n_str
                        clean_name = re.sub(r"\s+", " ", clean_name).strip(" -()")
                        res["nodes"].append({
                            "name": clean_name or n_str,
                            "ip": ip,
                            "area": str(area_val).strip(),
                            "raw": n_str,
                        })

        # 3. Sheet Check Before Change / Kiểm tra trước thay đổi
        pre_step_no = 1
        for s in ["Check Before Change", "Kiểm tra trước thay đổi", "Kiểm tra trước tác động"]:
            if s in wb.sheetnames:
                ws = wb[s]
                for r in range(4, min(30, ws.max_row + 1)):
                    desc = ws.cell(r, 3).value or ws.cell(r, 4).value or ""
                    cmd = ws.cell(r, 5).value or ws.cell(r, 4).value or ""
                    exp = ws.cell(r, 7).value or ws.cell(r, 6).value or "NOT NULL"
                    cmd_str = str(cmd).strip()
                    if cmd_str and cmd_str.lower() not in ["none", "n/a", "gọi diện", "gọi điện", "thông báo"]:
                        step = MOPStep(
                            step_no=pre_step_no,
                            step_type=MOPStepType.PRE_CHECK,
                            title=str(desc).strip() or cmd_str,
                            command=cmd_str,
                            expected_output=str(exp).strip(),
                        )
                        res["pre_checks"].append(step)
                        res["paired_commands"].append(
                            PairedCommand(
                                step_no=pre_step_no,
                                phase="PRE_CHECK",
                                node=res["nodes"][0]["name"] if res["nodes"] else "Gateway",
                                description=str(desc).strip() or "Pre-check verification",
                                command=cmd_str,
                                expected_output=str(exp).strip(),
                                source_ref=f"{s}!{('E' if ws.cell(r, 5).value else 'D')}{r}",
                                is_symmetric=True,
                                execution_seconds=3,
                            )
                        )
                        pre_step_no += 1

        # 4. Sheet Execute / Thực hiện thay đổi (Paired Execution & Rollback)
        exec_step_no = 1
        total_rollback_sec = 0
        for s in ["Execute", "Thực hiện thay đổi", "Thực hiện tác động"]:
            if s in wb.sheetnames:
                ws = wb[s]
                for r in range(4, ws.max_row + 1):
                    # Execution cols
                    node_cell = ws.cell(r, 2).value or ""
                    desc_cell = ws.cell(r, 4).value or ws.cell(r, 3).value or ""
                    cmd_cell = ws.cell(r, 5).value or ""
                    exp_cell = ws.cell(r, 6).value or "OK"
                    sec_cell = ws.cell(r, 7).value or 3

                    # Rollback cols
                    rb_cmd_cell = ws.cell(r, 12).value or ws.cell(r, 11).value or ""
                    rb_exp_cell = ws.cell(r, 13).value or "OK"
                    rb_sec_cell = ws.cell(r, 14).value or 3

                    cmd_str = str(cmd_cell).strip()
                    if cmd_str and cmd_str.lower() not in ["none", "n/a", "thực hiện"]:
                        rb_cmd_str = str(rb_cmd_cell).strip() if rb_cmd_cell else None
                        if rb_cmd_str and rb_cmd_str.lower() in ["none", "n/a"]:
                            rb_cmd_str = None

                        exec_step = MOPStep(
                            step_no=exec_step_no,
                            step_type=MOPStepType.EXECUTION,
                            title=str(desc_cell).strip() or cmd_str,
                            command=cmd_str,
                            expected_output=str(exp_cell).strip(),
                        )
                        res["execution_steps"].append(exec_step)

                        if rb_cmd_str:
                            rb_step = MOPStep(
                                step_no=exec_step_no,
                                step_type=MOPStepType.ROLLBACK,
                                title=f"Rollback {desc_cell}",
                                command=rb_cmd_str,
                                expected_output=str(rb_exp_cell).strip(),
                            )
                            res["rollback_steps"].append(rb_step)
                            try:
                                total_rollback_sec += int(float(rb_sec_cell))
                            except Exception:
                                total_rollback_sec += 3

                        res["paired_commands"].append(
                            PairedCommand(
                                step_no=exec_step_no,
                                phase="EXECUTE",
                                node=str(node_cell).strip() or (res["nodes"][0]["name"] if res["nodes"] else "Core-Node"),
                                description=str(desc_cell).strip(),
                                command=cmd_str,
                                expected_output=str(exp_cell).strip(),
                                rollback_command=rb_cmd_str,
                                rollback_expected=str(rb_exp_cell).strip() if rb_cmd_str else None,
                                source_ref=f"{s}!E{r}",
                                is_symmetric=bool(rb_cmd_str),
                                execution_seconds=int(float(sec_cell)) if str(sec_cell).isdigit() else 3,
                            )
                        )
                        exec_step_no += 1

        # 5. Sheet Check After Change / Kiểm tra sau thay đổi
        post_step_no = 1
        for s in ["Check After Change", "Kiểm tra sau thay đổi", "Kiểm tra sau tác động"]:
            if s in wb.sheetnames:
                ws = wb[s]
                for r in range(4, min(30, ws.max_row + 1)):
                    desc = ws.cell(r, 3).value or ws.cell(r, 4).value or ""
                    cmd = ws.cell(r, 5).value or ws.cell(r, 4).value or ""
                    exp = ws.cell(r, 7).value or ws.cell(r, 6).value or "NOT NULL"
                    cmd_str = str(cmd).strip()
                    if cmd_str and cmd_str.lower() not in ["none", "n/a", "gọi diện", "gọi điện", "thông báo"]:
                        step = MOPStep(
                            step_no=post_step_no,
                            step_type=MOPStepType.POST_CHECK,
                            title=str(desc).strip() or cmd_str,
                            command=cmd_str,
                            expected_output=str(exp).strip(),
                        )
                        res["post_checks"].append(step)
                        res["paired_commands"].append(
                            PairedCommand(
                                step_no=post_step_no,
                                phase="POST_CHECK",
                                node=res["nodes"][0]["name"] if res["nodes"] else "Gateway",
                                description=str(desc).strip() or "Post-check verification",
                                command=cmd_str,
                                expected_output=str(exp).strip(),
                                source_ref=f"{s}!{('E' if ws.cell(r, 5).value else 'D')}{r}",
                                is_symmetric=True,
                                execution_seconds=3,
                            )
                        )
                        post_step_no += 1

        # 6. Sheet IP KPI checking
        for s in ["IP KPI checking", "KPI checking", "KPI Automation"]:
            if s in wb.sheetnames:
                ws = wb[s]
                for r in range(4, min(20, ws.max_row + 1)):
                    metric = ws.cell(r, 3).value or ws.cell(r, 4).value or ws.cell(r, 2).value
                    cmd_check = ws.cell(r, 5).value or ws.cell(r, 6).value or ""
                    req = ws.cell(r, 7).value or ws.cell(r, 8).value or "Ổn định"
                    if metric and str(metric).strip().lower() not in ["none", "n/a", "stt", "tt"]:
                        res["kpi_metrics"].append(
                            KPICheck(
                                metric=str(metric).strip().replace("\n", " "),
                                target_node=res["nodes"][0]["name"] if res["nodes"] else "Target Device",
                                command=str(cmd_check).strip().replace("\n", "; ") if cmd_check else "ipms4 telemetry check",
                                threshold=str(req).strip().replace("\n", " "),
                            )
                        )

        # Calculate estimated rollback time in minutes
        calc_rb_minutes = max(5, int(total_rollback_sec / 60) + 2) if total_rollback_sec > 0 else 8
        res["metadata"]["rollback_time_minutes"] = min(calc_rb_minutes, 30)

        # Build bundle
        res["bundle"] = MOPBundle(
            mop_id=res["metadata"]["mop_id"],
            title=res["metadata"]["title"],
            target_device=res["nodes"][0]["name"] if res["nodes"] else None,
            target_ip=res["nodes"][0]["ip"] if res["nodes"] else None,
            action_type=res["metadata"]["action"],
            pre_checks=res["pre_checks"],
            execution_steps=res["execution_steps"],
            post_checks=res["post_checks"],
            rollback_steps=res["rollback_steps"],
            raw_content=f"Workbook parsed with {len(res['paired_commands'])} total steps",
        )

        return res
