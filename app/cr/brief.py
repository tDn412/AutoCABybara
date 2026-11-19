"""5W1H brief of a CR's GNOC general information (CR name, description, time, impact, executor/unit).

Rule-based first: the GNOC description follows a numbered template (1 What, 2 Why, 3 When, 4 Where, 5 Who,
6 How), so sections are cut by their headings and every line of the brief keeps its source text. Structured
fields add facts the free text lacks, and code checks flag what does not agree with the rest of the CR.
An optional LLM pass (app/cr/general_info.condense) only shortens these sections; it never adds facts.
Missing information stays the MISSING_TEXT placeholder; nothing is inferred to fill it.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.text import msg, term

KEYS = ("what", "why", "when", "where", "who", "how")
LABELS = {"what": msg("cr.brief.label_what"), "why": msg("cr.brief.label_why"), "when": msg("cr.brief.label_when"),
          "where": msg("cr.brief.label_where"), "who": msg("cr.brief.label_who"), "how": msg("cr.brief.label_how")}
MISSING_TEXT = msg("cr.brief.missing_text")
MAX_SECTION_CHARS = 400


class GeneralInfo(BaseModel):
    """What the BO pastes from the GNOC "Impact information" screen. Only the description is required."""
    title: str = ""
    description: str = Field(min_length=1, max_length=20000)
    cr_start: str = ""            # CR start time (dd/mm/yyyy HH:MM[:SS])
    cr_end: str = ""              # CR end time
    exec_start: str = ""          # Execution start time
    exec_end: str = ""            # Execution end time
    impact_level: str = ""        # Impact level (Low / Medium / High...)
    service_impact: str = ""      # Has service impact: Yes / No
    impact_type: str = ""         # Impact type (Night [00:00:00 - 04:30:00]...)
    process: str = ""             # CR process
    task: str = ""                # CR task
    executor_unit: str = ""       # Executing unit
    executor: str = ""            # Executor
    creator: str = ""             # Creator
    creator_unit: str = ""        # Creator's unit


class BriefSection(BaseModel):
    key: Literal["what", "why", "when", "where", "who", "how"]
    label: str
    text: str
    state: Literal["EXTRACTED", "FROM_FIELDS", "CONDENSED", "MISSING"]
    sources: list[str] = Field(default_factory=list, description="Exact source text behind this section")
    facts: list[str] = Field(default_factory=list, description="Facts from the structured GNOC fields")
    quotes: list[str] = Field(default_factory=list, description="LLM sentences' supporting quotes (CONDENSED only)")
    rule_text: str | None = Field(default=None, description="Rule-based text when the LLM version is shown")


class BriefWarning(BaseModel):
    code: str
    section: str
    message: str
    evidence: list[str] = Field(default_factory=list)


class CRBrief(BaseModel):
    cr_id: str
    status: Literal["COMPLETE", "PARTIAL", "NOT_AVAILABLE"]
    sections: list[BriefSection] = Field(default_factory=list)
    warnings: list[BriefWarning] = Field(default_factory=list)
    llm: dict = Field(default_factory=dict, description="Status of the optional LLM condensing pass")
    info_id: int | None = None
    source: Literal["BO_ENTERED", "GNOC_API"] | None = Field(default=None, description="Where the general information came from")
    entered_by: str | None = None
    entered_at: str | None = None
    input_hash: str | None = None


# ---------------------------------------------------------------------------
# Section parsing
# ---------------------------------------------------------------------------

def fold(text: str) -> str:
    """Lower case without Vietnamese diacritics, for matching headings and phrases."""
    text = unicodedata.normalize("NFD", str(text).lower()).replace(term("cr.brief.dd_char"), "d")
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


HEADING_HINTS = {
    "what": ("(what)", "noi dung cong viec"),
    "why": ("(why)", "nguyen nhan"),
    "when": ("(when)", "thoi gian thuc hien"),
    "where": ("(where)", "pham vi"),
    "who": ("(who)", "nguoi yeu cau"),
    "how": ("(how)", "cach thuc"),
}
NUMBERED = re.compile(r"^\s*([1-6])\s*[.)/:-]\s*\S")
UI_NOISE = {"hien thi it hon", "hien thi them", "xem them", "thu gon"}


def _heading_key(line: str) -> str | None:
    folded = fold(line)
    for key, hints in HEADING_HINTS.items():
        if any(h in folded for h in hints) and (NUMBERED.match(line) or "(" + key + ")" in folded):
            return key
    match = NUMBERED.match(line)
    if match and len(line) < 160 and line.rstrip().endswith(":"):
        return KEYS[int(match.group(1)) - 1]
    return None


def parse_sections(description: str) -> dict[str, list[str]]:
    """Lines under each 5W1H heading of the GNOC template. A section seen twice keeps both parts."""
    sections: dict[str, list[str]] = {}
    current = None
    for raw in str(description).replace("\r", "").split("\n"):
        line = raw.strip().strip("`").strip()
        if not line or fold(line) in UI_NOISE:
            continue
        key = _heading_key(line)
        if key:
            current = key
            sections.setdefault(key, [])
            rest = line.split(":", 1)[1].strip() if ":" in line else ""
            if rest and not rest.startswith("("):
                sections[key].append(rest)
            continue
        if current:
            sections[current].append(line)
    return sections


_BULLET_STRIP = re.compile(term("cr.brief.bullet_strip_pattern"))


def _clean(line: str) -> str:
    return _BULLET_STRIP.sub("", line).strip()


# ---------------------------------------------------------------------------
# Field helpers
# ---------------------------------------------------------------------------

DATE_FORMATS = ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M")


def parse_time(value: str) -> datetime | None:
    value = str(value or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def _fmt_window(start: str, end: str) -> str:
    a, b = parse_time(start), parse_time(end)
    if a and b:
        a_str = f"{a:%d/%m/%Y %H:%M}"
        b_str = f"{b:%H:%M}" if a.date() == b.date() else f"{b:%d/%m/%Y %H:%M}"
        return msg("cr.brief.dash_range", a=a_str, b=b_str)
    return msg("cr.brief.dash_range", a=start or "?", b=end or "?")


TIME_RANGE = re.compile(term("cr.brief.time_range_pattern"), re.I)


def text_time_range(lines: list[str]) -> tuple[int, int, str] | None:
    """First 'HHhMM - HHhMM' range in the When text, as minutes of the day."""
    for line in lines:
        match = TIME_RANGE.search(line)
        if match:
            h1, m1, h2, m2 = match.groups()
            if int(h1) < 24 and int(h2) < 24:
                return int(h1) * 60 + int(m1 or 0), int(h2) * 60 + int(m2 or 0), match.group(0)
    return None


def _minutes(moment: datetime) -> int:
    return moment.hour * 60 + moment.minute


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


NODE_TOKEN = re.compile(r"\b[A-Z0-9]+(?:[_.-][A-Z0-9]+){2,}\b")


def node_names(lines: list[str]) -> list[str]:
    """Device-like names (several upper-case parts joined by _ . -) in order of appearance."""
    seen: dict[str, None] = {}
    for line in lines:
        for token in NODE_TOKEN.findall(line):
            if any(c.isalpha() for c in token):
                seen.setdefault(token, None)
    return list(seen)


def collapse_nodes(names: list[str]) -> str:
    """GVM_LEAF_15 ... GVM_LEAF_24 -> 'GVM_LEAF_{15...24} (10 node)'; other names are listed."""
    if not names:
        return ""
    groups: dict[str, list[str]] = {}
    others = []
    for name in names:
        match = re.match(r"^(.*?)(\d+)$", name)
        if match:
            groups.setdefault(match.group(1), []).append(match.group(2))
        else:
            others.append(name)
    parts = []
    for prefix, numbers in groups.items():
        if len(numbers) == 1:
            parts.append(prefix + numbers[0])
        else:
            ordered = sorted(set(numbers), key=int)
            contiguous = int(ordered[-1]) - int(ordered[0]) + 1 == len(ordered)
            inner = f"{ordered[0]}\u2026{ordered[-1]}" if contiguous else ",".join(ordered)
            parts.append(f"{prefix}{{{inner}}}")
    shown = parts + others
    text = ", ".join(shown[:6]) + (msg("cr.brief.node_more_groups", count=len(shown) - 6) if len(shown) > 6 else "")
    return f"{text} ({len(names)} node)"


def _shorten(lines: list[str]) -> str:
    text = "; ".join(_clean(line).rstrip(" .;") for line in lines if _clean(line).rstrip(" .;"))
    return text if len(text) <= MAX_SECTION_CHARS else text[:MAX_SECTION_CHARS - 1].rstrip() + "\u2026"


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

NO_SERVICE_IMPACT = re.compile(r"khong anh huong dich vu|dich vu (bi )?anh huong\s*:\s*khong|anh huong dich vu\s*:\s*khong")
DIRECTIVE_ONLY = re.compile(r"^(theo )?(chi dao|yeu cau|de nghi|ke hoach)\b")
NO_IMPACT_LEVELS = {"", "khong", "khong anh huong", "none", "khong co"}


def _why_is_directive_only(lines: list[str]) -> bool:
    text = fold(" ".join(_clean(line) for line in lines)).strip(" .")
    return bool(text) and bool(DIRECTIVE_ONLY.match(text)) and len(text.split()) <= 12


def checks(info: GeneralInfo, sections: dict[str, list[str]], mop_nodes: list[str]) -> list[BriefWarning]:
    out: list[BriefWarning] = []
    for key in KEYS:
        if not any(_clean(line) for line in sections.get(key, [])):
            out.append(BriefWarning(code="MISSING_SECTION", section=key, message=msg("cr.brief.missing_section", label=LABELS[key])))

    # When: the time written in the description against the approved CR window and the execution window
    cr_start, cr_end = parse_time(info.cr_start), parse_time(info.cr_end)
    ex_start, ex_end = parse_time(info.exec_start), parse_time(info.exec_end)
    written = text_time_range(sections.get("when", []))
    if written and cr_start and cr_end:
        start, end, quote = written
        if (start, end) != (_minutes(cr_start), _minutes(cr_end)):
            out.append(BriefWarning(
                code="WHEN_TEXT_VS_CR_WINDOW", section="when",
                message=msg("cr.brief.when_text_vs_window", desc_start=_hhmm(start), desc_end=_hhmm(end),
                           cr_start=_hhmm(_minutes(cr_start)), cr_end=_hhmm(_minutes(cr_end))),
                evidence=[quote, msg("cr.brief.cr_window_evidence", start=info.cr_start, end=info.cr_end)]))
    if cr_start and cr_end and ex_start and ex_end and not (cr_start <= ex_start and ex_end <= cr_end):
        out.append(BriefWarning(code="EXEC_OUTSIDE_CR_WINDOW", section="when",
                                message=msg("cr.brief.exec_outside_window"),
                                evidence=[msg("cr.brief.exec_window_evidence", start=info.exec_start, end=info.exec_end),
                                          msg("cr.brief.cr_window_evidence_short", start=info.cr_start, end=info.cr_end)]))

    # Impact: "no service impact" in the text against the impact fields
    claims_none = next((_clean(line) for line in info.description.splitlines() if NO_SERVICE_IMPACT.search(fold(line))), None)
    level = fold(info.impact_level).strip()
    if claims_none and level not in NO_IMPACT_LEVELS:
        out.append(BriefWarning(code="IMPACT_TEXT_VS_LEVEL", section="when",
                                message=msg("cr.brief.impact_text_vs_level", level=info.impact_level),
                                evidence=[claims_none, msg("cr.brief.impact_level_evidence", level=info.impact_level)]))
    if claims_none and fold(info.service_impact).strip() == "co":
        out.append(BriefWarning(code="IMPACT_TEXT_VS_FLAG", section="when",
                                message=msg("cr.brief.impact_text_vs_flag"),
                                evidence=[claims_none, msg("cr.brief.service_impact_yes")]))

    # Why: an instruction is not a technical reason
    if _why_is_directive_only(sections.get("why", [])):
        out.append(BriefWarning(code="WHY_DIRECTIVE_ONLY", section="why",
                                message=msg("cr.brief.why_directive_only"),
                                evidence=[_shorten(sections["why"])]))

    # Where: nodes named in the description against the MOP
    described = node_names(sections.get("where", []))
    if described and mop_nodes:
        mop = {fold(n).strip(): n for n in mop_nodes if n}
        listed = {fold(n): n for n in described}
        not_in_mop = [listed[k] for k in listed if k not in mop]
        not_described = [mop[k] for k in mop if k not in listed and node_names([mop[k]])]
        if not_in_mop:
            out.append(BriefWarning(code="WHERE_NODE_NOT_IN_MOP", section="where",
                                    message=msg("cr.brief.where_node_not_in_mop", count=len(not_in_mop)), evidence=[collapse_nodes(not_in_mop)]))
        if not_described:
            out.append(BriefWarning(code="MOP_NODE_NOT_IN_WHERE", section="where",
                                    message=msg("cr.brief.mop_node_not_in_where", count=len(not_described)), evidence=[collapse_nodes(not_described)]))
    return out


# ---------------------------------------------------------------------------
# Brief
# ---------------------------------------------------------------------------

def _facts(info: GeneralInfo, key: str, sections: dict[str, list[str]], mop_nodes: list[str]) -> list[str]:
    facts: list[str] = []
    if key == "what":
        facts += [msg("cr.brief.fact_task", task=info.task)] if info.task else []
        facts += [msg("cr.brief.fact_process", process=info.process)] if info.process else []
    elif key == "when":
        if info.cr_start or info.cr_end:
            facts.append(msg("cr.brief.fact_cr_window", window=_fmt_window(info.cr_start, info.cr_end)))
        if info.exec_start or info.exec_end:
            facts.append(msg("cr.brief.fact_exec_window", window=_fmt_window(info.exec_start, info.exec_end)))
        facts += [msg("cr.brief.fact_impact_type", impact_type=info.impact_type)] if info.impact_type else []
        facts += [msg("cr.brief.impact_level_evidence", level=info.impact_level)] if info.impact_level else []
        facts += [msg("cr.brief.fact_service_impact", value=info.service_impact)] if info.service_impact else []
    elif key == "where":
        facts += [msg("cr.brief.fact_mop_node_count", count=len(set(mop_nodes)))] if mop_nodes else []
    elif key == "who":
        if info.executor or info.executor_unit:
            facts.append(msg("cr.brief.fact_executor", value=" \u00b7 ".join(x for x in (info.executor, info.executor_unit) if x)))
        if info.creator or info.creator_unit:
            facts.append(msg("cr.brief.fact_creator", value=" \u00b7 ".join(x for x in (info.creator, info.creator_unit) if x)))
    return facts


def _section_text(key: str, lines: list[str], info: GeneralInfo) -> str:
    if key == "where":
        names = node_names(lines)
        rest = [line for line in lines if not node_names([line])]
        parts = ([collapse_nodes(names)] if names else []) + ([_shorten(rest)] if rest else [])
        return "; ".join(p for p in parts if p)
    if key == "what" and not lines and info.title:
        return info.title
    return _shorten(lines)


def input_hash(info: GeneralInfo, mop_nodes: list[str]) -> str:
    payload = json.dumps({"info": info.model_dump(), "nodes": sorted(mop_nodes)}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def build_brief(cr_id: str, info: GeneralInfo | None, mop_nodes: list[str]) -> CRBrief:
    if info is None:
        return CRBrief(cr_id=cr_id, status="NOT_AVAILABLE")
    sections = parse_sections(info.description)
    if not sections and info.description.strip():
        sections = {"what": [line for line in info.description.splitlines() if line.strip()][:6]}
    out = []
    for key in KEYS:
        lines = sections.get(key, [])
        text = _section_text(key, lines, info)
        facts = _facts(info, key, sections, [n for n in mop_nodes if n])
        state = "EXTRACTED" if text else "FROM_FIELDS" if facts else "MISSING"
        if key == "what" and not lines and info.title:
            lines = [info.title]
        out.append(BriefSection(key=key, label=LABELS[key], text=text or ("; ".join(facts) if facts else MISSING_TEXT),
                                state=state, sources=[_clean(line) for line in lines if _clean(line)][:40], facts=facts))
    warnings = checks(info, sections, mop_nodes)
    missing = sum(section.state == "MISSING" for section in out)
    return CRBrief(cr_id=cr_id, status="COMPLETE" if not missing else "PARTIAL", sections=out, warnings=warnings,
                   input_hash=input_hash(info, mop_nodes))


def to_markdown(brief: CRBrief) -> str:
    """Section for the exported CAB report."""
    if brief.status == "NOT_AVAILABLE":
        return msg("cr.brief.markdown_heading") + "\n" + msg("cr.brief.not_available_note")
    origin = (msg("cr.brief.origin_gnoc_api", entered_by=brief.entered_by) if brief.source == "GNOC_API"
              else msg("cr.brief.origin_bo_entered", entered_by=brief.entered_by or "\u2014", entered_at=brief.entered_at or "\u2014"))
    lines = [msg("cr.brief.markdown_heading"), origin]
    for section in brief.sections:
        tag = {"CONDENSED": msg("cr.brief.tag_condensed"), "MISSING": msg("cr.brief.tag_missing")}.get(section.state, "")
        lines.append(f"- **{section.label}**{tag}: {section.text}")
        lines += [f"  - {fact}" for fact in section.facts]
    if brief.warnings:
        lines += ["", msg("cr.brief.review_heading")] + [f"- {w.message}" for w in brief.warnings]
    return "\n".join(lines)
