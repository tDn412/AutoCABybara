"""Parse approved MOP workbooks into a traceable, canonical CAB model."""
import hashlib
import re
import unicodedata
import zipfile
from pathlib import Path

from openpyxl import load_workbook
from app.parsers.manual_contract import value_state
from app.text import msg, term


class MopError(ValueError):
    pass


UNKNOWN_NODE = term("compat.bo_parser.unknown_node")

SHEET_ALIASES = {
    "affected nodes": "affected nodes", "node mang ah": "affected nodes", "node mang anh huong": "affected nodes",
    "check before change": "check before change", "kiem tra truoc thay doi": "check before change",
    "execute": "execute", "thuc hien thay doi": "execute",
    "check after change": "check after change", "kiem tra sau thay doi": "check after change",
    "mop info": "mop info", "thong tin chung": "mop info",
}


def normalized_label(value):
    value = unicodedata.normalize("NFD", txt(value).lower()).replace(term("compat.bo_parser.dd_char"), "d")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.split())


def canonical_sheet_key(value):
    key = normalized_label(value)
    return SHEET_ALIASES.get(key, key)


def mop_sheet_keys(names):
    return {canonical_sheet_key(name) for name in names}

# This is the operational order of a MOP, not the order in which the Excel
# columns are read.  Rollback is stored beside Execute in the workbook but is
# an exception path and must be presented after all normal execution steps.
WORKFLOW_ORDER = {"before": 0, "change": 1_000_000, "after": 2_000_000, "rollback": 3_000_000}

# The approved template requires one of these prefixes at the beginning of the
# action description. Vietnamese variants are explicit and reviewable.
ACTION_PREFIXES = (
    ("ROLLBACK", "rollback", term("compat.bo_parser.action_prefix_rollback")),
    ("AFTERCHECK", "aftercheck", term("compat.bo_parser.action_prefix_aftercheck")),
    ("PRECHECK", "precheck", term("compat.bo_parser.action_prefix_precheck")),
    ("HEALTHCHECK", "healthcheck", r"^(?:health\s*check|healthcheck)\b"),
    ("CHANGE", "change", term("compat.bo_parser.action_prefix_change")),
)

# Vendor-independent union of commands that enter, change, apply, save, or
# remove configuration. Vendor cannot be safely inferred from one command, so
# this classifier intentionally uses the union. It is a CAB safety classifier:
# a false positive is reviewable; a false negative could hide an impact.
# Each expression is anchored to the first token(s), never an AI judgement.
VENDOR_WRITE_PREFIXES = {
    "Cisco / Arista EOS": r"^(?:conf(?:igure)?(?:\s+terminal)?|interface\b|router\b|hostname\b|vlan\b|vrf\b|switchport\b|spanning-tree\b|route-map\b|policy-map\b|class-map\b|access-list\b|ip\b|ipv6\b|no\b|default\b|copy\b|write\s+(?:memory|terminal)\b|clear\b|reload\b|shutdown\b|crypto\b|license\b|service-policy\b|channel-group\b)",
    "Juniper Junos": r"^(?:configure\b|set\b|delete\b|rename\b|activate\b|deactivate\b|annotate\b|edit\b|replace\b|insert\b|commit\b|rollback\b|load\b|copy\b|request\s+system\b)",
    "Huawei VRP": r"^(?:system-view\b|undo\b|interface\b|vlan\b|vrf\b|ip\s+route-static\b|route-policy\b|acl\b|traffic-policy\b|bgp\b|ospf\b|isis\b|mpls\b|save\b|reset\b|reboot\b|shutdown\b)",
    "Nokia SR OS": r"^(?:configure\b|admin\b|router\b|service\b|port\b|sap\b|lag\b|mpls\b|bgp\b|ospf\b|isis\b|shutdown\b|no\s+shutdown\b|tools\s+perform\b)",
    "Arista EOS": r"^(?:enable\b|configure\b|interface\b|router\b|vlan\b|vrf\b|switchport\b|ip\b|ipv6\b|no\b|default\b|copy\b|write\b)",
    "F5 BIG-IP tmsh": r"^(?:tmsh\s+(?:create|modify|delete|load|save|mv|run|install|reset|restart|generate)\b|(?:create|modify|delete|load|save|mv|run)\b)",
    "A10 ACOS": r"^(?:configure\b|interface\b|vlan\b|slb\b|vrrp-a\b|health\s+monitor\b|ha\b|vcs\b|write\s+memory\b)",
    "Check Point Gaia / Management API": r"^(?:mgmt_cli\s+(?:add|set|delete|publish|install-policy|discard)\b|add\b|remove\b|set\b|delete\b|save\s+config\b|lock\s+database\b|unlock\s+database\b|apply\s+policy\b)",
    "HPE Comware / ArubaOS-CX": r"^(?:system-view\b|undo\b|interface\b|vlan\b|vrf\b|ip\s+route-static\b|route-policy\b|save\b|reset\b|reboot\b|shutdown\b|configure\s+terminal\b|write\s+memory\b)",
    "Fortinet FortiOS": r"^(?:config\b|edit\b|set\b|unset\b|append\b|select\b|unselect\b|purge\b|next\b|end\b|execute\b)",
    # CAB convention: these delimit or apply an Execute block and are shown as
    # impact steps even where a network OS uses them only to leave a context.
    "CAB execution control": r"^(?:return\b|exit\b|end\b|commit(?:\s|$))",
}
WRITE_PATTERN = re.compile("|".join(f"(?:{pattern})" for pattern in VENDOR_WRITE_PREFIXES.values()), re.I)

# These commands change the CLI context but do not themselves change running
# configuration.  They commonly precede a read command in FortiOS (for
# example `config vdom` -> `edit A` -> `get router ...`).  Treating every
# WRITE as a completed change would turn that first read into an Aftercheck.
# Keep this deliberately narrow and syntax-based; expected `NO CHECK` is
# required so an author can still explicitly model a real change if needed.
CONTEXT_NAVIGATION_PATTERN = re.compile(
    r"^(?:config(?:\s+(?:vdom|global|system|router|firewall|switch-controller|vpn))?\b|"
    r"edit\s+\S+\b|end\b|exit\b|return\b)$",
    re.I,
)

# A multi-line configuration stanza has an explicit opening command and a
# closing/apply command.  CLI subcommands such as `vni`, `rd auto`, or
# `route-target import` are not safely recognisable in isolation, but are
# writes when enclosed by this bounded stanza.  The parser uses this only as
# the final Execute fallback; sheet, description, task and syntax rules win.
WRITE_BLOCK_START_PATTERN = re.compile(
    r"^(?:"
    r"conf(?:igure)?\s+(?:terminal|private|exclusive|dynamic)\b|"  # Cisco, Arista, Junos
    r"configure\s*$|"                                               # Nokia SR OS / Junos
    r"system-view\b|"                                                # Huawei / HPE Comware
    r"(?:tmsh\s+)?cd\s+/|"                                          # F5 tmsh context
    r"(?:a10\s+)?configure\s+terminal\b|"                          # A10 ACOS
    r"lock\s+database\b|"                                           # Check Point Gaia
    r"config\s+(?:vdom|global|system|router|firewall|switch-controller|vpn)\b"  # FortiOS
    r")",
    re.I,
)
# A bare `exit` only leaves a sub-mode (interface, router, evpn ...) and stays in configuration mode, so it does
# not close the stanza; `end`, `exit all` and `return` leave configuration mode.
WRITE_BLOCK_END_PATTERN = re.compile(
    r"^(?:"
    r"end\b|exit\s+all\b|return\b|"                                # Cisco, Arista, Nokia, Huawei/HPE, FortiOS, A10
    r"commit(?:\s|$)|"                                               # Junos
    r"(?:admin\s+)?save\b|write\s+memory\b|"                       # Nokia, Huawei/HPE, A10
    r"publish\b|discard\b|"                                         # Check Point
    r"save\s+(?:sys\s+)?config\b"                                  # F5
    r")",
    re.I,
)


def is_write_block_start(command):
    return bool(WRITE_BLOCK_START_PATTERN.match(" ".join(txt(command).split())))


def is_write_block_end(command):
    return bool(WRITE_BLOCK_END_PATTERN.match(" ".join(txt(command).split())))


def is_context_navigation(command, expected=""):
    """True for a no-check command used only to enter/leave a CLI context."""
    expected_text = " ".join(txt(expected).upper().split())
    return expected_text in {"", "NO CHECK", "N/A", "NA"} and bool(
        CONTEXT_NAVIGATION_PATTERN.match(" ".join(txt(command).split()))
    )


def is_effective_change(command, expected=""):
    """Whether an Execute write moves subsequent fallback reads to Aftercheck."""
    return classify(command) == "WRITE" and not is_context_navigation(command, expected)


def safe_office(path):
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if len(infos) > 5000 or sum(i.file_size for i in infos) > 80_000_000:
                raise MopError(msg("parsers.manual_contract.office_archive_too_large"))
    except zipfile.BadZipFile as exc:
        raise MopError(msg("parsers.manual_contract.office_archive_invalid")) from exc


def txt(value):
    return str(value).strip() if value is not None else ""


def stable_uid(*parts):
    """Build a version-local identity without treating a cell reference as global."""
    payload = "\x1f".join(txt(part) for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def classify(command):
    """Classify command syntax; this is separate from the action phase."""
    c = " ".join(command.lower().split())
    if WRITE_PATTERN.search(c):
        return "WRITE"
    if c == "terminal length 0":
        return "SESSION"
    if c.startswith(("show ", "get ", "display ", "ping ", "ping6 ", "traceroute ", "tracert ")):
        return "READ_CANDIDATE"
    return "MANUAL"


def split_nodes(value):
    nodes = []
    for line in txt(value).splitlines():
        match = re.match(r"^(.*?)(?:\s*-\s*)(\d{1,3}(?:\.\d{1,3}){3})$", line.strip())
        name = (match.group(1) if match else line).strip()
        ip = match.group(2) if match else ""
        if name and name.lower() != term("compat.bo_parser.common_scope_label") and value_state(name) == "EXTRACTED":
            nodes.append({"name": name, "ip": ip})
    return nodes


def normalized_action(value):
    return re.sub(r"^\s*(?:\d+(?:\.\d+)*[.)-]?\s*)+", "", txt(value)).lower()


def classify_action(action, source_phase):
    """Return logical phase, declared action class, evidence and matched rule."""
    value = normalized_action(action)
    if not value:
        return "unknown", "UNCLASSIFIED", "MISSING", ""
    for action_class, keyword, pattern in ACTION_PREFIXES:
        if re.search(pattern, value, re.I):
            if action_class == "HEALTHCHECK":
                return {"before": "before", "after": "after"}.get(source_phase, "unknown"), action_class, "STANDARD_PREFIX", keyword
            phase = {"PRECHECK": "before", "AFTERCHECK": "after", "CHANGE": "change", "ROLLBACK": "rollback"}[action_class]
            return phase, action_class, "STANDARD_PREFIX", keyword
    # The caller records this state, then applies the deterministic fallback.
    # Keeping it distinct from MISSING makes the decision trail auditable.
    return "unknown", "UNCLASSIFIED", "UNRECOGNIZED_DESCRIPTION", ""


def classify_without_action(command, source_phase, change_seen, write_block_active=False):
    """Deterministic fallback when the Execute description is absent or non-standard.

    In Execute, a read command before the first write command for a node/task is
    a precheck; the same command after a write is an aftercheck.  This rule is
    intentionally traceable and never uses AI or command semantics beyond the
    closed syntax classifier.
    """
    kind = classify(command)
    if source_phase == "before":
        return "before", "PRECHECK", "RULE_SHEET", "check-before-sheet"
    if source_phase == "after":
        return "after", "AFTERCHECK", "RULE_SHEET", "check-after-sheet"
    if source_phase == "rollback":
        return "rollback", "ROLLBACK", "RULE_ROLLBACK_COLUMN", "rollback-column"
    if kind == "WRITE":
        return "change", "CHANGE", "RULE_COMMAND_WRITE", "write-command"
    if kind == "READ_CANDIDATE":
        phase = "after" if change_seen else "before"
        return phase, "AFTERCHECK" if change_seen else "PRECHECK", "RULE_SEQUENCE", "after-write" if change_seen else "before-write"
    if write_block_active and kind == "MANUAL":
        return "change", "CHANGE", "RULE_WRITE_BLOCK", "bounded-config-stanza"
    return "unknown", "UNCLASSIFIED", "RULE_FALLBACK_UNRESOLVED", ""


def classify_task(task_name, change_seen):
    """Classify an Execute task heading when its row descriptions are blank."""
    value = normalized_action(task_name)
    if not value:
        return None
    if re.search(term("compat.bo_parser.task_rollback"), value, re.I):
        return "rollback", "ROLLBACK", "RULE_TASK", "task-rollback"
    if re.search(term("compat.bo_parser.task_aftercheck"), value, re.I):
        return "after", "AFTERCHECK", "RULE_TASK", "task-aftercheck"
    if re.search(term("compat.bo_parser.task_precheck"), value, re.I):
        return "before", "PRECHECK", "RULE_TASK", "task-precheck"
    if re.search(term("compat.bo_parser.task_change"), value, re.I):
        return "change", "CHANGE", "RULE_TASK", "task-change"
    # A task headed with the Vietnamese word for "check" is a precheck before the first change task
    # and an aftercheck after one. This mirrors the approved MOP layout.
    if re.search(term("compat.bo_parser.task_check"), value, re.I):
        return ("after", "AFTERCHECK", "RULE_TASK", "task-after-change") if change_seen else ("before", "PRECHECK", "RULE_TASK", "task-before-change")
    return None


def is_vipa_generated_step(action, command):
    """Exclude GatePro navigation/logging rows generated by the VIPA template."""
    value = normalized_action(action) or normalized_action(command)
    return bool(re.search(
        term("compat.bo_parser.vipa_generated_step_pattern"),
        value,
        re.I,
    ))


def _merged_values(sheet, column):
    values = {}
    for span in sheet.merged_cells.ranges:
        if span.min_col == span.max_col == column:
            for row in range(span.min_row, span.max_row + 1):
                values[row] = sheet.cell(span.min_row, column).value
    return values


def _is_task_row(sheet, row):
    """Detect a wide merged or green task-heading row in Execute."""
    if any(txt(sheet.cell(row, col).value) not in ("", "N/A") for col in (5, 12)):
        return False
    label = next((txt(sheet.cell(row, col).value) for col in range(1, min(17, sheet.max_column + 1)) if txt(sheet.cell(row, col).value)), "")
    if not label or label.isdigit():
        return False
    merged = any(span.min_row <= row <= span.max_row and span.max_col - span.min_col >= 5 for span in sheet.merged_cells.ranges)
    colors = [sheet.cell(row, col).fill.fgColor.rgb or sheet.cell(row, col).fill.fgColor.indexed for col in range(1, min(17, sheet.max_column + 1))]
    green = any(str(color).upper().endswith(("92D050", "70AD47", "00B050")) for color in colors if color is not None)
    return merged or green


def meaningful_bounds(sheet):
    """Ignore empty columns introduced only by Excel formatting."""
    last_row = last_column = 0
    for row in sheet.iter_rows():
        for cell in row:
            if cell.value is not None:
                last_row = max(last_row, cell.row)
                last_column = max(last_column, cell.column)
    return last_row, last_column


def detect_columns(sheet, source_phase):
    """Find MOP columns from headers; supports English and approved Vietnamese forms."""
    for row in range(1, min(sheet.max_row, 50) + 1):
        values = {column: normalized_label(sheet.cell(row, column).value) for column in range(1, min(sheet.max_column, 80) + 1)}
        command_columns = [column for column, value in values.items() if "lenh thuc hien" in value or "command" in value]
        expected_columns = [column for column, value in values.items() if "ket qua mong muon" in value or "expected result" in value]
        if not command_columns or not expected_columns:
            continue
        node_column = next((column for column, value in values.items() if "node mang" in value or "affected node" in value), 2)
        action_columns = [column for column, value in values.items() if "mo ta" in value or "action description" in value]
        main_command = command_columns[0]
        main_expected = next((column for column in expected_columns if column > main_command), expected_columns[0])
        main_action = next((column for column in reversed(action_columns) if column < main_command), 4)
        rollback = {}
        if source_phase == "change" and len(command_columns) > 1:
            rollback_command = command_columns[1]
            rollback["command"] = rollback_command
            rollback["expected"] = next((column for column in expected_columns if column > rollback_command), rollback_command + 1)
            rollback["action"] = next((column for column in reversed(action_columns) if column < rollback_command), rollback_command - 1)
        return {"header_row": row, "node": node_column, "action": main_action, "command": main_command, "expected": main_expected, "rollback": rollback}
    # Legacy VIPA format, retained for workbooks without readable headers.
    return {"header_row": {"before": 2, "change": 3, "after": 2}[source_phase], "node": 2, "action": 4, "command": 5, "expected": 6 if source_phase == "change" else 7, "rollback": {"action": 11, "command": 12, "expected": 13} if source_phase == "change" else {}}


def mop_code_of(info):
    """MOP code from the MOP info sheet: the value under the "Ma MOP" (code) header, or "Ten MOP" (name) if absent, wherever the template puts it."""
    if info is None:
        return ""
    cells = [cell for row in info.iter_rows(min_row=1, max_row=min(info.max_row, 15), max_col=min(info.max_column, 20)) for cell in row]
    for header in ("ma mop", "ten mop"):
        for cell in cells:
            if normalized_label(cell.value) == header:
                value = txt(info.cell(cell.row + 1, cell.column).value).strip()
                if value:
                    return value
    return ""


COMMENT_LINE = re.compile(r"^\s*(?:/\*.*\*/|//.*|#.*|!.*)\s*$", re.S)
_CELL_REF = re.compile(r"^=\s*(?:(?:'([^']+)'|([A-Za-z0-9_.-]+))!)?\$?([A-Z]{1,3})\$?(\d+)\s*$")


def resolve_reference_formulas(book, depth=3):
    """Replace a formula that is only a reference to another cell (`=D20`, `='Execute'!D20`) by that cell's value.

    Real MOPs fill commands this way (CR 582034: 60 commands `=D20`); without it the parser sees an unevaluated formula
    and reports an incomplete step. Formulas that compute something stay as they are (state UNEVALUATED_FORMULA)."""
    for _ in range(depth):  # references to references
        changed = False
        for sheet in book:
            for row in sheet.iter_rows():
                for cell in row:
                    if not isinstance(cell.value, str) or not cell.value.startswith("="):
                        continue
                    match = _CELL_REF.match(cell.value)
                    if not match:
                        continue
                    name = match.group(1) or match.group(2)
                    target = book[name] if name and name in book.sheetnames else sheet if not name else None
                    if target is None:
                        continue
                    value = target[f"{match.group(3)}{match.group(4)}"].value
                    if value is not None and value != cell.value:
                        cell.value, changed = value, True
        if not changed:
            break


def parse_mop(path, display_name=None, occurrence_namespace=None):
    path = Path(path)
    safe_office(path)
    file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    artifact_uid = "artifact-" + stable_uid(occurrence_namespace or "standalone", path.name, file_hash)
    book = load_workbook(path, data_only=False)
    resolve_reference_formulas(book)
    try:
        sheets = {canonical_sheet_key(s.title): s for s in book}
        if not {"check before change", "execute", "check after change"}.issubset(sheets):
            raise MopError(msg("compat.bo_parser.missing_required_sheets"))
        if any(rows > 5000 or columns > 60 for rows, columns in (meaningful_bounds(sheet) for sheet in book)):
            raise MopError(msg("compat.bo_parser.template_too_large"))
        inventory = {}
        if "affected nodes" in sheets:
            affected = sheets["affected nodes"]
            if normalized_label(affected.title) == "affected nodes":
                # Original VIPA sheet: the approved node list is column C.
                header_row, node_column = 3, 3
            else:
                # Prefer the "Ten node" (node name) column header; a sheet title such as "1.2. Node mang anh huong" (affected network node) also says "node mang".
                cells = [(row, column) for row in range(1, min(affected.max_row, 30) + 1) for column in range(1, min(affected.max_column, 20) + 1)]
                label = lambda cell: normalized_label(affected.cell(*cell).value)
                header_row, node_column = next((cell for cell in cells if "ten node" in label(cell)),
                                               next((cell for cell in cells if "node mang" in label(cell)), (3, 2)))
            for row in affected.iter_rows(min_row=header_row + 1):
                if "ten node" in normalized_label(row[node_column - 1].value):
                    continue  # template hint row under the header ("Ten node mang / IP node mang / ...")
                for node in split_nodes(row[node_column - 1].value):
                    inventory[node["name"]] = node | {"source": f"{affected.title}!{row[node_column - 1].coordinate}"}
        declared_nodes = list(inventory.values())
        info = sheets.get("mop info")
        mop_code = mop_code_of(info) or path.stem
        steps, issues, tasks = [], [], []

        ignored_rows = []

        def add_step(sheet, row, col, expected_col, source_phase, action, nodes, task, action_col=4, change_seen=False, write_block_active=False, common_scope=False, action_inherited=False):
            command = txt(sheet.cell(row, col).value)
            if not command or command.upper() == "N/A":
                return
            if source_phase == "change" and is_vipa_generated_step(action, command):
                ignored_rows.append({
                    "source": f"{sheet.title}!{sheet.cell(row, col).coordinate}",
                    "reason": "VIPA_GENERATED_GATEPRO_STEP",
                    "command": command,
                })
                return
            source = f"{sheet.title}!{sheet.cell(row, col).coordinate}"
            for node in nodes or [{"name": UNKNOWN_NODE, "ip": ""}]:
                resolved = inventory.get(node["name"], node)
                node_change_seen = change_seen.get(node["name"], False) if isinstance(change_seen, dict) else change_seen
                node_write_block = write_block_active.get(node["name"], False) if isinstance(write_block_active, dict) else write_block_active
                # The source row is shared, but fallback classification is
                # target-specific because each node can be at a different point
                # in the Execute sequence.
                # An action label carried down from an earlier row must not turn a real write into a check: the author
                # labelled the block's first row, and later rows with a different nature (e.g. Juniper `delete ...`) inherit it by layout.
                carried = action_inherited and source_phase == "change" and is_effective_change(command, txt(sheet.cell(row, expected_col).value))
                phase, action_class, evidence, keyword = classify_action("" if carried else action, source_phase)
                if source_phase == "before":
                    phase, action_class, evidence, keyword = "before", "PRECHECK", "RULE_SHEET", "check-before-sheet"
                elif source_phase == "after":
                    phase, action_class, evidence, keyword = "after", "AFTERCHECK", "RULE_SHEET", "check-after-sheet"
                elif source_phase == "rollback":
                    phase, action_class, evidence, keyword = "rollback", "ROLLBACK", "RULE_ROLLBACK_COLUMN", "rollback-column"
                elif evidence in ("MISSING", "UNRECOGNIZED_DESCRIPTION"):
                    task_rule = classify_task(task["name"], node_change_seen) if task else None
                    # A task named "Kiem tra ..." (Check ...) may still contain real writes (e.g. Juniper `delete ...`): syntax wins over the task name.
                    if task_rule and task_rule[0] in ("before", "after") and is_effective_change(command, txt(sheet.cell(row, expected_col).value)):
                        task_rule = None
                    if task_rule:
                        phase, action_class, evidence, keyword = task_rule
                    else:
                        phase, action_class, evidence, keyword = classify_without_action(
                            command, source_phase, node_change_seen, node_write_block,
                        )
                if node["name"] != UNKNOWN_NODE:
                    inventory.setdefault(node["name"], node)
                task_uid = task.get("uid") if task else None
                lane = "rollback" if source_phase == "rollback" else "main"
                step_uid = "step-" + stable_uid(artifact_uid, source, lane, resolved["name"], resolved.get("ip", ""), task_uid or "")
                steps.append({
                    "id": f"{source_phase}-{row}-{col}-{len(steps)}", "phase": phase, "source_phase": source_phase,
                    "uid": step_uid, "artifact_uid": artifact_uid,
                    "action_class": action_class, "classification_evidence": evidence, "action_keyword": keyword,
                    "action": action, "task_id": task["id"] if task else None, "task_uid": task_uid,
                    "task_name": task["name"] if task else msg("compat.bo_parser.task_name_unspecified"),
                    "node": resolved["name"], "ip": resolved["ip"], "command": command, "expected": txt(sheet.cell(row, expected_col).value),
                    "kind": "WRITE" if evidence == "RULE_WRITE_BLOCK" else classify(command), "source": source, "action_source": f"{sheet.title}!{sheet.cell(row, action_col).coordinate}",
                    "expected_source": f"{sheet.title}!{sheet.cell(row, expected_col).coordinate}", "row": row,
                    "execution_order": WORKFLOW_ORDER[source_phase] + row,
                    "field_states": {"command": value_state(command), "expected": value_state(sheet.cell(row, expected_col).value),
                                     "action": value_state(action), "node": "DECLARED_COMMON" if common_scope else "MISSING" if resolved["name"] == UNKNOWN_NODE else value_state(resolved["name"])},
                })

        for key, source_phase in (("check before change", "before"), ("execute", "change"), ("check after change", "after")):
            sheet = sheets[key]
            columns = detect_columns(sheet, source_phase)
            start_row = columns["header_row"] + 1
            merged_nodes = _merged_values(sheet, columns["node"])
            merged_actions = _merged_values(sheet, columns["action"])
            current_nodes, current_action, current_rollback_action, current_task = [], "", "", None
            last_node_text = None
            common_scope = False
            # Tracks the main Execute sequence per node. It resets at a green
            # task heading because each task has its own pre/change/post flow.
            change_seen_by_node = {}
            write_block_by_node = {}
            for row in range(start_row, sheet.max_row + 1):
                if source_phase == "change" and _is_task_row(sheet, row):
                    label = next(txt(sheet.cell(row, col).value) for col in range(1, min(17, sheet.max_column + 1)) if txt(sheet.cell(row, col).value))
                    task_source = f"{sheet.title}!{row}"
                    current_task = {"id": f"task-{len(tasks)+1}", "uid": "task-" + stable_uid(artifact_uid, task_source),
                                    "artifact_uid": artifact_uid, "name": label, "source": task_source}
                    current_task["classification"] = classify_task(label, False)
                    tasks.append(current_task); current_nodes, current_action, current_rollback_action = [], "", ""
                    common_scope = False
                    write_block_by_node = {}
                    continue
                raw_node = merged_nodes.get(row, sheet.cell(row, columns["node"]).value)
                if raw_node is not None:
                    current_nodes = split_nodes(raw_node)
                    common_scope = normalized_label(raw_node) == "thuc hien chung"
                    # The description column is often filled only in the first node block. A new node block must not
                    # inherit the last description of the previous block (e.g. a trailing "Check sau"), or every
                    # command of the later nodes is mis-phased and writes appear as after-checks.
                    if txt(raw_node) != last_node_text:
                        current_action = ""
                    last_node_text = txt(raw_node)
                # A blank row is only layout in many VIPA/manual MOPs.  Keep
                # the last merged/current node until a new node or task header
                # appears; otherwise commands in the same visual block lose
                # their node and are incorrectly reported as "Chung".
                raw_action = merged_actions.get(row, sheet.cell(row, columns["action"]).value)
                if raw_action is not None:
                    current_action = txt(raw_action)
                if source_phase == "change":
                    raw_rollback_action = sheet.cell(row, columns["rollback"].get("action", 11)).value
                    if raw_rollback_action is not None:
                        current_rollback_action = txt(raw_rollback_action)
                task = current_task if source_phase == "change" else {
                    "id": f"{source_phase}-checks", "uid": "task-" + stable_uid(artifact_uid, sheet.title, source_phase),
                    "artifact_uid": artifact_uid, "name": msg("compat.bo_parser.task_name_before_checks") if source_phase == "before" else msg("compat.bo_parser.task_name_after_checks"), "source": sheet.title,
                }
                command = txt(sheet.cell(row, columns["command"]).value)
                expected = txt(sheet.cell(row, columns["expected"]).value)
                add_step(sheet, row, columns["command"], columns["expected"], source_phase, current_action,
                         current_nodes, task, columns["action"], change_seen_by_node, write_block_by_node, common_scope,
                         action_inherited=(raw_action is None))
                # A context transition (such as FortiOS `config vdom` / `edit`
                # with expected NO CHECK) remains an Execute action, but does
                # not mark the node as changed. The first `get`/`show` after it
                # is therefore still a precheck under the fallback rule.
                if source_phase == "change" and is_effective_change(
                    command, expected,
                ):
                    for node in current_nodes:
                        change_seen_by_node[node["name"]] = True
                if source_phase == "change" and is_write_block_start(command):
                    for node in current_nodes:
                        write_block_by_node[node["name"]] = True
                if source_phase == "change" and is_write_block_end(command):
                    for node in current_nodes:
                        write_block_by_node[node["name"]] = False
                if source_phase == "change":
                    add_step(sheet, row, columns["rollback"].get("command", 12), columns["rollback"].get("expected", 13), "rollback", current_rollback_action, current_nodes, current_task, columns["rollback"].get("action", 11), common_scope=common_scope)

        # Preserve the CAB runbook sequence in the canonical output.  This is
        # deliberately done after classification: fallback needs to observe
        # the original row-by-row Execute sequence, while consumers need the
        # workflow sequence (before -> execute -> after -> rollback).
        steps.sort(key=lambda step: (step["execution_order"], step["source"], step["node"]))

        def finding(code, severity, title, detail, step=None):
            issues.append({"id": f"{code}-{len(issues)}", "code": code, "severity": severity, "title": title, "detail": detail,
                           "source": step["source"] if step else "MOP", "node": step["node"] if step else msg("compat.bo_parser.finding_whole_package"), "origin": "FILE"})

        expected = {"before": {"before", "manual"}, "after": {"after", "manual"}, "change": {"before", "change", "after", "manual"}, "rollback": {"rollback", "manual"}}
        for s in steps:
            incomplete = [key for key in ("command", "expected", "node") if s["field_states"][key] not in {"EXTRACTED", "DECLARED_COMMON"}]
            if "expected" in incomplete and COMMENT_LINE.match(s["command"] or ""):
                incomplete.remove("expected")   # a comment line (/* ... */) has nothing to check
            if incomplete:
                # a missing command or node makes the step unusable; a missing expected result is a documentation gap
                finding("INCOMPLETE_STEP", "HIGH" if set(incomplete) - {"expected"} else "MEDIUM",
                        msg("compat.bo_parser.finding_incomplete_step_title"), ", ".join(incomplete), s)
            if s["classification_evidence"] == "MISSING":
                finding("ACTION_PREFIX_MISSING", "HIGH", msg("compat.bo_parser.finding_action_prefix_missing_title"), msg("compat.bo_parser.finding_action_prefix_missing_detail"), s)
            elif s["classification_evidence"] == "UNRECOGNIZED_DESCRIPTION":
                finding("ACTION_PREFIX_UNRECOGNIZED", "HIGH", msg("compat.bo_parser.finding_action_prefix_unrecognized_title"), msg("compat.bo_parser.finding_action_prefix_unrecognized_detail"), s)
            elif s["classification_evidence"].startswith("RULE_"):
                finding("ACTION_RULE_INFERRED", "LOW", msg("compat.bo_parser.finding_action_rule_inferred_title"), msg("compat.bo_parser.finding_action_rule_inferred_detail"), s)
            # a step whose phase could not be inferred is not a conflict (ACTION_RULE_INFERRED already notes it)
            if s["phase"] != "unknown" and s["phase"] not in expected[s["source_phase"]]:
                finding("ACTION_PHASE_CONFLICT", "HIGH", msg("compat.bo_parser.finding_action_phase_conflict_title"), msg("compat.bo_parser.finding_action_phase_conflict_detail", action_class=s["action_class"], source_phase=s["source_phase"]), s)
            if s["phase"] in ("before", "after") and s["kind"] == "WRITE":
                finding("WRITE_IN_CHECK", "HIGH", msg("compat.bo_parser.finding_write_in_check_title"), msg("compat.bo_parser.finding_write_in_check_detail", command=s["command"]), s)
            if re.search(r"\$\{[^}]+\}", s["command"] + s["expected"]):
                finding("UNRESOLVED_PARAMETER", "HIGH", msg("compat.bo_parser.finding_unresolved_parameter_title"), msg("compat.bo_parser.finding_unresolved_parameter_detail", expected=s["expected"]), s)
            elif re.search(r"@\{[^}]+\}", s["command"] + s["expected"]):
                # VIPA variables (@{OldNextHop}) take a value captured by an earlier step at run time; not a template left unfilled
                finding("RUNTIME_VARIABLE", "INFO", msg("compat.bo_parser.finding_runtime_variable_title"),
                        msg("compat.bo_parser.finding_runtime_variable_detail", expected=s["expected"]), s)
            if re.match(r"^[<>]=?\s*\d", s["expected"]):
                finding("AMBIGUOUS_EXPECTED", "MEDIUM", msg("compat.bo_parser.finding_ambiguous_expected_title"), msg("compat.bo_parser.finding_ambiguous_expected_detail", expected=s["expected"]), s)
            if s["node"] == UNKNOWN_NODE and s["kind"] != "MANUAL":
                finding("MISSING_NODE", "HIGH", msg("compat.bo_parser.finding_missing_node_title"), msg("compat.bo_parser.finding_missing_node_detail"), s)

        route_state, contexts = {}, {}
        for s in (item for item in steps if item["source_phase"] == "change"):
            command = s["command"]
            if command.lower().startswith("vrf context "): contexts[s["node"]] = command.split()[-1]
            if command.lower() == "end": contexts[s["node"]] = "default"
            route = re.match(r"^ip route (\d+\.\d+\.\d+\.\d+/\d+)\s+\S+\s+(\d+\.\d+\.\d+\.\d+)\b", command, re.I)
            if route: route_state[(s["node"], route[1], contexts.get(s["node"], "default"))] = (route[2], s["source"])
            check = re.match(r"^show ip route (\d+\.\d+\.\d+\.\d+/\d+)", command, re.I)
            expected_hop, vrf = re.search(r"next-hop\s+(\d+\.\d+\.\d+\.\d+)", s["expected"], re.I), re.search(r"\bvrf\s+(\S+)", command, re.I)
            if check and expected_hop:
                prior = route_state.get((s["node"], check[1], vrf[1] if vrf else "default"))
                if prior and prior[0] != expected_hop[1]:
                    finding("NEXT_HOP_MISMATCH", "HIGH", msg("compat.bo_parser.finding_next_hop_mismatch_title"), msg("compat.bo_parser.finding_next_hop_mismatch_detail", prior_source=prior[1], prior_value=prior[0], expected_source=s["expected_source"], expected_hop=expected_hop[1]), s)
        for node in inventory:
            if not any(s["node"] == node and s["phase"] == "before" and s["kind"] == "READ_CANDIDATE" for s in steps):
                finding("MISSING_PRECHECK", "MEDIUM", msg("compat.bo_parser.finding_missing_precheck_title"), msg("compat.bo_parser.finding_missing_precheck_detail", node=node))
        return {"filename": display_name or path.name, "hash": file_hash, "artifact_uid": artifact_uid, "mop_code": mop_code, "declared_nodes": declared_nodes,
                "nodes": list(inventory.values()), "tasks": tasks, "steps": steps, "findings": issues, "sheets": [s.title for s in book],
                "ignored_rows": ignored_rows,
                "coverage": {"parsed_steps": len(steps), "ignored_rows": len(ignored_rows)},
                "parser_contract": {"action_prefixes": [name for _, name, _ in ACTION_PREFIXES], "version": "2.1"}}
    finally:
        book.close()
