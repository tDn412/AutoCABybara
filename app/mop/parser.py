import io
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Optional
from .models import MOPBundle, MOPStep, MOPStepType


class MOPParser:
    """
    Parser for MOP documents supporting:
    1. Structured Text / Markdown
    2. Word DOCX (via built-in zipfile & XML extraction)
    3. Excel XLSX (via built-in zipfile & XML extraction)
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

    def parse_docx(self, file_bytes: bytes, mop_id: str = "MOP-DOCX") -> MOPBundle:
        """Parses DOCX archive extracting paragraphs and tables."""
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as docx_zip:
                xml_content = docx_zip.read("word/document.xml")
        except Exception as e:
            return self.parse_text(f"Error reading docx: {e}", mop_id=mop_id)

        root = ET.fromstring(xml_content)
        paragraphs = []
        for p in root.findall(".//w:p", self.W_NS):
            texts = [node.text for node in p.findall(".//w:t", self.W_NS) if node.text]
            if texts:
                paragraphs.append("".join(texts))

        full_text = "\n".join(paragraphs)
        return self.parse_text(full_text, mop_id=mop_id)

    def parse_xlsx(self, file_bytes: bytes, mop_id: str = "MOP-XLSX") -> list[MOPStep]:
        """Parses XLSX checklist into MOP steps."""
        steps: list[MOPStep] = []
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as xlsx_zip:
                # 1. Read shared strings
                shared_strings = []
                if "xl/sharedStrings.xml" in xlsx_zip.namelist():
                    ss_root = ET.fromstring(xlsx_zip.read("xl/sharedStrings.xml"))
                    for si in ss_root.findall(".//ss:si", self.SS_NS):
                        t_nodes = [t.text for t in si.findall(".//ss:t", self.SS_NS) if t.text]
                        shared_strings.append("".join(t_nodes))

                # 2. Read sheet1
                sheet_root = ET.fromstring(xlsx_zip.read("xl/worksheets/sheet1.xml"))
                rows = sheet_root.findall(".//ss:row", self.SS_NS)

                counter = 1
                for row in rows:
                    cells = row.findall("./ss:c", self.SS_NS)
                    row_texts = []
                    for c in cells:
                        v = c.find("./ss:v", self.SS_NS)
                        if v is not None and v.text is not None:
                            val = v.text
                            # Check if string index
                            if c.attrib.get("t") == "s" and val.isdigit() and int(val) < len(shared_strings):
                                row_texts.append(shared_strings[int(val)])
                            else:
                                row_texts.append(val)
                    if row_texts:
                        joined = " | ".join(row_texts)
                        steps.append(
                            MOPStep(
                                step_no=counter,
                                step_type=MOPStepType.PRE_CHECK,
                                title=joined,
                            )
                        )
                        counter += 1
        except Exception:
            pass

        return steps
