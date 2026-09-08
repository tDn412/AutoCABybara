import pytest
from datetime import datetime, timezone

from app.adapters.netbox_webhook import NetBoxWebhookSyncEngine
from app.impact.contingency import NMinusOneContingencyAnalyzer
from app.impact.models import (
    ChangeAction,
    ChangeRequest,
    ImpactState,
    NetBoxWebhookPayload,
    OpticalTelemetryData,
    TargetType,
)
from app.impact.propagation import ImpactPropagationEngine
from app.impact.telemetry_gate import PreflightTelemetryGate
from app.mop.copilot import LLMSemanticCopilot


def make_cr(
    cr_id: str,
    action: ChangeAction,
    target_type: TargetType,
    target_id: str,
    rollback_plan: str = "",
    parameters: dict | None = None,
) -> ChangeRequest:
    return ChangeRequest(
        id=cr_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        start_time=datetime(2026, 9, 3, 1, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 9, 3, 1, 30, tzinfo=timezone.utc),
        requested_by="sre.core@viettel.vn",
        owner_team="SRE-Core",
        reason="Scheduled maintenance",
        rollback_plan=rollback_plan,
        parameters=parameters or {},
    )


# ==============================================================================
# 1. N-1 CONTINGENCY ANALYSIS TESTS
# ==============================================================================

def test_n_minus_one_contingency_storage_port(graph_repository):
    """
    Hyperscale N-1 Contingency Test on SAN Storage:
    Nominally, disabling Fabric A (storage-port:oceanstor-ctl-a-fc0) is DEGRADED because Fabric B is UP.
    However, under N-1 Contingency, if Fabric B spontaneously suffers an optical fault,
    the storage path drops from 1 -> 0, causing a complete system OUTAGE!
    Verdict must be N-1 FRAGILE.
    """
    engine = ImpactPropagationEngine(graph_repository)
    analyzer = NMinusOneContingencyAnalyzer(graph_repository, engine)

    cr = make_cr(
        cr_id="CR-SFP-FABRIC-A",
        action=ChangeAction.DISABLE,
        target_type=TargetType.STORAGE_PORT,
        target_id="storage-port:oceanstor-ctl-a-fc0",
        rollback_plan="portenable 1/12",
        parameters={"fabric": "A"},
    )

    result = analyzer.analyze_contingency(cr)

    assert result.nominal_impact_state == ImpactState.DEGRADED
    assert result.is_n_minus_one_safe is False
    assert result.fragility_verdict == "N-1 FRAGILE"
    assert len(result.vulnerable_scenarios) >= 1

    scenario = result.vulnerable_scenarios[0]
    assert scenario.outage_caused is True
    assert scenario.spontaneous_failure.failed_entity_id == "storage-port:oceanstor-ctl-b-fc0"
    assert "Pre-flight Gate" in result.mitigation_advice[0]


def test_n_minus_one_contingency_compute_host_quorum(graph_repository):
    """
    Hyperscale N-1 Contingency Test on 3-Node Quorum Cluster:
    Nominally, rebooting compute-17 leaves 2/3 replicas of Payment alive -> DEGRADED (Safe).
    Under N-1 Contingency, if compute-22 spontaneously suffers a hardware PSU crash,
    replicas drop to 1/3 (Quorum loss) -> UNAVAILABLE!
    Verdict must be N-1 FRAGILE.
    """
    engine = ImpactPropagationEngine(graph_repository)
    analyzer = NMinusOneContingencyAnalyzer(graph_repository, engine)

    cr = make_cr(
        cr_id="CR-REBOOT-COMPUTE-17",
        action=ChangeAction.REBOOT,
        target_type=TargetType.HOST,
        target_id="host:compute-17",
    )

    result = analyzer.analyze_contingency(cr)

    assert result.nominal_impact_state == ImpactState.DEGRADED
    assert result.is_n_minus_one_safe is False
    assert result.fragility_verdict == "N-1 FRAGILE"

    # Must detect compute-22 and/or compute-35 as critical failure scenarios
    failed_hosts = [s.spontaneous_failure.failed_entity_id for s in result.vulnerable_scenarios]
    assert "host:compute-22" in failed_hosts or "host:compute-35" in failed_hosts


# ==============================================================================
# 2. PRE-FLIGHT TELEMETRY GATE TESTS
# ==============================================================================

def test_preflight_telemetry_gate_healthy_optical_link():
    """
    Validates that clean optical power (-7.8 dBm) and 0 CRC errors pass the pre-flight gate.
    """
    gate = PreflightTelemetryGate()

    telemetry = [
        OpticalTelemetryData(
            port_id="storage-port:oceanstor-ctl-b-fc0",
            rx_power_dbm=-7.8,
            tx_power_dbm=-2.4,
            temperature_celsius=42.5,
            crc_errors_delta=0,
            link_state="UP",
        )
    ]

    result = gate.evaluate_preflight(
        cr_id="CR-SFP-01",
        target_id="storage-port:oceanstor-ctl-a-fc0",
        telemetry_samples=telemetry,
        redundant_port_id="storage-port:oceanstor-ctl-b-fc0",
    )

    assert result.gate_passed is True
    assert result.decision == "ALLOW_MAINTENANCE"
    assert len(result.telemetry_findings) == 0


def test_preflight_telemetry_gate_blocks_on_severe_attenuation_and_crc():
    """
    Validates that optical attenuation (-18.5 dBm < -15.0 dBm) and CRC errors
    cause an IMMEDIATE ABORT before physical intervention.
    """
    gate = PreflightTelemetryGate()

    # Case A: Severe attenuation
    telemetry_attenuated = [
        OpticalTelemetryData(
            port_id="storage-port:oceanstor-ctl-b-fc0",
            rx_power_dbm=-18.5,
            tx_power_dbm=-2.4,
            temperature_celsius=45.0,
            crc_errors_delta=0,
            link_state="UP",
        )
    ]

    res_a = gate.evaluate_preflight(
        cr_id="CR-SFP-01",
        target_id="storage-port:oceanstor-ctl-a-fc0",
        telemetry_samples=telemetry_attenuated,
        redundant_port_id="storage-port:oceanstor-ctl-b-fc0",
    )

    assert res_a.gate_passed is False
    assert res_a.decision == "ABORT_PREFLIGHT_FAILED"
    assert any("quá yếu" in r for r in res_a.reasons)

    # Case B: CRC bit errors
    telemetry_crc = [
        OpticalTelemetryData(
            port_id="storage-port:oceanstor-ctl-b-fc0",
            rx_power_dbm=-8.0,
            tx_power_dbm=-2.4,
            temperature_celsius=45.0,
            crc_errors_delta=18,
            link_state="UP",
        )
    ]

    res_b = gate.evaluate_preflight(
        cr_id="CR-SFP-01",
        target_id="storage-port:oceanstor-ctl-a-fc0",
        telemetry_samples=telemetry_crc,
        redundant_port_id="storage-port:oceanstor-ctl-b-fc0",
    )

    assert res_b.gate_passed is False
    assert res_b.decision == "ABORT_PREFLIGHT_FAILED"
    assert any("lỗi CRC" in r for r in res_b.reasons)


# ==============================================================================
# 3. EVENT-DRIVEN NETBOX WEBHOOK REAL-TIME SYNC
# ==============================================================================

def test_netbox_webhook_event_driven_vm_migration_drift(graph_repository):
    """
    Validates Event-Driven Architecture (EDA):
    When NetBox emits a webhook indicating payment-vm-01 has migrated to compute-22,
    the engine catches Configuration Drift and updates the graph relationship in real-time.
    """
    sync_engine = NetBoxWebhookSyncEngine(graph_repository)

    # Initial state: payment-vm-01 is on compute-17
    vm_entity = graph_repository.get_entity("vm:payment-vm-01")
    assert vm_entity is not None

    payload = NetBoxWebhookPayload(
        event="updated",
        model="virtualmachine",
        data={
            "id": 101,
            "name": "payment-vm-01",
            "host": {"name": "compute-22"},
            "cluster": {"name": "payment-cluster"},
        },
    )

    result = sync_engine.process_webhook(payload)

    assert result.graph_updated is True
    assert result.drift_detected is True
    assert result.action_taken == "DRIFT_MIGRATION_RESOLVED"
    assert "chuyển từ" in result.details

    # Verify updated graph entity
    updated_vm = graph_repository.get_entity("vm:payment-vm-01")
    assert updated_vm.properties.get("host_id") == "host:compute-22"


# ==============================================================================
# 4. AI SEMANTIC COPILOT TESTS
# ==============================================================================

def test_ai_semantic_copilot_generates_vietnamese_report_and_rollback(graph_repository):
    """
    Validates that the AI Semantic Copilot produces clear, executive-grade
    Vietnamese explanations of risk and autonomously infers inverse rollback CLI steps.
    """
    engine = ImpactPropagationEngine(graph_repository)
    copilot = LLMSemanticCopilot()

    cr = make_cr(
        cr_id="CR-PAYMENT-REBOOT",
        action=ChangeAction.REBOOT,
        target_type=TargetType.HOST,
        target_id="host:compute-17",
        rollback_plan="portdisable 1/12\nsystemctl stop payment-service",
    )

    impact_result = engine.analyze(cr)
    explanation = copilot.explain_risk(cr, impact_result)

    assert "SUY GIẢM DỰ PHÒNG" in explanation.summary_vi or "AN TOÀN" in explanation.summary_vi
    assert "compute-17" in explanation.technical_root_cause_vi
    assert "Payment" in explanation.quorum_evaluation_vi

    # Check inverse rollback generation
    rollback_plan = explanation.suggested_rollback_plan_vi
    assert "portenable 1/12" in rollback_plan
    assert "systemctl start payment-service" in rollback_plan
