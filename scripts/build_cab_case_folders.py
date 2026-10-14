#!/usr/bin/env python3
"""Build two sample CR folders (MOP/GUIDE/Checklist/Formtest) from templates/cr_package_manual.

CR_CASE_FOLDER_OK_01   - clean MOP: checks, change, rollback, after-checks.
CR_CASE_FOLDER_FAIL_02 - reload without isolation, write command in a check phase, <IP> placeholder, no rollback.
Output goes to ../cab-assistant/ (same place as the real sample CRs); run /api/sync afterwards.
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT.parent / "templates" / "cr_package_manual"
OUT = ROOT.parent / "cab-assistant"

N, IP = "HNI-AGG01", "10.10.2.1"
CASES = {
    "CR_CASE_FOLDER_OK_01": {
        "title": "VNM.BO.IP.HNI.AGG.ADD VLAN 702 TO HNI-AGG01",
        "before": [(N, "Kiểm tra cổng", "show interface brief", "UP/UP"), (N, "Kiểm tra BGP", "show bgp summary", "Established")],
        "change": [(N, "Tạo VLAN 702", "vlan 702", "Tạo được VLAN", "undo vlan 702", "Xóa được VLAN"),
                   (N, "Vào interface Vlan702", "interface Vlan702", "Vào được interface", "undo interface Vlan702", "Xóa được interface")],
        "after": [(N, "Kiểm tra cổng", "show interface brief", "UP/UP"), (N, "Kiểm tra BGP", "show bgp summary", "Established")],
    },
    "CR_CASE_FOLDER_FAIL_02": {
        "title": "VNM.BO.IP.HNI.AGG.RELOAD HNI-AGG01 AND ADD ROUTE",
        "before": [(N, "Kiểm tra cổng", "show interface brief", "UP/UP"), (N, "Tắt cổng uplink", "shutdown", "Cổng down")],
        "change": [(N, "Thêm route tĩnh", "ip route-static <IP> 255.255.255.0 10.10.1.1", "Thêm được route", "N/A", "N/A"),
                   (N, "Khởi động lại thiết bị", "reload", "Thiết bị khởi động lại", "N/A", "N/A")],
        "after": [(N, "Kiểm tra cổng", "show interface brief", "UP/UP")],
    },
}


def clear(ws, min_row, min_col=1):
    for merged in [m for m in ws.merged_cells.ranges if m.max_row >= min_row]:
        ws.unmerge_cells(str(merged))
    for row in ws.iter_rows(min_row=min_row, max_row=ws.max_row):
        for cell in row:
            if cell.column >= min_col:
                cell.value = None


def fill(path, spec):
    wb = load_workbook(path)
    info = wb["MOP info"]
    for cell in ("E4", "F4", "H4"):
        info[cell] = spec["title"]
    nodes = wb["Affected Nodes "]
    clear(nodes, 4, 3)
    nodes["C4"] = nodes["E4"] = f"{N} - {IP}"
    nodes["D4"] = nodes["F4"] = "KV1"

    before = wb["Check Before Change"]
    clear(before, 3)
    for i, (node, action, cmd, expected) in enumerate(spec["before"]):
        r = 5 + i
        before[f"A{r}"], before[f"B{r}"], before[f"C{r}"] = i + 1, node, "Healthcheck"
        before[f"D{r}"], before[f"E{r}"], before[f"G{r}"], before[f"H{r}"] = action, cmd, expected, 60

    execute = wb["Execute"]
    clear(execute, 4)
    execute["A4"] = "Cấu hình trên " + N
    for i, (node, action, cmd, expected, rb_cmd, rb_expected) in enumerate(spec["change"]):
        r = 5 + i
        execute[f"B{r}"], execute[f"C{r}"], execute[f"D{r}"] = node, "Thay đổi", action
        execute[f"E{r}"], execute[f"F{r}"], execute[f"G{r}"] = cmd, expected, 30
        execute[f"K{r}"], execute[f"L{r}"], execute[f"M{r}"], execute[f"N{r}"] = action + " (rollback)", rb_cmd, rb_expected, 30

    after = wb["Check After Change"]
    clear(after, 3)
    for i, (node, action, cmd, expected) in enumerate(spec["after"]):
        r = 4 + i
        after[f"A{r}"], after[f"B{r}"], after[f"C{r}"] = i + 1, node, "Healthcheck"
        after[f"D{r}"], after[f"E{r}"], after[f"G{r}"], after[f"H{r}"] = action, cmd, expected, 60
    wb.save(path)


def main():
    for cr_id, spec in CASES.items():
        folder = OUT / cr_id
        folder.mkdir(parents=True, exist_ok=True)
        number = int(hashlib.sha256(cr_id.encode()).hexdigest()[:6], 16) % 900000 + 100000
        files = {"Form file MOP.xlsx": f"{number}_{spec['title']}.xlsx",
                 "Form file  GUIDE.docx": f"{number + 1}_{spec['title']}.GUIDE.docx",
                 "Form file Checklist.xlsx": f"{number + 2}_Checklist.xlsx",
                 "Form file Formtest.xlsx": f"{number + 3}_{spec['title']}.Formtest.xlsx"}
        for source, target in files.items():
            shutil.copy(TEMPLATES / source, folder / target)
        fill(folder / files["Form file MOP.xlsx"], spec)
        (folder / "cr_meta.json").write_text(json.dumps(
            {"title": spec["title"], "creator": "namnv80", "cab_user": "huycd", "unit": "BOIP · TT VHKTTC", "scope": "IP", "cr_type": "Normal"},
            ensure_ascii=False, indent=1), encoding="utf-8")
        print("built", folder)


if __name__ == "__main__":
    sys.exit(main())
