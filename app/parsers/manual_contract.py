"""Versioned Office table contracts shared by intake and BO (no network calls)."""
from __future__ import annotations

import io
import math
import re
import unicodedata
import zipfile
from contextlib import contextmanager
from xml.etree import ElementTree as ET

import openpyxl

from app.text import msg, term, terms

VERSION = "manual-cr-v1"
PARSER_VERSION = "manual-parser/1.0"
MOP_SHEETS = {"mop", "mop info", "affected nodes", "tools", "change executors", "materials & devices",
              "expediency", "check before change", "execute", "check after change", "ip kpi checking"}
NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


class TemplateError(ValueError):
    pass


def mop_structure(book):
    from app.compat.bo_parser import canonical_sheet_key, normalized_label
    sheets = {canonical_sheet_key(s.title): s for s in book}
    required = {"check before change", "execute", "check after change", "affected nodes"}
    missing = sorted(required - sheets.keys())
    for name in sorted(required & sheets.keys() - {"affected nodes"}):
        sheet = sheets[name]
        headers = [[normalized_label(c.value) for c in row] for row in sheet.iter_rows(max_row=min(50, sheet.max_row))]
        if not any(any("lenh thuc hien" in v or "command" in v for v in row)
                   and any("ket qua mong muon" in v or "expected result" in v for v in row) for row in headers):
            missing.append(msg("parsers.manual_contract.missing_command_result_header", sheet=sheet.title))
    return missing


def mop_version(names):
    from app.compat.bo_parser import canonical_sheet_key
    return VERSION if MOP_SHEETS == {canonical_sheet_key(name) for name in names} else "legacy-mop-v1"


def text(value):
    return str(value).strip() if value is not None else ""


def normalize(value):
    value = unicodedata.normalize("NFD", text(value).lower()).replace(term("parsers.manual_contract.dd_char"), "d")
    return " ".join("".join(c for c in value if not unicodedata.combining(c)).split())


JUNOS_RE_PROMPT = re.compile(r"\{(?:master|backup|primary|secondary|linecard)(?::\d+)?\}", re.I)


def value_state(value):
    raw = text(value)
    val = normalize(raw)
    if not raw:
        return "MISSING"
    # `@{name}` is a VIPA run-time variable and `{master}` / `{backup}` the JunOS routing-engine prompt, not placeholders
    # quoted text is literal (e.g. a regex in a JunOS policy), so it is not searched for placeholders
    if (re.search(r"(?<!@)\{[^{}]+\}|<[A-Za-z_][^<>]*>", re.sub(r'"[^"]*"', "", JUNOS_RE_PROMPT.sub("", raw)))
            or re.fullmatch(r"node mang\s*\d+", val)
            or val in {"lenh cau hinh", "lenh kiem tra", "lenh thuc hien",
                       "mong muon ket qua lenh", "ket qua mong muon", "ket qua",
                       "ket qua thuc te", "ok/nok", "node mang thuc hien",
                       "ten dau viec"}
            or val.startswith("nguoi test dien")):
        return "PLACEHOLDER"
    if raw.startswith("="):
        return "UNEVALUATED_FORMULA"
    if val in {"n/a", "na"}:
        return "DECLARED_NOT_APPLICABLE"
    return "EXTRACTED"


def known(value):
    return value_state(value) == "EXTRACTED"


def office_archive(content):
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
        if len(archive.infolist()) > 5000 or sum(i.file_size for i in archive.infolist()) > 80_000_000:
            archive.close()
            raise TemplateError(msg("parsers.manual_contract.office_archive_too_large"))
        return archive
    except zipfile.BadZipFile as exc:
        raise TemplateError(msg("parsers.manual_contract.office_archive_invalid")) from exc


def meaningful_bounds(sheet):
    """Find actual used bounds, ignoring trailing empty formatted cells."""
    last_row = last_column = 0
    for row in sheet.iter_rows():
        for cell in row:
            if cell.value is not None and str(cell.value).strip() != "":
                last_row = max(last_row, cell.row)
                last_column = max(last_column, cell.column)
    return last_row, last_column


@contextmanager
def workbook(content):
    with office_archive(content):
        pass
    try:
        book = openpyxl.load_workbook(io.BytesIO(content), data_only=False)
    except Exception as exc:
        raise TemplateError(msg("parsers.manual_contract.workbook_load_failed")) from exc
    try:
        for sheet in book:
            if sheet.max_row > 5000 or sheet.max_column > 256:
                rows, cols = meaningful_bounds(sheet)
                if rows > 5000 or cols > 256:
                    raise TemplateError(msg("parsers.manual_contract.sheet_too_large", sheet=sheet.title))
        yield book
    finally:
        book.close()


CHECKLIST = {
    "node": tuple(terms("parsers.manual_contract.checklist_node")),
    "step": tuple(terms("parsers.manual_contract.checklist_step")),
    "action": tuple(terms("parsers.manual_contract.checklist_action")),
    "command": tuple(terms("parsers.manual_contract.checklist_command")),
    "expected": tuple(terms("parsers.manual_contract.checklist_expected")),
    "actual": tuple(terms("parsers.manual_contract.checklist_actual")),
    "duration_seconds": tuple(terms("parsers.manual_contract.checklist_duration_seconds")),
}
FORM_TEST = {
    "sequence": tuple(terms("parsers.manual_contract.formtest_sequence")),
    "system": tuple(terms("parsers.manual_contract.formtest_system")),
    "case": tuple(terms("parsers.manual_contract.formtest_case")),
    "purpose": tuple(terms("parsers.manual_contract.formtest_purpose")),
    "method": tuple(terms("parsers.manual_contract.formtest_method")),
    "conditions": tuple(terms("parsers.manual_contract.formtest_conditions")),
    "repeat_count": tuple(terms("parsers.manual_contract.formtest_repeat_count")),
    "interval_minutes": tuple(terms("parsers.manual_contract.formtest_interval_minutes")),
    "expected": tuple(terms("parsers.manual_contract.formtest_expected")),
    "actual": tuple(terms("parsers.manual_contract.formtest_actual")),
    "assessment": tuple(terms("parsers.manual_contract.formtest_assessment")),
    "test_info": tuple(terms("parsers.manual_contract.formtest_test_info")),
    "note": tuple(terms("parsers.manual_contract.formtest_note")),
}
LEGACY_TEST = {
    "sequence": tuple(terms("parsers.manual_contract.legacytest_sequence")),
    "region": tuple(terms("parsers.manual_contract.legacytest_region")),
    "province": tuple(terms("parsers.manual_contract.legacytest_province")),
    "system": tuple(terms("parsers.manual_contract.legacytest_system")),
    "scale": tuple(terms("parsers.manual_contract.legacytest_scale")),
    "service": tuple(terms("parsers.manual_contract.legacytest_service")),
    "conditions": tuple(terms("parsers.manual_contract.legacytest_conditions")),
    "case": tuple(terms("parsers.manual_contract.legacytest_case")),
    "method": tuple(terms("parsers.manual_contract.legacytest_method")),
    "expected": tuple(terms("parsers.manual_contract.legacytest_expected")),
    "actual": tuple(terms("parsers.manual_contract.legacytest_actual")),
    "test_info": tuple(terms("parsers.manual_contract.legacytest_test_info")),
    "note": tuple(terms("parsers.manual_contract.legacytest_note")),
}
PARAMETERS = {
    "parameter": tuple(terms("parsers.manual_contract.parameters_parameter")),
    "description": tuple(terms("parsers.manual_contract.parameters_description")),
    "value": tuple(terms("parsers.manual_contract.parameters_value")),
    "device": tuple(terms("parsers.manual_contract.parameters_device")),
    "basis": tuple(terms("parsers.manual_contract.parameters_basis")),
    "note": tuple(terms("parsers.manual_contract.parameters_note")),
}
GUIDE_FIELDS = {label: (label,) for label in terms("parsers.manual_contract.guide_field_labels")}
GUIDE_REQUIRED_LABEL = term("parsers.manual_contract.guide_required_label")


def match_header(values, spec, required):
    lookup = {normalize(alias): key for key, aliases in spec.items() for alias in aliases}
    columns, duplicates = {}, []
    for column, value in enumerate(values, 1):
        key = lookup.get(normalize(value))
        if key:
            if key in columns:
                duplicates.append(key)
            columns[key] = column
    if not required.issubset(columns):
        return None
    if duplicates:
        raise TemplateError(msg("parsers.manual_contract.duplicate_header", duplicates=", ".join(duplicates)))
    return columns


def find_header(sheet, spec, required):
    for row in sheet.iter_rows(max_row=min(50, sheet.max_row)):
        columns = match_header([c.value for c in row], spec, required)
        if columns:
            return row[0].row, columns
    return None


def table_contract(sheet):
    for purpose, version, spec, required in (
        ("CHECKLIST", VERSION, CHECKLIST, {"node", "command", "expected", "actual"}),
        ("FORM_TEST", VERSION, FORM_TEST, set(FORM_TEST)),
        ("FORM_TEST", "legacy-form-test-v1", LEGACY_TEST, {"case", "method", "expected"}),
    ):
        header = find_header(sheet, spec, required)
        if header:
            return purpose, version, header
    return None


def row_record(sheet, row, columns, required):
    record, sources, states = {}, {}, {}
    for key, col in columns.items():
        cell = sheet.cell(row, col)
        # Only merged spans carry values forward; unrelated blank cells stay missing.
        if cell.value is None:
            for span in sheet.merged_cells.ranges:
                if cell.coordinate in span:
                    cell = sheet.cell(span.min_row, span.min_col)
                    break
        record[key] = text(cell.value)
        sources[key] = f"{sheet.title}!{cell.coordinate}"
        states[key] = value_state(cell.value)
    record.update(source=f"{sheet.title}!{row}", source_refs=sources, field_states=states,
                  missing_fields=[key for key in required if states.get(key) != "EXTRACTED"])
    return record


def parse_tables(content):
    records, warnings, purposes, versions = [], [], set(), set()
    with workbook(content) as book:
        for sheet in book:
            contract = table_contract(sheet)
            if not contract:
                if any(c.value is not None for row in sheet for c in row):
                    warnings.append(msg("parsers.manual_contract.sheet_unrecognized", sheet=sheet.title))
                continue
            purpose, version, (header, columns) = contract
            purposes.add(purpose)
            versions.add(version)
            required = ("node", "command", "expected") if purpose == "CHECKLIST" else ("case", "method", "expected")
            for row in range(header + 1, sheet.max_row + 1):
                if not any(sheet.cell(row, col).value is not None for col in columns.values()):
                    continue
                record = row_record(sheet, row, columns, required)
                record["purpose_type"] = purpose
                record["template_version"] = version
                record["expected_source"] = record["source_refs"].get("expected", "")
                record["actual_source"] = record["source_refs"].get("actual", "")
                record["expected_state"] = "EXTRACTED" if known(record.get("expected")) else "UNKNOWN"
                record["actual_state"] = "EXTRACTED" if known(record.get("actual")) else "UNKNOWN"
                record["status"] = "UNVERIFIED" if known(record.get("actual")) else "NOT_RUN"
                record["test_phase"] = "UNKNOWN"  # A shared post-change/rollback form does not establish the actual phase.
                for key in ("repeat_count", "interval_minutes"):
                    if key in record and known(record[key]):
                        try:
                            number = float(record[key])
                            if not math.isfinite(number) or number < (1 if key == "repeat_count" else 0) or (key == "repeat_count" and not number.is_integer()):
                                raise ValueError
                        except ValueError:
                            record["field_states"][key] = "INVALID"
                            record["missing_fields"].append(key)
                records.append(record)
    if len(purposes) > 1:
        raise TemplateError(msg("parsers.manual_contract.multiple_form_types"))
    return {"records": records, "warnings": warnings, "purpose": next(iter(purposes), "UNKNOWN"),
            "template_version": next(iter(versions)) if len(versions) == 1 else "MIXED"}


def docx_tables(content):
    try:
        with office_archive(content) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
            images = sum(name.startswith("word/media/") for name in archive.namelist())
    except (KeyError, ET.ParseError) as exc:
        raise TemplateError(msg("parsers.manual_contract.docx_invalid")) from exc
    tables = []
    for table in root.findall(".//w:tbl", NS):
        rows = []
        for row in table.findall("w:tr", NS):
            cells = []
            for cell in row.findall("w:tc", NS):
                value = "\n".join("".join(t.text or "" for t in p.findall(".//w:t", NS)) for p in cell.findall(".//w:p", NS))
                span = cell.find("w:tcPr/w:gridSpan", NS)
                cells.extend([value] * (int(span.get("{" + NS["w"] + "}val", "1")) if span is not None else 1))
            rows.append(cells)
        tables.append(rows)
    return tables, images


def parse_guide(content):
    tables, images = docx_tables(content)
    parameters, fields = [], {label: [] for label in GUIDE_FIELDS}
    recognized = False
    for ti, table in enumerate(tables, 1):
        for ri, row in enumerate(table, 1):
            columns = match_header(row, PARAMETERS, {"parameter", "value", "device", "basis"})
            guide_columns = match_header(row, GUIDE_FIELDS, {GUIDE_REQUIRED_LABEL})
            if columns:
                recognized = True
                for dri, values in enumerate(table[ri:], ri + 1):
                    if not any(text(v) for v in values):
                        continue
                    record = {k: text(values[c - 1]) if c <= len(values) else "" for k, c in columns.items()}
                    record["source_refs"] = {k: f"Table {ti}!R{dri}C{c}" for k, c in columns.items()}
                    record["field_states"] = {k: value_state(record[k]) for k in columns}
                    record["missing_fields"] = [k for k in ("parameter", "value", "device", "basis") if not known(record.get(k))]
                    parameters.append(record)
                break
            if guide_columns:
                recognized = True
                for label, column in guide_columns.items():
                    for dri, values in enumerate(table[ri:], ri + 1):
                        if column <= len(values) and text(values[column - 1]):
                            fields[label].append({"value": text(values[column - 1]), "source": f"Table {ti}!R{dri}C{column}"})
                break
    guide_fields = []
    for label, occurrences in fields.items():
        values = list(dict.fromkeys(o["value"] for o in occurrences))
        state = "UNKNOWN" if not values else "PLACEHOLDER" if any(not known(v) for v in values) else "EXTRACTED" if len(values) == 1 else "CONFLICTING"
        guide_fields.append({"label": label, "value": "\n\n".join(values), "state": state,
                             "occurrences": occurrences, "source_refs": [o["source"] for o in occurrences]})
    return {"parameters": parameters, "guide_fields": guide_fields, "recognized": recognized,
            "image_count": images, "template_version": VERSION if parameters else "legacy-guide-v1"}
