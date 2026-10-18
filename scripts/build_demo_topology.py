"""Build the demo DCIM/NIMS inventory (app/connectors/fixtures/dcim_mock.json) from the CR folders.

Every device a demo MOP or GNOC record names gets an inventory entry; services, dependencies and
redundancy groups are curated below so blast radius and the hard cases (SPOF, both HA members
touched, name drift, unknown node, unverified link) can be shown. Run from cloud-impact-lab/:

    .venv/bin/python scripts/build_demo_topology.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from collections import Counter  # noqa: E402

from app.capabilities.scenario_review import family  # noqa: E402
from app.compat.bo_bundles import load_bundle  # noqa: E402

WORKSPACE = ROOT.parent / "cab-assistant"
GNOC = ROOT / "app" / "compat" / "fixtures" / "gnoc_api_mock.json"
OUT = ROOT / "app" / "connectors" / "fixtures" / "dcim_mock.json"
VIPA_OUT = ROOT / "app" / "connectors" / "fixtures" / "vipa_mock.json"
# Lines a change removes ("no X", "undo X", "delete X") exist before the change: the VIPA demo shows them as current config.
REMOVAL = [(re.compile(r"^no\s+(.+)$", re.I), r"\1"), (re.compile(r"^undo\s+(.+)$", re.I), r"\1"), (re.compile(r"^delete\s+(.+)$", re.I), r"set \1")]
PARENT = re.compile(r"^(interface|router|vlan\s|ip vrf|vrf (context|definition)|config\s|edit\s|bgp\s|ospf\s)", re.I)
REGION = "Thành phố Hà Nội"

# MOP names that differ from the inventory name (renamed / legacy suffixes); resolved by IP.
SUFFIX = re.compile(r"(_N3K|_CL|_ASR1001)?(_NEW)?_OLD$")
CARD = re.compile(r"P1C0\d$")
# Deliberately absent from DCIM: shows a node the inventory cannot resolve.
NOT_IN_DCIM = {"PVN9103.PECD.MX2020.02"}

ROLES = [  # (pattern on the name, role, vendor)
    (r"AGG", "AGG", "Huawei"), (r"ACC", "ACCESS_RING", "Huawei"),
    (r"PED|PEC", "PE", "Juniper"), (r"POP", "POP_ROUTER", "Juniper"),
    (r"FWJ", "FIREWALL", "Juniper"), (r"FWD|IFW|CFW|FPR", "FIREWALL", "Fortinet"),
    (r"CGT", "CGNAT", "Juniper"), (r"BGW", "BORDER_GATEWAY", "Cisco"),
    (r"CSW", "CORE_SWITCH", "Cisco"), (r"DCS", "DIST_SWITCH", "Cisco"), (r"BYP", "BYPASS_SWITCH", "Cisco"),
    (r"SVI", "GATEWAY_SWITCH", "Cisco"), (r"ITN|INT", "INTRANET_ROUTER", "Cisco"), (r"VRT", "VPN_ROUTER", "Cisco"),
    (r"VAS", "VAS_SWITCH", "Cisco"), (r"GOM", "OOB_SWITCH", "Cisco"), (r"ASW", "ACCESS_SWITCH", "Cisco"),
    (r"PRI", "FIREWALL", "Fortinet"), (r"LEA|LEF|LEAF", "LEAF", "Cisco"),
]
SITES = {"HLC": "DC Hòa Lạc", "PDL": "DC Pháp Vân", "PVN": "Trạm Phạm Văn Nghị", "HLA": "DC Hòa Lạc A",
         "SGP": "POP Singapore", "HNI": "Trạm Hà Nội trung tâm"}

SERVICES = [  # id, name, customers, criticality
    ("svc_bb_hn", "Băng rộng FTTH Hà Nội – cụm Đống Đa/Ba Đình", 48000, "Cao"),
    ("svc_ent_hn", "Kênh doanh nghiệp MetroNet Hà Nội", 320, "Cao"),
    ("svc_ent_vlan702", "Kênh khách hàng doanh nghiệp VLAN 702 (mới)", 1, "Thấp"),
    ("svc_idc_gw", "Gateway các dải IDC", 140, "Cao"),
    ("svc_vlan242", "Dịch vụ nội bộ VLAN 242 (Intranet cũ)", 2600, "Trung bình"),
    ("svc_bccs2", "BCCS2 – DB Sale", 1, "Cao"),
    ("svc_idc_vcm", "Tenant IDC_VCM", 1, "Trung bình"),
    ("svc_intranet_pdl", "Intranet Pháp Vân", 5200, "Cao"),
    ("svc_mytel", "Kết nối MYTEL – Intranet", 1, "Trung bình"),
    ("svc_smpp", "SMPP Viettel SMSC ↔ Natcom", 1, "Cao"),
    ("svc_vpn_partner", "VPN đối tác (SMPP, ngân hàng)", 24, "Cao"),
    ("svc_cgnat", "NAT thuê bao di động KV1", 1200000, "Rất cao"),
    ("svc_bgp_transit", "BGP khách hàng & transit quốc tế", 860, "Rất cao"),
    ("svc_bics", "Kết nối quốc tế BICS", 1, "Cao"),
    ("svc_kttv", "Kênh truyền Cục KTTV", 1, "Trung bình"),
    ("svc_nas_pri", "NAS_PRI – HLA Cloud", 1, "Trung bình"),
    ("svc_cloud3", "Hạ tầng HLC Cloud 3", 410, "Cao"),
]

# provider -> consumers (consumer depends on provider). Device names are inventory names.
LINKS = {
    "HNI-AGG01": ["HNI-ACC-RING01", "HNI-ACC-RING02", "HNI-ACC-RING03", "svc_ent_hn", "svc_ent_vlan702"],
    "HNI-ACC-RING01": ["svc_bb_hn"], "HNI-ACC-RING02": ["svc_bb_hn"], "HNI-ACC-RING03": ["svc_bb_hn"],
    "HLC9106SVI03": ["svc_idc_gw"], "HLC9106SVI04": ["svc_idc_gw"],
    "HLC9106LEF23": ["svc_idc_gw"], "HLC9106LEF24": ["svc_idc_gw"], "HLC9206BYP01": ["svc_idc_gw"],
    "HLC9106.IT.C3172.CSW01": ["HLC9106SVI03", "HLC9106SVI04"], "HLC9106.IT.C3172.CSW02": ["HLC9106SVI03", "HLC9106SVI04"],
    "HLC9106PRI01": ["svc_idc_gw"],
    "HLC9106.BCCS2.DB.ASW01": ["svc_bccs2"], "HLC9106.BCCS2.DB.ASW02": ["svc_bccs2"],
    "HLC9106_CLOUD_NX93180_LEAF_37": ["HLC9106.BCCS2.DB.ASW01"], "HLC9106_CLOUD_NX93180_LEAF_38": ["HLC9106.BCCS2.DB.ASW01"],
    "HLC9106_CLOUD_NX93180_LEAF_39": ["HLC9106.BCCS2.DB.ASW02"], "HLC9106_CLOUD_NX93180_LEAF_40": ["HLC9106.BCCS2.DB.ASW02"],
    "PVN9103CFW08": ["svc_idc_vcm"], "PVN9105VAS01": ["svc_idc_vcm"], "PVN9105VAS02": ["svc_idc_vcm"],
    "PVN9103INT01": ["PVN9103CFW08"], "PVN9103INT02": ["PVN9103CFW08"],
    "PDL9102ITN01": ["svc_intranet_pdl"], "PDL9102ITN02": ["svc_intranet_pdl"],
    "PDL9103DCS01": ["svc_intranet_pdl", "PDL9103BYP03", "PDL9103BYP04", "svc_smpp"],
    "PDL9103DCS02": ["svc_intranet_pdl", "PDL9103BYP03", "PDL9103BYP04", "svc_smpp"],
    "PDL9103BYP03": ["svc_smpp", "PDL9103FWD03"], "PDL9103BYP04": ["svc_smpp", "PDL9103FWD03"],
    "PDL9103FWD03": ["svc_mytel"], "PDL9103IFW09": ["svc_mytel"],
    "PDL9103VRT01": ["svc_vpn_partner", "svc_mytel", "svc_smpp"], "PDL9103VRT02": ["svc_vpn_partner", "svc_mytel", "svc_smpp"],
    "svc_intranet_pdl": ["svc_mytel"],
    "HLC9105CGT07": ["svc_cgnat"], "HLC9105CGT08": ["svc_cgnat"], "HLC9105CGT17": ["svc_cgnat"], "HLC9105CGT18": ["svc_cgnat"],
    "PDL9202CGT05": ["svc_cgnat"],
    "HLC9105PED03": ["svc_bgp_transit"], "PVN9103PEC02": ["svc_bgp_transit", "svc_bics"], "SGP9102POP02": ["svc_bics"],
    "HLC9206BGW31": ["svc_kttv"], "HLC9206BGW32": ["svc_kttv"], "HLC9106FWJ01": ["svc_kttv"],
    "HLA9103BGW01": ["svc_nas_pri"], "HLA9103BGW02": ["svc_nas_pri"],
    "HLC9106CSW01": ["HLC9106LEF03", "HLC9106LEF04", "HLC9106LEF17", "HLC9106LEF18", "HLC9106LEF19", "HLC9106LEF20", "svc_cloud3"],
    "HLC9106CSW02": ["HLC9106LEF03", "HLC9106LEF04", "HLC9106LEF17", "HLC9106LEF18", "HLC9106LEF19", "HLC9106LEF20", "svc_cloud3"],
    "HLC9106LEF03": ["svc_cloud3"], "HLC9106LEF04": ["svc_cloud3"], "HLC9106LEF17": ["svc_cloud3"],
    "HLC9106LEF18": ["svc_cloud3"], "HLC9106LEF19": ["svc_cloud3"], "HLC9106LEF20": ["svc_cloud3"],
    "HLC9106LEA39": ["svc_cloud3"], "HLC9106LEA40": ["svc_cloud3"],
}
# Links NIMS has not reconciled yet: traversal stops there and reports them.
UNCONFIRMED = {("HLC9106PRI01", "svc_idc_gw")}

HA = [  # id, name, mode, members
    ("ha_pdl_dcs", "DCS Pháp Vân (HSRP)", "ACTIVE_STANDBY", ["PDL9103DCS01", "PDL9103DCS02"]),
    ("ha_pdl_vrt", "Router VPN Pháp Vân", "ACTIVE_STANDBY", ["PDL9103VRT01", "PDL9103VRT02"]),
    ("ha_pdl_itn", "Router Intranet Pháp Vân", "ACTIVE_STANDBY", ["PDL9102ITN01", "PDL9102ITN02"]),
    ("ha_pdl_byp", "Bypass switch Pháp Vân (vPC)", "ACTIVE_ACTIVE", ["PDL9103BYP03", "PDL9103BYP04"]),
    ("ha_hlc_svi", "Gateway IDC (HSRP)", "ACTIVE_STANDBY", ["HLC9106SVI03", "HLC9106SVI04"]),
    ("ha_hlc_lef2324", "Leaf IDC 23/24 (vPC)", "ACTIVE_ACTIVE", ["HLC9106LEF23", "HLC9106LEF24"]),
    ("ha_hlc_c3172", "Core IT C3172 (vPC)", "ACTIVE_ACTIVE", ["HLC9106.IT.C3172.CSW01", "HLC9106.IT.C3172.CSW02"]),
    ("ha_bccs2_asw", "Access BCCS2 DB (vPC)", "ACTIVE_ACTIVE", ["HLC9106.BCCS2.DB.ASW01", "HLC9106.BCCS2.DB.ASW02"]),
    ("ha_leaf3738", "Leaf Cloud 37/38 (vPC)", "ACTIVE_ACTIVE", ["HLC9106_CLOUD_NX93180_LEAF_37", "HLC9106_CLOUD_NX93180_LEAF_38"]),
    ("ha_leaf3940", "Leaf Cloud 39/40 (vPC)", "ACTIVE_ACTIVE", ["HLC9106_CLOUD_NX93180_LEAF_39", "HLC9106_CLOUD_NX93180_LEAF_40"]),
    ("ha_pvn_int", "Router Intranet PVN", "ACTIVE_STANDBY", ["PVN9103INT01", "PVN9103INT02"]),
    ("ha_pvn_vas", "VAS switch PVN", "ACTIVE_STANDBY", ["PVN9105VAS01", "PVN9105VAS02"]),
    ("ha_cgnat_a", "CGNAT KV1 cụm A", "ACTIVE_STANDBY", ["HLC9105CGT07", "HLC9105CGT08"]),
    ("ha_cgnat_b", "CGNAT KV1 cụm B", "ACTIVE_STANDBY", ["HLC9105CGT17", "HLC9105CGT18"]),
    ("ha_pe_transit", "PE dự phòng chéo BGP transit", "ACTIVE_ACTIVE", ["HLC9105PED03", "PVN9103PEC02"]),
    ("ha_bgw_kttv", "BGW DC 31/32", "ACTIVE_STANDBY", ["HLC9206BGW31", "HLC9206BGW32"]),
    ("ha_bgw_hla", "BGW HLA Cloud", "ACTIVE_STANDBY", ["HLA9103BGW01", "HLA9103BGW02"]),
    ("ha_hlc_csw", "Core Cloud 3 (vPC)", "ACTIVE_ACTIVE", ["HLC9106CSW01", "HLC9106CSW02"]),
    ("ha_lef0304", "Leaf Cloud 3 03/04", "ACTIVE_ACTIVE", ["HLC9106LEF03", "HLC9106LEF04"]),
    ("ha_lef1718", "Leaf Cloud 3 17/18", "ACTIVE_ACTIVE", ["HLC9106LEF17", "HLC9106LEF18"]),
    ("ha_lef1920", "Leaf Cloud 3 19/20", "ACTIVE_ACTIVE", ["HLC9106LEF19", "HLC9106LEF20"]),
]
EXTRA_DEVICES = [("HNI-ACC-RING01", "10.10.3.1"), ("HNI-ACC-RING02", "10.10.3.2"), ("HNI-ACC-RING03", "10.10.3.3"),
                 # stale record left after a hardware swap: same IP as HLA9103BGW02, so resolving by IP is ambiguous
                 ("HLA9103BGW02-CU", "10.80.25.134")]


def canonical(name: str) -> str:
    return CARD.sub("", SUFFIX.sub("", name.strip()))


def role_of(name: str) -> tuple[str, str]:
    body = name[7:] if re.match(r"^[A-Z]{3}\d{4}", name) else name
    for pattern, role, vendor in ROLES:
        if re.search(pattern, body.upper()):
            return role, vendor
    return "DEVICE", "Cisco"


def main() -> None:
    devices: dict[str, dict] = {}
    vlan242 = []

    families: dict[str, Counter] = {}
    existing: dict[str, list[str]] = {}

    def add(name: str, ip: str, cr: str) -> None:
        name = canonical(name)
        if name in NOT_IN_DCIM or not re.search(r"\d", name):
            return
        entry = devices.setdefault(name, {"id": name, "name": name, "ip": ip or "", "crs": []})
        entry["ip"] = entry["ip"] or ip or ""
        if cr not in entry["crs"]:
            entry["crs"].append(cr)

    for folder in sorted(WORKSPACE.glob("CR_*")):
        bundle = load_bundle(folder)
        parent: dict[str, str] = {}
        for step in bundle["mop"]["steps"]:
            fam = family(step.get("command")) if step.get("phase") in ("change", "rollback") else None
            if fam and step.get("node"):
                families.setdefault(canonical(step["node"]), Counter())[fam] += 1
            command, node = str(step.get("command") or "").strip(), canonical(step.get("node") or "")
            if step.get("phase") != "change" or not command or not node:
                continue
            if PARENT.match(command):
                parent[node] = command
                continue
            for pattern, repl in REMOVAL:
                if pattern.match(command):
                    line = pattern.sub(repl, command)
                    lines = existing.setdefault(node, [])
                    block = f"{parent[node]}\n  {line}" if node in parent and not line.lower().startswith(("ip route", "set ")) else line
                    if block not in lines and len(lines) < 40:
                        lines.append(block)
                    break
        for node in bundle["mop"]["nodes"]:
            add(node["name"], node.get("ip", ""), folder.name)
            if folder.name == "CR_NORMAL_IP_20025531861":
                vlan242.append(canonical(node["name"]))
    for cr, record in json.loads(GNOC.read_text(encoding="utf-8")).items():
        for node in record.get("nodes", []):
            add(node["name"], node.get("ip", ""), cr)
    for name, ip in EXTRA_DEVICES:
        add(name, ip, "")

    links = {provider: list(consumers) for provider, consumers in LINKS.items()}
    for name in vlan242:
        if name in devices and name not in links:
            links[name] = ["svc_vlan242"]
    unconfirmed = set(UNCONFIRMED) | {(name, "svc_vlan242") for name in sorted(set(vlan242))[:10]}

    out_devices = []
    for name in sorted(devices):
        entry = devices[name]
        role, vendor = role_of(name)
        if name in families:  # the vendor whose syntax the MOP actually uses for this node
            vendor = families[name].most_common(1)[0][0]
        site = SITES.get(name[:3], "Khác")
        out_devices.append({"id": name, "name": name, "ip": entry["ip"], "role": role, "vendor": vendor, "site": site,
                            "region": "Singapore" if name.startswith("SGP") else REGION, "confirmed": True})
    known = {d["id"] for d in out_devices} | {s[0] for s in SERVICES}
    out_links = [{"provider": p, "consumer": c, "confirmed": (p, c) not in unconfirmed}
                 for p, consumers in sorted(links.items()) for c in consumers if p in known and c in known]
    missing = sorted({x for p, cs in links.items() for x in [p, *cs] if x not in known})
    doc = {
        "source": "DCIM/NIMS (dữ liệu demo)", "version": "demo-2026-10-15", "scope": "Mạng IP khu vực Hà Nội (demo)",
        "coverage_complete": True,   # every device of the declared scope is in the inventory
        "devices": out_devices,
        # billing_cutover: part of the systems blocked on billing nights (AAA, BRAS, Payment, Bankplus); none in this demo scope
        "services": [{"id": i, "name": n, "customers": c, "criticality": k, "billing_cutover": False} for i, n, c, k in SERVICES],
        "links": out_links,
        # last switchover test recorded by VIPA; CGNAT cluster A has none (the BO is asked)
        "ha_groups": [{"id": i, "name": n, "mode": m, "members": ms,
                       "last_switchover_test": None if i == "ha_cgnat_a" else f"2026-{8 + k % 2:02d}-{1 + (k * 7) % 27:02d}"}
                      for k, (i, n, m, ms) in enumerate(HA)],
        "region_counts": {REGION: {"AGG": 12, "CT": 4}},
    }
    VIPA_OUT.write_text(json.dumps({"source": "VIPA (dữ liệu demo)", "existing_config": existing}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(out_devices)} devices, {len(SERVICES)} services, {len(out_links)} links, {len(HA)} HA groups -> {OUT}")
    if missing:
        print("Unknown names in LINKS/HA:", missing)


if __name__ == "__main__":
    main()
