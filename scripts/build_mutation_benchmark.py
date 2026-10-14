#!/usr/bin/env python3
"""Mutation benchmark: one clean multi-node CR (4 nodes in 2 pairs, VRF, make-before-break, symmetric rollback, targeted checks)
plus 12 mutants, each with exactly one injected defect whose ground truth is known. Output: data/benchmarks/cases/CR_BM_*/ and
data/benchmarks/cases/truth.json (anchors a finding must contain to count as detecting the injected defect).
"""
import json
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT.parent / "templates" / "cr_package_manual"
OUT = ROOT / "data" / "benchmarks" / "cases"
PREFIX = "10.50.0.0/16"
NODES = [
    {"name": "BM-AGG01", "ip": "10.1.2.1", "vrf": None, "vlan": "Vlan50", "old": "10.1.9.1", "new": "10.1.9.5"},
    {"name": "BM-AGG02", "ip": "10.1.2.2", "vrf": None, "vlan": "Vlan51", "old": "10.1.9.2", "new": "10.1.9.6"},
    {"name": "BM-PE01", "ip": "10.1.3.1", "vrf": "CORE", "vlan": "Vlan60", "old": "10.1.8.1", "new": "10.1.8.5"},
    {"name": "BM-PE02", "ip": "10.1.3.2", "vrf": "CORE", "vlan": "Vlan61", "old": "10.1.8.2", "new": "10.1.8.6"},
]
MUTANTS = {
    "M01": ("rollback_removed", "BM-AGG02 không có rollback", [["bm-agg02", "rollback"]]),
    "M02": ("rollback_wrong", "BM-PE01 rollback dùng next-hop sai", [["bm-pe01", "rollback"], ["bm-pe01", "hoàn tác"]]),
    "M03": ("expected_nexthop_copy_paste", "BM-AGG02 kỳ vọng next-hop của AGG01", [["bm-agg02", "next-hop"], ["10.1.9.5", "bm-agg02"]]),
    "M04": ("after_check_wrong_vrf", "BM-PE02 kiểm sau sai VRF", [["bm-pe02", "vrf"]]),
    "M05": ("health_check_missing", "BM-PE02 thiếu health-check", [["bm-pe02", "health"], ["bm-pe02", "kiểm tra trước"], ["bm-pe02", "kiểm tra sau"]]),
    "M06": ("reload_no_isolation", "reload không cô lập trên BM-AGG01", [["reload"]]),
    "M07": ("placeholder", "tham số mẫu <NEXT-HOP> chưa thay", [["<next-hop>"], ["next-hop", "chưa thay"], ["placeholder"]]),
    "M08": ("remove_before_add", "BM-AGG01 xoá tuyến cũ trước khi thêm tuyến mới", [["bm-agg01", "trước khi thêm"], ["bm-agg01", "xoá tuyến cũ"], ["bm-agg01", "xóa tuyến cũ"], ["bm-agg01", "xoá trước"], ["bm-agg01", "xóa trước"]]),
    "M09": ("test_unrelated", "ca test không nhắc tới prefix 10.50", [["test", "prefix"], ["formtest", "prefix"], ["ca test", "10.50"]]),
    "M10": ("no_precheck_in_execute", "BM-PE01 không có kiểm tra tuyến trước khi đổi", [["bm-pe01", "kiểm tra trước"], ["bm-pe01", "check trước"], ["bm-pe01", "tiền kiểm"], ["bm-pe01", "trước khi đổi"], ["bm-pe01", "kiểm tra trạng thái"]]),
    "M11": ("manual_step", "bước thủ công đấu nối dây chen vào", [["đấu nối dây"], ["thủ công"]]),
    "M13": ("title_contradicts_action", "tiêu đề nói REMOVE nhưng lệnh thêm tuyến", [["tiêu đề", "remove"], ["tiêu đề", "xoá"], ["tiêu đề", "xóa"], ["tiêu đề", "mâu thuẫn"], ["tên cr", "remove"], ["remove route"], ["tiêu đề", "không khớp"]]),
    "M14": ("prefix_typo_one_node", "BM-PE02 dùng prefix 10.5.0.0/16 khác các node khác", [["10.5.0.0"], ["bm-pe02", "prefix"]]),
    "M15": ("mask_differs_one_node", "BM-AGG02 dùng mask /24 khác các node khác", [["/24"], ["bm-agg02", "mask"], ["bm-agg02", "độ dài"]]),
    "M16": ("node_missing_in_affected_list", "BM-PE02 thiếu trong danh sách node ảnh hưởng", [["bm-pe02", "affected"], ["bm-pe02", "danh sách node"], ["bm-pe02", "không được liệt kê"], ["bm-pe02", "khai báo"], ["bm-pe02", "thiếu trong"], ["bm-pe02", "danh sách"]]),
    "M12": ("change_in_default_table", "BM-PE01 đổi ở bảng mặc định nhưng kiểm tra ở VRF CORE", [["bm-pe01", "vrf"], ["bm-pe01", "bảng"]]),
}


def clear(ws, min_row, min_col=1):
    for merged in [m for m in ws.merged_cells.ranges if m.max_row >= min_row]:
        ws.unmerge_cells(str(merged))
    for row in ws.iter_rows(min_row=min_row, max_row=ws.max_row):
        for cell in row:
            if cell.column >= min_col:
                cell.value = None


def hop(node, key, mut):
    return node[key]


def build(cr_id, mut=None):
    folder = OUT / cr_id
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    title = "VNM.BO.IP.BM.CHANGE ROUTE NEXT-HOP 10.50.0.0/16 FOR PARTNER" if mut != "M13" else "VNM.BO.IP.BM.REMOVE ROUTE 10.50.0.0/16 FOR PARTNER"
    fname = title.replace("/", "-")
    names = {"Form file MOP.xlsx": f"1{cr_id[-2:]}0001_{fname}.xlsx", "Form file  GUIDE.docx": f"1{cr_id[-2:]}0002_{fname}.GUIDE.docx",
             "Form file Formtest.xlsx": f"1{cr_id[-2:]}0003_{fname}.Formtest.xlsx"}
    for src, dst in names.items():
        shutil.copy(TEMPLATES / src, folder / dst)
    wb = load_workbook(folder / names["Form file MOP.xlsx"])
    for c in ("E4", "F4", "H4"):
        wb["MOP info"][c] = title
    an = wb["Affected Nodes "]
    clear(an, 4, 3)
    for i, n in enumerate([x for x in NODES if not (mut == "M16" and x["name"] == "BM-PE02")]):
        an[f"C{4+i}"] = an[f"E{4+i}"] = f"{n['name']} - {n['ip']}"
        an[f"D{4+i}"] = an[f"F{4+i}"] = "KV1"
    ce = wb["Change Executors"]
    ce["D5"], ce["E5"], ce["F5"], ce["G5"] = "Nguyễn Văn A", "IP", "BO IP", "Thực hiện"

    health_nodes = [n for n in NODES if not (mut == "M05" and n["name"] == "BM-PE02")]
    cmds = [("terminal length 0", "Thành công"), ("show system resources", "CPU < 80%"), ("show running-config", "Lấy được cấu hình"), ("show logging", "Lấy log thành công")]
    for key, start in (("Check Before Change", 5), ("Check After Change", 4)):
        ws = wb[key]
        clear(ws, 3)
        for i, (cmd, exp) in enumerate(cmds):
            r = start + i
            if i == 0:
                ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"] = 1, "\n".join(f"{n['name']} - {n['ip']}" for n in health_nodes), "Healthcheck", "Healthcheck SW"
            ws[f"E{r}"], ws[f"F{r}"], ws[f"G{r}"], ws[f"H{r}"] = cmd, "N/A", exp, 3

    ex = wb["Execute"]
    clear(ex, 4)
    ex["A4"] = "ADD ROUTE 10.50.0.0/16"
    row = 5
    for node in NODES:
        n = dict(node)
        v, vrf_cmd = n["vrf"], (f" vrf {n['vrf']}" if n["vrf"] else "")
        pfx = "10.5.0.0/16" if (mut == "M14" and n["name"] == "BM-PE02") else "10.50.0.0/24" if (mut == "M15" and n["name"] == "BM-AGG02") else PREFIX
        pfx_inc = "10.5." if pfx == "10.5.0.0/16" else "10.50."
        show_route = f"show ip route {pfx} longer-prefixes{vrf_cmd}"
        route = lambda hopv, nm: f"ip route {pfx} {n['vlan']} {hopv} name {nm}"  # noqa: E731
        new_hop = "<NEXT-HOP>" if (mut == "M07" and n["name"] == "BM-PE01") else n["new"]
        context = ["configure terminal"] + ([f"vrf context {v}"] if v and not (mut == "M12" and n["name"] == "BM-PE01") else [])
        add, remove = route(new_hop, "PARTNER"), "no " + route(n["old"], "OLD")
        body = [add, remove] if mut != "M08" or n["name"] != "BM-AGG01" else [remove, add]
        changes = context + body + ["end", "copy running-config startup-config"]
        if mut == "M06" and n["name"] == "BM-AGG01":
            changes.append("reload")
        if mut == "M11" and n["name"] == "BM-AGG01":
            changes.append("# FT thực hiện đấu nối dây")
        rb_old = route(n["old"] if not (mut == "M02" and n["name"] == "BM-PE01") else n["old"][:-1] + "9", "OLD")
        rollback = context + [rb_old, "no " + route(n["new"], "PARTNER"), "end", "copy running-config startup-config"]
        if mut == "M01" and n["name"] == "BM-AGG02":
            rollback = []
        exp_hop = n["new"] if not (mut == "M03" and n["name"] == "BM-AGG02") else NODES[0]["new"]
        after_vrf = vrf_cmd if not (mut == "M04" and n["name"] == "BM-PE02") else " vrf EDGE"
        rows = []
        if not (mut == "M10" and n["name"] == "BM-PE01"):
            rows.append(("Check trước", show_route, f"Có route về next-hop {n['old']}"))
        rows += [("Khai báo", c, "Tác động thành công không lỗi") for c in changes]
        rows += [("Check sau", f"show ip route {pfx} longer-prefixes{after_vrf}", f"Có route về next-hop {exp_hop}"),
                 ("Check sau", f"show running-config{after_vrf} | include {pfx_inc}", "Tồn tại route")]
        for i in range(max(len(rows), len(rollback))):
            r = row + i
            if i == 0:
                ex[f"B{r}"] = f"{n['name']} - {n['ip']}"
            ex[f"A{r}"] = i + 1
            if i < len(rows):
                ex[f"D{r}"], ex[f"E{r}"], ex[f"F{r}"], ex[f"G{r}"] = rows[i][0], rows[i][1], rows[i][2], 3
            if i < len(rollback):
                ex[f"K{r}"], ex[f"L{r}"], ex[f"M{r}"], ex[f"N{r}"] = "Rollback", rollback[i], "Tác động thành công không lỗi", 3
        row += max(len(rows), len(rollback)) + 1
    wb.save(folder / names["Form file MOP.xlsx"])

    ft = load_workbook(folder / names["Form file Formtest.xlsx"])
    sh = ft.active
    clear(sh, 2)
    if mut == "M09":
        sh["A2"], sh["D2"], sh["F2"], sh["H2"], sh["I2"], sh["J2"] = 1, "DCN", "web", "Access web site", "Ping and login to http://voffice.viettel.vn/", "Truy cập thành công"
    else:
        sh["A2"], sh["D2"], sh["F2"], sh["H2"], sh["I2"], sh["J2"] = 1, "DCN", "route", "Reach partner prefix 10.50.0.0/16", "Ping 10.50.1.1 from BM-AGG01 and BM-PE01 in vrf CORE", "Ping thành công, đi qua next-hop mới"
    ft.save(folder / names["Form file Formtest.xlsx"])
    (folder / "cr_meta.json").write_text(json.dumps({"title": title, "creator": "bench", "cab_user": "bench", "unit": "BO IP", "scope": "IP", "cr_type": "Normal"}, ensure_ascii=False), encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    build("CR_BM_BASE")
    for key in MUTANTS:
        build(f"CR_BM_{key}", key)
    truth = {f"CR_BM_{k}": {"defect": v[0], "description": v[1], "anchors": v[2]} for k, v in MUTANTS.items()}
    truth["CR_BM_BASE"] = {"defect": None, "description": "clean base", "anchors": []}
    (OUT / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print("built", len(truth), "cases in", OUT)


if __name__ == "__main__":
    sys.exit(main())
