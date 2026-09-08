import pytest
from app.mop.models import (
    LinterCategory,
    LinterSeverity,
    MOPBundle,
    MOPStep,
    MOPStepType,
)
from app.mop.linter import MOPLinter
from app.mop.parser import MOPParser


def test_layer1_lexical_unicode_sanitizer():
    linter = MOPLinter()
    # Step with En-dash, smart quotes, and NBSP
    bundle = MOPBundle(
        mop_id="MOP-TEST-01",
        title="Test Lexical MOP",
        execution_steps=[
            MOPStep(
                step_no=1,
                title="Run backup with bad typography",
                command="tar –czvf “backup.tar.gz” /etc/app\u00a0--config",
            )
        ],
        rollback_steps=[MOPStep(step_no=2, title="Rollback", command="rm -f backup.tar.gz")],
        post_checks=[MOPStep(step_no=3, title="Post-check", command="ls -la backup.tar.gz")],
    )

    result = linter.lint_bundle(bundle)
    assert not result.is_valid
    assert result.error_count >= 3
    assert result.recommendation == "REJECT_AND_FIX"

    # Verify findings contain En-dash, Quote, and Invisible
    finding_ids = [f.id for f in result.findings]
    assert any("LEX-DASH" in fid for fid in finding_ids)
    assert any("LEX-QUOTE" in fid for fid in finding_ids)
    assert any("LEX-INVISIBLE" in fid for fid in finding_ids)

    # Verify sanitized command is auto-corrected
    assert 1 in result.sanitized_commands
    clean_cmd = result.sanitized_commands[1]
    assert "–" not in clean_cmd
    assert "“" not in clean_cmd
    assert "\u00a0" not in clean_cmd
    assert clean_cmd == 'tar --czvf "backup.tar.gz" /etc/app --config'


def test_layer2_syntax_grammar_parser():
    linter = MOPLinter()
    bundle = MOPBundle(
        mop_id="MOP-TEST-02",
        title="Test Syntax Grammar",
        execution_steps=[
            MOPStep(
                step_no=1,
                title="Brocade portdisable without port identifier",
                command="portdisable",
            ),
            MOPStep(
                step_no=2,
                title="Unclosed quote",
                command="echo 'starting operation",
            ),
            MOPStep(
                step_no=3,
                title="Unbounded SQL delete",
                command="DELETE FROM users;",
            ),
        ],
        rollback_steps=[MOPStep(step_no=4, title="Rollback", command="portenable 1/12")],
        post_checks=[MOPStep(step_no=5, title="Verify", command="switchshow")],
    )

    result = linter.lint_bundle(bundle)
    assert not result.is_valid
    finding_ids = [f.id for f in result.findings]
    assert any("SYNTAX-CLI-BROCADE" in fid for fid in finding_ids)
    assert any("SYNTAX-QUOTE-SINGLE" in fid for fid in finding_ids)
    assert any("SYNTAX-SQL-DELETE" in fid for fid in finding_ids)


def test_layer3_destructive_guardrails():
    linter = MOPLinter()
    bundle = MOPBundle(
        mop_id="MOP-TEST-03",
        title="Test Destructive Guardrails",
        execution_steps=[
            MOPStep(
                step_no=1,
                title="Catastrophic recursive deletion",
                command="rm -rf /",
            ),
            MOPStep(
                step_no=2,
                title="Firewall flush in production",
                command="iptables -F",
            ),
            MOPStep(
                step_no=3,
                title="Raw disk wipe",
                command="dd if=/dev/zero of=/dev/sda bs=1M count=100",
            ),
        ],
        rollback_steps=[MOPStep(step_no=4, title="Rollback dummy", command="echo rollback")],
        post_checks=[MOPStep(step_no=5, title="Verify", command="echo ok")],
    )

    result = linter.lint_bundle(bundle)
    assert not result.is_valid
    finding_ids = [f.id for f in result.findings]
    assert any("GUARD-RM-ROOT" in fid for fid in finding_ids)
    assert any("GUARD-FIREWALL-FLUSH" in fid for fid in finding_ids)
    assert any("GUARD-RAW-DISK-DD" in fid for fid in finding_ids)


def test_layer4_operational_placeholders_and_sfp_multipath():
    linter = MOPLinter()
    # MOP for SFP replacement without multipath pre-check and with placeholder
    bundle = MOPBundle(
        mop_id="MOP-TEST-04",
        title="Thay thế module SFP tủ đĩa OceanStor",
        action_type="REPLACE_SFP",
        pre_checks=[
            MOPStep(step_no=1, title="Chuẩn bị dụng cụ", command="echo ready")
            # Note: Missing 'multipath -ll' or redundant path pre-check!
        ],
        execution_steps=[
            MOPStep(
                step_no=2,
                title="Disable target port with placeholder",
                command="portdisable <PORT_ID>",
            )
        ],
        rollback_steps=[
            MOPStep(step_no=3, title="Enable port", command="portenable <PORT_ID>")
        ],
        post_checks=[MOPStep(step_no=4, title="Verify link", command="switchshow")],
    )

    result = linter.lint_bundle(bundle)
    assert not result.is_valid
    finding_ids = [f.id for f in result.findings]
    assert any("OP-MISSING-MULTIPATH-PRECHECK" in fid for fid in finding_ids)
    assert any("OP-PLACEHOLDER" in fid for fid in finding_ids)


def test_layer5_bijective_rollback_pairing():
    linter = MOPLinter()
    # Step disables port 1/12, but rollback enables port 2/15 (asymmetric!)
    bundle = MOPBundle(
        mop_id="MOP-TEST-05",
        title="SAN Port Maintenance",
        pre_checks=[
            MOPStep(step_no=1, title="Check multipath", command="multipath -ll")
        ],
        execution_steps=[
            MOPStep(
                step_no=2,
                title="Disable SAN port",
                command="portdisable 1/12",
            ),
            MOPStep(
                step_no=3,
                title="Stop payment service",
                command="systemctl stop payment-app",
            ),
        ],
        # Rollback does NOT have portenable 1/12 or systemctl start payment-app
        rollback_steps=[
            MOPStep(step_no=4, title="Rollback wrong port", command="portenable 2/15")
        ],
        post_checks=[MOPStep(step_no=5, title="Verify", command="switchshow")],
    )

    result = linter.lint_bundle(bundle)
    assert not result.is_valid
    finding_ids = [f.id for f in result.findings]
    assert any("ROLLBACK-ASYMMETRIC-PORTDISABLE" in fid for fid in finding_ids)
    assert any("ROLLBACK-ASYMMETRIC-SYSTEMCTL" in fid for fid in finding_ids)


def test_golden_clean_mop_passes():
    linter = MOPLinter()
    # A well-formed SFP replacement MOP following all best practices
    bundle = MOPBundle(
        mop_id="MOP-GOLDEN-01",
        title="Thay thế module SFP Fabric A tủ đĩa",
        action_type="REPLACE_SFP",
        target_device="SAN_SWITCH_01",
        pre_checks=[
            MOPStep(
                step_no=1,
                step_type=MOPStepType.PRE_CHECK,
                title="Kiểm tra trạng thái multipath trên host",
                command="multipath -ll",
            ),
            MOPStep(
                step_no=2,
                step_type=MOPStepType.PRE_CHECK,
                title="Kiểm tra trạng thái cổng switch SAN",
                command="switchshow",
            ),
        ],
        execution_steps=[
            MOPStep(
                step_no=3,
                step_type=MOPStepType.EXECUTION,
                title="Disable cổng FC 1/12 trên SAN Switch Fabric A",
                command="portdisable 1/12",
            )
        ],
        rollback_steps=[
            MOPStep(
                step_no=4,
                step_type=MOPStepType.ROLLBACK,
                title="Khôi phục bật lại cổng FC 1/12",
                command="portenable 1/12",
            )
        ],
        post_checks=[
            MOPStep(
                step_no=5,
                step_type=MOPStepType.POST_CHECK,
                title="Kiểm tra trạng thái cổng sau khi cắm SFP mới",
                command="portshow 1/12",
            ),
            MOPStep(
                step_no=6,
                step_type=MOPStepType.POST_CHECK,
                title="Kiểm tra đường truyền multipath đã active đủ",
                command="multipath -ll",
            ),
        ],
    )

    result = linter.lint_bundle(bundle)
    assert result.is_valid
    assert result.error_count == 0
    assert result.warning_count == 0
    assert result.recommendation == "AUTO_APPROVAL_RECOMMENDED"


def test_mop_text_parser():
    parser = MOPParser()
    text = """
# MOP Thay the SFP Tu Dia

Dieu kien dam bao:
1. Kiem tra multipath tren server: `multipath -ll`
2. Kiem tra switch: `switchshow`

Cac buoc thuc hien:
3. Disable port SAN: `portdisable 1/12`

Phuong an ung cuu:
4. Enable lai port: `portenable 1/12`

Nghiem thu:
5. Kiem tra port online: `portshow 1/12`
"""
    bundle = parser.parse_text(text, mop_id="MOP-PARSED-01")
    assert len(bundle.pre_checks) == 2
    assert len(bundle.execution_steps) == 1
    assert len(bundle.rollback_steps) == 1
    assert len(bundle.post_checks) == 1
    assert bundle.execution_steps[0].command == "portdisable 1/12"
    assert bundle.rollback_steps[0].command == "portenable 1/12"

    linter = MOPLinter()
    result = linter.lint_bundle(bundle)
    assert result.is_valid
    assert result.recommendation == "AUTO_APPROVAL_RECOMMENDED"
