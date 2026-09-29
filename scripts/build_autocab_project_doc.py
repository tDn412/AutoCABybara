from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUT = Path(__file__).resolve().parents[1] / "docs" / "reference" / "AutoCAB_Project_Brief.docx"
BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
INK = "0B2545"
LIGHT_BLUE = "E8EEF5"
LIGHT_GRAY = "F2F4F7"
CALLOUT = "F4F6F9"
RISK_RED = "9B1C1C"
GOLD = "7A5A00"
WIDTH = 9360


def set_font(run, size=None, color=None, bold=None, italic=None):
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def shade(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=50, start=120, bottom=50, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in [("top", top), ("start", start), ("bottom", bottom), ("end", end)]:
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.first_child_found_in("w:tblW")
    tbl_w.set(qn("w:w"), str(sum(widths)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = OxmlElement("w:tblInd")
    tbl_ind.set(qn("w:w"), "120")
    tbl_ind.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_ind)
    grid = table._tbl.tblGrid
    for grid_col, width in zip(grid.gridCol_lst, widths):
        grid_col.set(qn("w:w"), str(width))
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            cell.width = Inches(width / 1440)
            tc_w = cell._tc.tcPr.tcW
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def style_para(p, before=0, after=6, line=1.10, alignment=None):
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = line
    if alignment is not None:
        p.alignment = alignment


def add_text(doc, text, bold_prefix=None, color=None, after=6, italic=False):
    p = doc.add_paragraph()
    style_para(p, after=after)
    if bold_prefix and text.startswith(bold_prefix):
        r = p.add_run(bold_prefix)
        set_font(r, size=11, color=color or "000000", bold=True)
        r = p.add_run(text[len(bold_prefix):])
        set_font(r, size=11, color=color or "000000", italic=italic)
    else:
        r = p.add_run(text)
        set_font(r, size=11, color=color or "000000", italic=italic)
    return p


def add_bullet(doc, text, level=0):
    p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    style_para(p, after=4, line=1.167)
    r = p.add_run(text)
    set_font(r, size=11)
    return p


def add_number(doc, text):
    p = doc.add_paragraph(style="List Number")
    style_para(p, after=4, line=1.167)
    r = p.add_run(text)
    set_font(r, size=11)
    return p


def add_heading(doc, text, level=1):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.space_before = Pt({1: 16, 2: 12, 3: 8}[level])
    p.paragraph_format.space_after = Pt({1: 8, 2: 6, 3: 4}[level])
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_font(r, size={1: 16, 2: 13, 3: 12}[level], color={1: BLUE, 2: BLUE, 3: DARK_BLUE}[level], bold=True)
    return p


def add_callout(doc, title, body, fill=CALLOUT):
    table = doc.add_table(rows=1, cols=1)
    set_table_geometry(table, [WIDTH])
    cell = table.cell(0, 0)
    shade(cell, fill)
    p = cell.paragraphs[0]
    style_para(p, after=2)
    r = p.add_run(title)
    set_font(r, size=11, color=INK, bold=True)
    p = cell.add_paragraph()
    style_para(p, after=0)
    r = p.add_run(body)
    set_font(r, size=10.5, color="000000")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    set_table_geometry(table, widths)
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for cell, text in zip(hdr.cells, headers):
        shade(cell, LIGHT_BLUE)
        p = cell.paragraphs[0]
        style_para(p, after=0)
        r = p.add_run(text)
        set_font(r, size=10, color=INK, bold=True)
    for row in rows:
        cells = table.add_row().cells
        for cell, text in zip(cells, row):
            p = cell.paragraphs[0]
            style_para(p, after=0)
            r = p.add_run(text)
            set_font(r, size=9.25)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def add_metadata(doc, items):
    table = doc.add_table(rows=len(items), cols=2)
    set_table_geometry(table, [1440, 7920])
    for i, (label, value) in enumerate(items):
        l, v = table.rows[i].cells
        shade(l, LIGHT_GRAY)
        p = l.paragraphs[0]
        style_para(p, after=0)
        r = p.add_run(label)
        set_font(r, size=10, color=INK, bold=True)
        p = v.paragraphs[0]
        style_para(p, after=0)
        r = p.add_run(value)
        set_font(r, size=10)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def build():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    for name, size, color in [("Heading 1", 16, BLUE), ("Heading 2", 13, BLUE), ("Heading 3", 12, DARK_BLUE)]:
        s = doc.styles[name]
        s.font.name = "Calibri"
        s._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        s._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        s.font.size = Pt(size)
        s.font.color.rgb = RGBColor.from_string(color)
        s.font.bold = True

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    style_para(header, after=0)
    r = header.add_run("AutoCAB | Project Brief")
    set_font(r, size=9, color="666666")
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = footer.add_run("Internal working document | September 2026")
    set_font(r, size=9, color="666666")

    # Cover / masthead
    p = doc.add_paragraph()
    style_para(p, before=28, after=4)
    r = p.add_run("PROJECT BRIEF")
    set_font(r, size=11, color=BLUE, bold=True)
    p = doc.add_paragraph()
    style_para(p, after=6)
    r = p.add_run("AutoCAB")
    set_font(r, size=27, color=INK, bold=True)
    p = doc.add_paragraph()
    style_para(p, after=18)
    r = p.add_run("MOP intelligence and deterministic change-impact analysis for CAB")
    set_font(r, size=14, color="404040")
    add_metadata(doc, [
        ("Purpose", "Prototype definition and data-discovery plan"),
        ("Audience", "Mentors, Business Owners (BO), Infrastructure, DCIM, CMDB and Operations teams"),
        ("Decision", "Confirm pilot scope, source-data access and representative CR/MOP samples"),
        ("Scope", "CAB support: MOP validation, topology-aware impact analysis and schedule conflict review"),
        ("Version", "0.1 | Updated September 2026"),
    ])
    add_callout(doc, "Executive summary", "AutoCAB is not an incident-prediction black box. It reads a Change Request (CR) and its Method of Procedure (MOP), validates whether the procedure is complete, resolves the affected infrastructure and services in a graph, then applies auditable deterministic rules to show impact, conflicts and evidence for CAB/BO decisions.")

    add_heading(doc, "1. Problem statement")
    add_text(doc, "CAB reviewers must decide whether a proposed infrastructure change is safe, which services may be affected, and whether multiple changes can run at the same time. Today, the key evidence is often split across CR tickets, MOP Word/PDF documents, device/IP inventories, infrastructure tools and individual operator knowledge.")
    add_text(doc, "The risk is not only a faulty change. A technically valid MOP can omit a pre-check, rollback step or post-change validation; two individually safe CRs can also become unsafe when they overlap on the same service, storage path, cluster or failure domain.")
    add_callout(doc, "Design principle", "Use an LLM to understand unstructured MOP text and surface ambiguity. Use topology and deterministic rules to make the final impact conclusion. Every red/yellow result must show the rule, evidence path and missing data behind it.")

    add_heading(doc, "2. Target outcome")
    add_table(doc, ["Capability", "Outcome for BO/CAB"], [
        ("MOP completeness review", "See missing pre-checks, backups, rollback, owner, maintenance window or post-change verification before approval."),
        ("Topology-aware blast radius", "Trace IP/device/host changes to dependent infrastructure and services with an evidence path."),
        ("Combined CR review", "Detect change groups that overlap in time or share a failure domain, service, storage path or network path."),
        ("Deterministic decision support", "Classify HEALTHY, AT_RISK, DEGRADED, UNAVAILABLE or UNKNOWN without pretending to predict incident probability."),
        ("Explainable scheduling", "Recommend a safe time slot or recovery buffer and state why parallel execution is blocked."),
    ], [2500, 6860])

    add_heading(doc, "3. Scope of the pilot")
    add_text(doc, "The pilot should prove one end-to-end operating workflow rather than claim coverage of every infrastructure change type. The recommended first real-world case is hardware or storage-path maintenance, using the provided example of SFP replacement as a representative MOP-led change.")
    add_table(doc, ["In scope now", "Out of scope for the first pilot"], [
        ("Read MOP PDF, DOCX and checklist XLSX; extract target, action, commands, checks, rollback and downtime.", "Autonomous approval or autonomous execution of a CR."),
        ("Map IP/device to a small validated topology slice.", "A full enterprise CMDB replacement or complete topology discovery."),
        ("Validate one or two action families: storage/SFP maintenance and host reboot/drain.", "Training an incident-prediction model from sparse historical labels."),
        ("Show single and combined CR impact plus a BO review queue.", "Automatic creation of production graph relationships without human validation."),
    ], [4680, 4680])

    add_heading(doc, "4. End-to-end operating flow")
    add_number(doc, "Receive a CR with its MOP document, target IP/device and requested change window.")
    add_number(doc, "Extract structured fields from the MOP: target, intended action, commands, pre-checks, backup, rollback, dependencies and verification steps.")
    add_number(doc, "Validate the CR/MOP contract. Missing mandatory evidence creates UNKNOWN or REQUIRES_REVIEW, not GREEN.")
    add_number(doc, "Resolve target identifiers into the approved topology graph and collect the affected subgraph only.")
    add_number(doc, "Apply action-specific deterministic rules for availability, capacity, connectivity, quorum and recovery intervals.")
    add_number(doc, "For overlapping CRs, merge effects by time segment and identify conflict edges before offering a schedule recommendation.")
    add_number(doc, "Present the BO with a concise decision, evidence, affected services, missing information and recommended next action.")

    add_heading(doc, "5. Data architecture: where topology comes from")
    add_text(doc, "No single source is expected to contain the complete topology. DCIM is highly valuable for physical placement and failure domains, but it normally does not know every VM, Kubernetes workload or application dependency. AutoCAB should federate sources through adapters and preserve provenance, freshness and confidence on every node and relationship.")
    add_table(doc, ["Source", "Useful data", "Example graph contribution"], [
        ("DCIM / IPAM", "Site, room, rack, device, IP, cable, port, switch, PDU, power feed, ownership, lifecycle.", "Host LOCATED_IN Rack; Device CONNECTED_TO Switch; Host POWERED_BY PDU."),
        ("Virtualization platform", "VM inventory, host placement, cluster, datastore, resource allocation, migration state.", "VM RUNS_ON Host; VM MEMBER_OF Cluster."),
        ("Kubernetes", "Node, pod placement, deployment replicas, service, namespace, PDB, health and resource requests.", "Pod RUNS_ON Node; Service SERVES Pod; Deployment OWNS Pod."),
        ("Cloud inventory", "Instances, VPC/subnet, route table, load balancer, database, security policy and tags.", "Instance IN_SUBNET Subnet; Endpoint EXPOSES Service."),
        ("CMDB / service catalog", "Business service, owner, criticality, upstream/downstream dependency, SLA.", "Service DEPENDS_ON Database; Service OWNED_BY Team."),
        ("Monitoring / APM", "Observed call dependency, health, traffic, latency, database connections and topology evidence.", "Observed dependency candidate, health/usage evidence; never silently promoted to fact."),
        ("CR / ITSM repository", "CR metadata, MOP attachments, approvals, maintenance window, result, rollback and incident links.", "ChangeRequest TARGETS Device; CR HAS_MOP Document."),
    ], [1850, 4100, 3410])

    add_heading(doc, "6. Minimum data request")
    add_text(doc, "For the first pilot, request a sanitized sample export rather than full unrestricted access. Stable IDs matter more than display names. Every extract should include a source timestamp and ownership/provenance.")
    add_table(doc, ["Team", "Minimum requested fields", "Why AutoCAB needs it"], [
        ("DCIM", "device_id, hostname, IP, rack/site, ports, cable peers, switch, PDU/power feed, status, updated_at", "Physical blast radius and shared failure domains."),
        ("VMware / virtualization", "vm_id, hostname, IP, host_id, cluster_id, datastore, CPU/RAM allocation, state", "VM-to-host placement and migration/reboot effect."),
        ("Kubernetes", "node, pod, namespace, deployment, replicas, PDB, service, readiness, resource requests", "Drain and rolling-deploy safety rules."),
        ("CMDB / service owners", "service_id, criticality, owner, dependency links, database/cache/queue used", "Translate technical impact to business-service impact."),
        ("ITSM / CAB", "sanitized CR, MOP, change result, rollback/incident link, planned/actual time", "Build action catalog, rule tests and evaluation cases."),
    ], [1800, 4560, 3000])
    add_callout(doc, "Data-quality rule", "If a required relationship is absent or stale, AutoCAB must report PARTIAL/UNKNOWN and name the missing input. It must not assume the target is isolated or safe.", fill="FFF4E5")

    add_heading(doc, "7. MOP document intelligence")
    add_text(doc, "MOPs are often Word or PDF files, sometimes copied from prior changes and sometimes incomplete. The system should preserve the original document and produce a structured review record, not rewrite procedures without review.")
    add_table(doc, ["MOP section", "What to extract", "Validation question"], [
        ("Scope and target", "IP, hostname, device serial/model, interface/port, environment and change window.", "Can the target be resolved unambiguously in topology?"),
        ("Pre-check", "Health, redundancy, backup, capacity, active path, alarms and stakeholder notification.", "Does the action have its required safety gate?"),
        ("Execution", "Action verbs, commands, device interfaces, expected duration and sequencing.", "Does the command/action match the declared target and approved action type?"),
        ("Verification", "Link status, multipath state, application health, monitoring and acceptance criteria.", "Is there an observable success condition after the change?"),
        ("Rollback", "Trigger, owner, exact reversal steps, time budget and verification after rollback.", "Can the change be safely reversed within the maintenance window?"),
    ], [1700, 4050, 3610])

    add_heading(doc, "8. Example action family: replace an SFP on storage path")
    add_text(doc, "The initial MOP documents provided by Operations describe hardware replacement. This case is valuable because it shows why a device-level change can still have service impact through redundant storage paths.")
    add_table(doc, ["Rule area", "Deterministic check", "Result if evidence is missing or unsafe"], [
        ("Target resolution", "Resolve storage array, fabric switch, port and attached hosts from device/IP/port identifiers.", "UNKNOWN: target or connected path cannot be proven."),
        ("Redundancy", "Confirm at least one independent healthy storage path remains for every affected host.", "UNAVAILABLE if all valid paths are removed; DEGRADED if one redundant path remains."),
        ("Pre-check", "Validate link/port status, multipath health, active alarms and approved maintenance window.", "REQUIRES_REVIEW if checks are absent from MOP or data is stale."),
        ("Execution guard", "Ensure MOP identifies the exact rack/device/interface and does not affect both redundant paths together.", "RED/YELLOW conflict group if another CR targets the paired path."),
        ("Recovery", "Require link recovery, multipath verification and service-health confirmation before the next conflicting CR.", "Scheduler applies recovery buffer; no automatic parallel scheduling."),
    ], [1800, 4700, 2860])

    add_heading(doc, "9. Role of LLM and deterministic engine")
    add_table(doc, ["LLM-assisted", "Deterministic / graph-enforced"], [
        ("Extract fields from MOP PDF/DOCX, normalize language and identify missing sections.", "Validate action parameter schema and mandatory safety inputs."),
        ("Resolve ambiguous aliases as candidates and ask for human confirmation.", "Calculate replica, quorum, capacity and network-path conditions."),
        ("Explain technical evidence in BO-friendly language and draft clarification questions.", "Assign impact state and block unsafe schedule overlap using versioned rules."),
        ("Find similar historical MOP/CR documents for reviewer context.", "Persist immutable analysis snapshot, evidence path and rule version for audit."),
    ], [4680, 4680])
    add_callout(doc, "Non-negotiable boundary", "The LLM must not approve a CR, invent topology facts, silently write production relationships, or turn its confidence into an incident probability. Its role is extraction, semantic validation and explanation; the engine remains auditable and deterministic.")

    add_heading(doc, "10. Combined CR and BO experience")
    add_text(doc, "BO should not manually scan a long checkbox list and decide which CRs to compare. The system should create a review queue and automatically suggest conflict groups from shared target, service, failure domain, network/storage path and overlapping time intervals.")
    add_table(doc, ["Queue state", "Meaning", "Default BO action"], [
        ("GREEN", "Complete data; deterministic analysis shows no impacted critical service or conflict.", "Approve or allow policy-controlled auto-approval."),
        ("YELLOW", "Degraded capacity, conflict, incomplete MOP evidence or schedule concern.", "Open evidence, request clarification or accept a safer suggested slot."),
        ("RED", "Deterministic rule shows unavailable service, quorum loss, all paths removed or unsafe overlap.", "Block/reschedule until topology or MOP changes."),
        ("UNKNOWN", "Required topology, parameter or freshness evidence is absent.", "Request data; do not infer GREEN."),
    ], [1550, 4940, 2870])
    add_text(doc, "A conflict group must show: each CR alone, the combined state, shared entities/paths, the exact rule triggered, the recovery buffer and an alternative recommended slot.")

    add_heading(doc, "11. Proposed pilot architecture")
    add_text(doc, "AutoCAB keeps Neo4j as the analysis source of truth. JSON seed files are only demo inputs. Adapters import source data into versioned topology snapshots; each relationship carries provenance, observed_at and confidence.")
    add_table(doc, ["Layer", "Responsibility"], [
        ("Ingestion adapters", "Read sanitized DCIM/IPAM, virtualization, Kubernetes, CMDB, monitoring and ITSM data."),
        ("MOP parser", "Extract structured CR fields from PDF/DOCX/XLSX, retain source spans and emit validation findings."),
        ("Topology graph", "Store physical, virtual, network, storage and service dependency relationships with freshness metadata."),
        ("Action registry", "Define valid target types, parameters, preconditions, effects, conflict keys, rollback requirements and capability status per action."),
        ("Impact engine", "Apply deterministic effect generation and propagation; produce state, evidence, paths, steps and stop conditions."),
        ("BO dashboard", "Display review queue, conflict groups, MOP validation, animation, timeline and decision/audit record."),
    ], [2100, 7260])

    add_heading(doc, "12. Success measures")
    add_table(doc, ["Measure", "Pilot target", "How to evidence it"], [
        ("MOP extraction", "Target/action/rollback/pre-check fields extracted from agreed sample documents.", "Human-reviewed extraction matrix with source references."),
        ("MOP validation", "Known missing or inconsistent MOP steps are caught and explained.", "Golden test cases signed off by BO/Operations."),
        ("Topology resolution", "Target IP/device maps to a verified, time-stamped topology slice.", "Source-to-graph reconciliation report."),
        ("Impact correctness", "Safe, degraded, unavailable and unknown outcomes match documented expected results.", "Expected-result matrices and repeatable automated tests."),
        ("Combined conflict", "At least one pair of individually acceptable CRs is shown unsafe or requires staggering when combined.", "Conflict edge plus schedule recommendation."),
        ("BO usability", "A reviewer can reach a decision from a concise queue rather than a raw CR checkbox list.", "Observed demo walkthrough and feedback."),
    ], [2100, 4250, 3010])

    add_heading(doc, "13. Delivery plan")
    add_table(doc, ["Phase", "Deliverable", "Exit criterion"], [
        ("1. Discovery", "Sanitized CR/MOP examples; source-system owners; sample DCIM and placement exports.", "Data dictionary and first topology slice agreed."),
        ("2. MOP contract", "Structured schema and validator for hardware/storage MOPs.", "Operations validates expected fields and missing-step findings."),
        ("3. Topology slice", "Storage path, switch, host and service nodes with provenance/freshness.", "Known target resolves end-to-end from IP/device to service."),
        ("4. Rules and tests", "SFP/storage-path and host maintenance deterministic rules.", "Safe/degraded/unavailable/unknown golden matrices pass."),
        ("5. BO workflow", "Review queue, conflict group, evidence view and schedule recommendation.", "BO can complete an end-to-end review in demo."),
        ("6. Expansion", "Additional action families and adapters based on validated data.", "Each new action meets supported-action definition of done."),
    ], [1600, 4500, 3260])

    add_heading(doc, "14. Immediate requests and next actions")
    add_number(doc, "Obtain 10-20 sanitized CRs with associated MOPs, including completed, rolled-back and problematic examples where available.")
    add_number(doc, "Ask DCIM owner for a schema/sample export covering device, IP, rack, cable/port, power and source timestamps.")
    add_number(doc, "Identify owners for virtualization/Kubernetes/CMDB/service catalog data and ask for a small correlated sample, not a full platform dump.")
    add_number(doc, "Review the SFP replacement MOP with an Operations/BO representative to define mandatory checks, rollback triggers and acceptance conditions.")
    add_number(doc, "Create expected-result matrices for one safe, one degraded, one unavailable and one unknown scenario before extending more action types.")

    add_callout(doc, "Suggested message to data owners", "Em đang xây dựng prototype hỗ trợ CAB. Em cần một mẫu export đã ẩn thông tin nhạy cảm để map MOP/CR sang topology: ID ổn định, IP/device, placement, connectivity/power/failure-domain và thời gian cập nhật. Với CR/MOP, em cần vài case an toàn, suy giảm, rollback hoặc phát sinh lỗi để xây dựng deterministic rule và test matrix.", fill=LIGHT_BLUE)

    add_heading(doc, "Appendix A. Initial entity and relationship model")
    add_table(doc, ["Entity", "Essential properties", "Core relationships"], [
        ("Physical device / Host", "id, hostname, IP, status, rack, failure_domain, capacity, observed_at", "LOCATED_IN Rack; CONNECTED_TO Switch; POWERED_BY PDU; MEMBER_OF Cluster"),
        ("VM / Node / Pod", "id, IP, state, allocation, availability zone, health", "RUNS_ON Host; MEMBER_OF Cluster; SERVES Service"),
        ("Storage / Network", "id, port, path, redundancy group, health, configuration version", "CONNECTED_TO Device; ROUTES_TO Endpoint; EXPOSES Service"),
        ("Service / Database", "id, owner, criticality, minimum replicas, RTO/RPO, health", "DEPENDS_ON Service/Database; USES Secret/Config"),
        ("Change Request / MOP", "id, action, target, parameters, window, rollback, source hash", "TARGETS Entity; HAS_MOP Document; CONFLICTS_WITH ChangeRequest"),
    ], [2000, 4060, 3300])

    add_heading(doc, "Appendix B. Definition of supported action")
    add_bullet(doc, "Parameter schema is validated and action has an explicit target type.")
    add_bullet(doc, "Required topology relationships and freshness rules are documented.")
    add_bullet(doc, "Safe, degraded, unavailable and unknown test scenarios exist.")
    add_bullet(doc, "Single and combined CR behavior has expected-result matrices.")
    add_bullet(doc, "Rule IDs, evidence paths, recovery behavior and rollback requirements are visible to BO.")
    add_bullet(doc, "Demo animation and audit snapshot can explain the result without relying on opaque model output.")

    doc.core_properties.title = "AutoCAB Project Brief"
    doc.core_properties.subject = "MOP intelligence and deterministic change-impact analysis for CAB"
    doc.core_properties.author = "AutoCAB project team"
    doc.save(OUT)


if __name__ == "__main__":
    build()
