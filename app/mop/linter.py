import re
from typing import Optional
from .models import (
    LinterCategory,
    LinterFinding,
    LinterSeverity,
    MOPBundle,
    MOPLintResult,
    MOPStep,
    MOPStepType,
)


class MOPLinter:
    """
    5-layer comprehensive command & MOP linter:
    1. Lexical & Unicode Sanitizer
    2. Syntax & Grammar Parser
    3. Destructive Command Guardrails
    4. Operational Completeness & Placeholders
    5. Bijective Rollback & Dependency Pairing
    """

    # Unicode dash variants that often get auto-formatted from '--' or '-'
    DASH_VARIANTS = {
        "\u2010": "-",  # Hyphen
        "\u2012": "-",  # Figure dash
        "\u2013": "--", # En-dash (very common in Word for double-hyphen)
        "\u2014": "--", # Em-dash
        "\u2015": "--", # Horizontal bar
        "\u2212": "-",  # Minus sign
    }

    # Smart quote variants
    QUOTE_VARIANTS = {
        "\u201c": '"', # Left double quotation mark
        "\u201d": '"', # Right double quotation mark
        "\u2018": "'", # Left single quotation mark
        "\u2019": "'", # Right single quotation mark
    }

    # Invisible whitespace variants
    INVISIBLE_CHARS = {
        "\u00a0": " ", # Non-breaking space (NBSP)
        "\u200b": "",  # Zero-width space
        "\ufeff": "",  # Byte order mark / Zero-width no-break space
    }

    # Common placeholders
    PLACEHOLDER_PATTERNS = [
        re.compile(r"<[A-Za-z0-9_\-]+>"),
        re.compile(r"\[[A-Za-z_][A-Za-z0-9_\-]*\]"),   # [IP], not a regex range like [4-6]
        re.compile(r"\b(TODO|CHANGEME|FIXME|XXX)\b", re.IGNORECASE),
        re.compile(r"\b(x\.x\.x\.x|10\.x\.x\.x|192\.168\.x\.x)\b", re.IGNORECASE),
    ]

    def lint_bundle(self, bundle: MOPBundle) -> MOPLintResult:
        findings: list[LinterFinding] = []
        sanitized_commands: dict[int, str] = {}

        # 1. Lint each step individually
        all_steps = (
            bundle.pre_checks
            + bundle.execution_steps
            + bundle.post_checks
            + bundle.rollback_steps
        )

        for step in all_steps:
            if step.command:
                # Layer 1: Lexical
                lexical_findings, sanitized = self._lint_lexical(step)
                findings.extend(lexical_findings)
                if sanitized and sanitized != step.command:
                    sanitized_commands[step.step_no] = sanitized

                # Layer 2: Syntax
                findings.extend(self._lint_syntax(step, sanitized or step.command))

                # Layer 3: Destructive Guardrails
                findings.extend(self._lint_destructive(step, sanitized or step.command))

                # Layer 4: Placeholders in command
                findings.extend(self._lint_placeholders(step, sanitized or step.command))

        # Layer 4: Operational Completeness (Checklist & Pre-check sufficiency)
        findings.extend(self._lint_operational_completeness(bundle))

        # Layer 5: Bijective Rollback Pairing
        findings.extend(self._lint_rollback_pairing(bundle))

        # Calculate severity counts
        error_count = sum(1 for f in findings if f.severity == LinterSeverity.ERROR)
        warning_count = sum(1 for f in findings if f.severity == LinterSeverity.WARNING)
        info_count = sum(1 for f in findings if f.severity == LinterSeverity.INFO)

        # Recommendation logic
        if error_count > 0:
            recommendation = "REJECT_AND_FIX"
        elif warning_count > 0:
            recommendation = "REQUIRES_BO_REVIEW"
        else:
            recommendation = "AUTO_APPROVAL_RECOMMENDED"

        return MOPLintResult(
            mop_id=bundle.mop_id,
            title=bundle.title,
            is_valid=(error_count == 0),
            error_count=error_count,
            warning_count=warning_count,
            info_count=info_count,
            findings=findings,
            recommendation=recommendation,
            sanitized_commands=sanitized_commands,
        )

    # -------------------------------------------------------------------------
    # Layer 1: Lexical & Unicode Sanitization
    # -------------------------------------------------------------------------
    def _lint_lexical(self, step: MOPStep) -> tuple[list[LinterFinding], str]:
        findings: list[LinterFinding] = []
        cmd = step.command or ""
        sanitized = cmd

        # Check for unicode dashes
        for dash_char, replacement in self.DASH_VARIANTS.items():
            if dash_char in cmd:
                findings.append(
                    LinterFinding(
                        id=f"LEX-DASH-{step.step_no}",
                        category=LinterCategory.LEXICAL_FORMATTING,
                        severity=LinterSeverity.ERROR,
                        step_number=step.step_no,
                        command=cmd,
                        message=(
                            f"Unicode typography dash '{dash_char}' (U+{ord(dash_char):04X}) "
                            f"detected. Shell will fail to parse options."
                        ),
                        suggestion=f"Replace '{dash_char}' with standard ASCII '{replacement}'",
                        evidence=f"Found in step {step.step_no}: '{cmd}'",
                    )
                )
                sanitized = sanitized.replace(dash_char, replacement)

        # Check for smart quotes
        for quote_char, replacement in self.QUOTE_VARIANTS.items():
            if quote_char in cmd:
                findings.append(
                    LinterFinding(
                        id=f"LEX-QUOTE-{step.step_no}",
                        category=LinterCategory.LEXICAL_FORMATTING,
                        severity=LinterSeverity.ERROR,
                        step_number=step.step_no,
                        command=cmd,
                        message=(
                            f"Smart/curly quote '{quote_char}' (U+{ord(quote_char):04X}) "
                            f"detected. Shell will treat this as a literal character rather than string quote."
                        ),
                        suggestion=f"Replace '{quote_char}' with standard ASCII '{replacement}'",
                        evidence=f"Found in step {step.step_no}: '{cmd}'",
                    )
                )
                sanitized = sanitized.replace(quote_char, replacement)

        # Check for invisible non-breaking spaces or zero-width chars
        for inv_char, replacement in self.INVISIBLE_CHARS.items():
            if inv_char in cmd:
                char_name = "Non-breaking space (NBSP)" if inv_char == "\u00a0" else "Zero-width character"
                findings.append(
                    LinterFinding(
                        id=f"LEX-INVISIBLE-{step.step_no}",
                        category=LinterCategory.LEXICAL_FORMATTING,
                        severity=LinterSeverity.ERROR,
                        step_number=step.step_no,
                        command=cmd,
                        message=(
                            f"{char_name} (U+{ord(inv_char):04X}) detected. "
                            f"Bash will fail to recognize command boundaries (e.g. 'command not found')."
                        ),
                        suggestion="Replace invisible whitespace with standard ASCII space",
                        evidence=f"Found invisible char U+{ord(inv_char):04X} in step {step.step_no}",
                    )
                )
                sanitized = sanitized.replace(inv_char, replacement)

        # Check for multiline trailing spaces after backslash: `\   \n`
        if re.search(r"\\\s+[^\S\r\n]*(\r?\n|$)", cmd):
            findings.append(
                LinterFinding(
                    id=f"LEX-TRAILING-BSLASH-{step.step_no}",
                    category=LinterCategory.LEXICAL_FORMATTING,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Trailing whitespace detected after continuation backslash '\\'. Shell will execute prematurely.",
                    suggestion="Remove spaces immediately following backslash",
                    evidence=cmd,
                )
            )

        return findings, sanitized

    # -------------------------------------------------------------------------
    # Layer 2: Syntax & Grammar Parser
    # -------------------------------------------------------------------------
    def _lint_syntax(self, step: MOPStep, cmd: str) -> list[LinterFinding]:
        findings: list[LinterFinding] = []

        # 1. Check unbalanced single/double quotes
        # Simple balanced quote check (handling escaped quotes)
        def count_unescaped(s: str, char: str) -> int:
            count = 0
            escaped = False
            for c in s:
                if c == "\\":
                    escaped = not escaped
                elif c == char and not escaped:
                    count += 1
                else:
                    escaped = False
            return count

        if count_unescaped(cmd, "'") % 2 != 0:
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-QUOTE-SINGLE-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Unbalanced single quote (') detected in command line.",
                    suggestion="Ensure every opened single quote has a corresponding closing quote.",
                    evidence=cmd,
                )
            )

        if count_unescaped(cmd, '"') % 2 != 0:
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-QUOTE-DOUBLE-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message='Unbalanced double quote (") detected in command line.',
                    suggestion='Ensure every opened double quote has a corresponding closing quote.',
                    evidence=cmd,
                )
            )

        # 2. Check unbalanced parenthesis / braces
        if cmd.count("(") != cmd.count(")"):
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-PAREN-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Unbalanced parentheses '()' detected in command line.",
                    evidence=cmd,
                )
            )

        if cmd.count("{") != cmd.count("}"):
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-BRACE-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Unbalanced braces '{}' detected in command line.",
                    evidence=cmd,
                )
            )

        # 3. Domain-specific CLI checks
        # Brocade SAN: portdisable without port specification
        if re.match(r"^\s*portdisable\s*$", cmd, re.IGNORECASE):
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-CLI-BROCADE-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Brocade SAN 'portdisable' command is missing port identifier (e.g. 'portdisable 1/12').",
                    suggestion="Specify slot/port or index: 'portdisable <slot/port>'",
                    evidence=cmd,
                )
            )

        # Cisco/Huawei: shutdown without interface context or argument
        if re.match(r"^\s*(no\s+)?shutdown\s*$", cmd, re.IGNORECASE):
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-CLI-NET-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.WARNING,
                    step_number=step.step_no,
                    command=cmd,
                    message="Standalone 'shutdown' or 'no shutdown' command detected without explicit interface context.",
                    suggestion="Verify that interface is explicitly configured before issuing shutdown.",
                    evidence=cmd,
                )
            )

        # Linux: systemctl without service name
        if re.match(r"^\s*systemctl\s+(start|stop|restart|reload|status|enable|disable)\s*$", cmd):
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-SYSTEMCTL-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Command 'systemctl' is missing unit/service name.",
                    suggestion="Provide service name: e.g., 'systemctl restart nginx'",
                    evidence=cmd,
                )
            )

        # SQL: Unbounded UPDATE or DELETE without WHERE
        if re.search(r"\bUPDATE\s+\S+\s+SET\b", cmd, re.IGNORECASE) and not re.search(r"\bWHERE\b", cmd, re.IGNORECASE):
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-SQL-UPDATE-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="SQL UPDATE statement has no WHERE clause; this will overwrite all rows.",
                    suggestion="Add explicit WHERE clause or limit to target primary key.",
                    evidence=cmd,
                )
            )

        if re.search(r"\bDELETE\s+FROM\s+\S+\b", cmd, re.IGNORECASE) and not re.search(r"\bWHERE\b", cmd, re.IGNORECASE):
            findings.append(
                LinterFinding(
                    id=f"SYNTAX-SQL-DELETE-{step.step_no}",
                    category=LinterCategory.SYNTAX_GRAMMAR,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="SQL DELETE statement has no WHERE clause; this will purge the entire table.",
                    suggestion="Add explicit WHERE clause to constrain deletion.",
                    evidence=cmd,
                )
            )

        return findings

    # -------------------------------------------------------------------------
    # Layer 3: Destructive Command Guardrails
    # -------------------------------------------------------------------------
    def _lint_destructive(self, step: MOPStep, cmd: str) -> list[LinterFinding]:
        findings: list[LinterFinding] = []

        # 1. Unbounded rm -rf
        if re.search(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+(/|\./|\*|\./\*|\.\./\*)(\s|$)", cmd):
            findings.append(
                LinterFinding(
                    id=f"GUARD-RM-ROOT-{step.step_no}",
                    category=LinterCategory.DESTRUCTIVE_GUARDRAIL,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Catastrophic recursive deletion detected ('rm -rf /' or root wildcard).",
                    suggestion="Specify an absolute, non-root directory path explicitly.",
                    evidence=cmd,
                )
            )

        # rm -rf $VAR/* without variable existence check
        if re.search(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+\$[a-zA-Z0-9_]+(/\*|\b)", cmd):
            findings.append(
                LinterFinding(
                    id=f"GUARD-RM-VAR-{step.step_no}",
                    category=LinterCategory.DESTRUCTIVE_GUARDRAIL,
                    severity=LinterSeverity.WARNING,
                    step_number=step.step_no,
                    command=cmd,
                    message="Recursive deletion uses unvalidated environment variable (if variable is empty, it resolves to root).",
                    suggestion="Use '${VAR:?error}/path' to guard against unset variable expansion.",
                    evidence=cmd,
                )
            )

        # 2. Raw block device overwrite
        if re.search(r"\bdd\s+.*of=/dev/(sd[a-z]|nvme[0-9]+n[0-9]+|vd[a-z])\b(?!\d)", cmd):
            findings.append(
                LinterFinding(
                    id=f"GUARD-RAW-DISK-DD-{step.step_no}",
                    category=LinterCategory.DESTRUCTIVE_GUARDRAIL,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Command 'dd' writes directly to whole raw block device, destroying partition table.",
                    suggestion="Verify target device partition (e.g. /dev/sdb1) and ensure backup is confirmed.",
                    evidence=cmd,
                )
            )

        if re.search(r"\bmkfs(\.[a-zA-Z0-9]+)?\s+/dev/(sd[a-z]|nvme[0-9]+n[0-9]+|vd[a-z])\b(?!\d)", cmd):
            findings.append(
                LinterFinding(
                    id=f"GUARD-RAW-DISK-MKFS-{step.step_no}",
                    category=LinterCategory.DESTRUCTIVE_GUARDRAIL,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Formatting raw disk device directly without partition alignment.",
                    suggestion="Format partition instead (e.g. /dev/sdb1).",
                    evidence=cmd,
                )
            )

        # 3. Production firewall flush
        if re.search(r"\biptables\s+(-F|--flush)\b", cmd) or re.search(r"\bnft\s+flush\s+ruleset\b", cmd):
            findings.append(
                LinterFinding(
                    id=f"GUARD-FIREWALL-FLUSH-{step.step_no}",
                    category=LinterCategory.DESTRUCTIVE_GUARDRAIL,
                    severity=LinterSeverity.ERROR,
                    step_number=step.step_no,
                    command=cmd,
                    message="Command flushes all firewall rules; this will drop active sessions and expose all ports.",
                    suggestion="Flush only specific user-defined chain or update target rule individually.",
                    evidence=cmd,
                )
            )

        # 4. Immediate reboot/shutdown in execution
        if re.search(r"\b(reboot|shutdown\s+-h\s+now|init\s+0|poweroff)\b", cmd):
            findings.append(
                LinterFinding(
                    id=f"GUARD-UNANNOUNCED-REBOOT-{step.step_no}",
                    category=LinterCategory.DESTRUCTIVE_GUARDRAIL,
                    severity=LinterSeverity.WARNING,
                    step_number=step.step_no,
                    command=cmd,
                    message="Immediate system reboot or shutdown detected.",
                    suggestion="Ensure maintenance window is active and running services are gracefully drained.",
                    evidence=cmd,
                )
            )

        return findings

    # -------------------------------------------------------------------------
    # Layer 4: Operational Completeness & Placeholders
    # -------------------------------------------------------------------------
    def _lint_placeholders(self, step: MOPStep, cmd: str) -> list[LinterFinding]:
        findings: list[LinterFinding] = []
        # quoted text is literal (descriptions, regexes such as "...t [4-6][0-9]{4}" in JunOS event-options)
        cmd = re.sub(r'"[^"]*"', '""', cmd)

        for pattern in self.PLACEHOLDER_PATTERNS:
            match = pattern.search(cmd)
            if match:
                token = match.group(0)
                findings.append(
                    LinterFinding(
                        id=f"OP-PLACEHOLDER-{step.step_no}",
                        category=LinterCategory.OPERATIONAL_COMPLETENESS,
                        severity=LinterSeverity.ERROR,
                        step_number=step.step_no,
                        command=cmd,
                        message=f"Unresolved template placeholder '{token}' found in command.",
                        suggestion="Replace placeholder with actual production parameter before CAB submission.",
                        evidence=f"Matched '{token}' in step {step.step_no}",
                    )
                )

        return findings

    def _lint_operational_completeness(self, bundle: MOPBundle) -> list[LinterFinding]:
        findings: list[LinterFinding] = []

        # Check if hardware / link / SFP operation has multipath / redundancy pre-check
        is_hardware_or_link_op = any(
            re.search(r"\b(sfp|module|hba|portdisable|fiber|cable|transceiver|controller)\b", step.command or "", re.IGNORECASE)
            or re.search(r"\b(sfp|module|hba|port|fiber|cable)\b", step.title or "", re.IGNORECASE)
            for step in bundle.execution_steps
        ) or (bundle.action_type and "SFP" in bundle.action_type.upper())

        if is_hardware_or_link_op:
            has_multipath_precheck = any(
                re.search(r"\b(multipath|powermt|path|link|redundancy|switchshow|islshow|fabric)\b", (step.command or "") + " " + step.title, re.IGNORECASE)
                for step in bundle.pre_checks
            )
            if not has_multipath_precheck:
                findings.append(
                    LinterFinding(
                        id="OP-MISSING-MULTIPATH-PRECHECK",
                        category=LinterCategory.OPERATIONAL_COMPLETENESS,
                        severity=LinterSeverity.WARNING,  # keyword guess (module/controller also match router CLI): attention, not a blocker
                        message=(
                            "MOP involves SAN/SFP/Port physical operation but lacks pre-check for redundant path status "
                            "(e.g., 'multipath -ll' or 'switchshow'). If redundant path is down, disabling port causes immediate outage."
                        ),
                        suggestion="Add pre-check step: Verify all redundant paths are Active before proceeding.",
                        evidence=f"MOP title: {bundle.title}",
                    )
                )

        # Check if post-checks exist
        if not bundle.post_checks:
            findings.append(
                LinterFinding(
                    id="OP-NO-POST-CHECKS",
                    category=LinterCategory.OPERATIONAL_COMPLETENESS,
                    severity=LinterSeverity.WARNING,
                    message="MOP bundle has no post-check or verification steps defined.",
                    suggestion="Add post-checks (e.g. link status, ping, service health) to verify operation success.",
                    evidence=f"Post-checks count: 0",
                )
            )

        return findings

    # -------------------------------------------------------------------------
    # Layer 5: Bijective Rollback & Dependency Pairing
    # -------------------------------------------------------------------------
    def _lint_rollback_pairing(self, bundle: MOPBundle) -> list[LinterFinding]:
        findings: list[LinterFinding] = []

        if not bundle.rollback_steps and bundle.execution_steps:
            findings.append(
                LinterFinding(
                    id="ROLLBACK-MISSING-PLAN",
                    category=LinterCategory.ROLLBACK_FEASIBILITY,
                    severity=LinterSeverity.ERROR,
                    message="MOP contains execution steps but has NO rollback plan defined.",
                    suggestion="Document explicit rollback procedures for each disruptive step.",
                    evidence=f"Execution steps: {len(bundle.execution_steps)}, Rollback steps: 0",
                )
            )
            return findings

        # Look for bijective pairing on mutative commands
        # 1. portdisable <port> <-> portenable <port>
        for step in bundle.execution_steps:
            cmd = step.command or ""
            m_disable = re.search(r"\bportdisable\s+([0-9/]+)", cmd, re.IGNORECASE)
            if m_disable:
                target_port = m_disable.group(1)
                has_portenable = any(
                    re.search(rf"\bportenable\s+{re.escape(target_port)}\b", rb_step.command or "", re.IGNORECASE)
                    for rb_step in bundle.rollback_steps
                )
                if not has_portenable:
                    findings.append(
                        LinterFinding(
                            id=f"ROLLBACK-ASYMMETRIC-PORTDISABLE-{step.step_no}",
                            category=LinterCategory.ROLLBACK_FEASIBILITY,
                            severity=LinterSeverity.ERROR,
                            step_number=step.step_no,
                            command=cmd,
                            message=f"Step {step.step_no} executes 'portdisable {target_port}' but rollback steps lack 'portenable {target_port}'.",
                            suggestion=f"Add rollback step: 'portenable {target_port}'",
                            evidence=cmd,
                        )
                    )

            # 2. systemctl stop <svc> <-> systemctl start <svc>
            m_stop = re.search(r"\bsystemctl\s+stop\s+([a-zA-Z0-9_\-\.]+)", cmd)
            if m_stop:
                target_svc = m_stop.group(1)
                has_start = any(
                    re.search(rf"\bsystemctl\s+start\s+{re.escape(target_svc)}\b", rb_step.command or "")
                    for rb_step in bundle.rollback_steps
                )
                if not has_start:
                    findings.append(
                        LinterFinding(
                            id=f"ROLLBACK-ASYMMETRIC-SYSTEMCTL-{step.step_no}",
                            category=LinterCategory.ROLLBACK_FEASIBILITY,
                            severity=LinterSeverity.WARNING,
                            step_number=step.step_no,
                            command=cmd,
                            message=f"Step {step.step_no} stops service '{target_svc}' but rollback steps do not explicitly start it.",
                            suggestion=f"Add rollback step: 'systemctl start {target_svc}'",
                            evidence=cmd,
                        )
                    )

            # 3. shutdown <iface> <-> no shutdown
            if re.search(r"\bshutdown\b", cmd) and not re.search(r"\bno\s+shutdown\b", cmd):
                has_no_shutdown = any(
                    re.search(r"\bno\s+shutdown\b", rb_step.command or "", re.IGNORECASE)
                    for rb_step in bundle.rollback_steps
                )
                if not has_no_shutdown:
                    findings.append(
                        LinterFinding(
                            id=f"ROLLBACK-ASYMMETRIC-SHUTDOWN-{step.step_no}",
                            category=LinterCategory.ROLLBACK_FEASIBILITY,
                            severity=LinterSeverity.WARNING,
                            step_number=step.step_no,
                            command=cmd,
                            message=f"Step {step.step_no} shuts down an interface but rollback steps lack 'no shutdown'.",
                            suggestion="Add rollback step: 'no shutdown' on affected interface.",
                            evidence=cmd,
                        )
                    )

        return findings
