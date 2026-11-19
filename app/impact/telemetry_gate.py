from __future__ import annotations

from typing import Any
from app.impact.models import (
    OpticalTelemetryData,
    PreflightCheckResult,
)
from app.text import msg


class PreflightTelemetryGate:
    """
    Hyperscale Closed-Loop Safety Gate:
    Validates Digital Optical Monitoring (DOM) and hardware telemetry of the
    REDUNDANT fallback path before permitting physical port intervention.
    """

    # Optical Telemetry Standards for 16G/32G Fibre Channel & 10G/25G Ethernet
    MIN_SAFE_RX_POWER_DBM = -15.0
    MAX_SAFE_RX_POWER_DBM = -1.0
    MAX_SAFE_TEMPERATURE_C = 70.0
    MAX_SAFE_CRC_ERROR_DELTA = 0

    def evaluate_preflight(
        self,
        cr_id: str,
        target_id: str,
        telemetry_samples: list[OpticalTelemetryData],
        redundant_port_id: str | None = None,
    ) -> PreflightCheckResult:
        reasons: list[str] = []
        findings: list[dict[str, Any]] = []
        gate_passed = True

        telemetry_by_port = {s.port_id: s for s in telemetry_samples}

        # If a redundant fallback port is specified, it MUST be 100% healthy
        if redundant_port_id:
            redundant_telemetry = telemetry_by_port.get(redundant_port_id)
            if not redundant_telemetry:
                gate_passed = False
                reasons.append(msg("impact.telemetry_gate.reason_telemetry_missing", port_id=redundant_port_id))
                findings.append({
                    "port_id": redundant_port_id,
                    "check": "TELEMETRY_MISSING",
                    "severity": "CRITICAL",
                    "detail": msg("impact.telemetry_gate.detail_telemetry_missing"),
                })
            else:
                # 1. Link State Check
                if redundant_telemetry.link_state.upper() != "UP":
                    gate_passed = False
                    reasons.append(
                        msg("impact.telemetry_gate.reason_link_down", port_id=redundant_port_id, link_state=redundant_telemetry.link_state)
                    )
                    findings.append({
                        "port_id": redundant_port_id,
                        "check": "LINK_DOWN",
                        "severity": "CRITICAL",
                        "detail": msg("impact.telemetry_gate.detail_link_state", link_state=redundant_telemetry.link_state),
                    })

                # 2. Optical Power Attenuation Check (Rx Power)
                if redundant_telemetry.rx_power_dbm < self.MIN_SAFE_RX_POWER_DBM:
                    gate_passed = False
                    reasons.append(
                        msg("impact.telemetry_gate.reason_optical_attenuation", port_id=redundant_port_id,
                            rx_power=redundant_telemetry.rx_power_dbm, min_threshold=self.MIN_SAFE_RX_POWER_DBM)
                    )
                    findings.append({
                        "port_id": redundant_port_id,
                        "check": "OPTICAL_ATTENUATION",
                        "severity": "CRITICAL",
                        "value": redundant_telemetry.rx_power_dbm,
                        "threshold": self.MIN_SAFE_RX_POWER_DBM,
                    })
                elif redundant_telemetry.rx_power_dbm > self.MAX_SAFE_RX_POWER_DBM:
                    gate_passed = False
                    reasons.append(
                        msg("impact.telemetry_gate.reason_optical_saturation", port_id=redundant_port_id,
                            rx_power=redundant_telemetry.rx_power_dbm, max_threshold=self.MAX_SAFE_RX_POWER_DBM)
                    )
                    findings.append({
                        "port_id": redundant_port_id,
                        "check": "OPTICAL_SATURATION",
                        "severity": "HIGH",
                        "value": redundant_telemetry.rx_power_dbm,
                    })

                # 3. CRC / Bit Error Rate Check
                if redundant_telemetry.crc_errors_delta > self.MAX_SAFE_CRC_ERROR_DELTA:
                    gate_passed = False
                    reasons.append(
                        msg("impact.telemetry_gate.reason_crc_errors", port_id=redundant_port_id, crc_errors=redundant_telemetry.crc_errors_delta)
                    )
                    findings.append({
                        "port_id": redundant_port_id,
                        "check": "CRC_ERRORS_DETECTED",
                        "severity": "HIGH",
                        "crc_errors": redundant_telemetry.crc_errors_delta,
                    })

                # 4. Thermal Warning
                if redundant_telemetry.temperature_celsius > self.MAX_SAFE_TEMPERATURE_C:
                    findings.append({
                        "port_id": redundant_port_id,
                        "check": "HIGH_TEMPERATURE",
                        "severity": "WARNING",
                        "temperature": redundant_telemetry.temperature_celsius,
                    })

        decision = "ALLOW_MAINTENANCE" if gate_passed else "ABORT_PREFLIGHT_FAILED"
        if gate_passed:
            reasons.append(msg("impact.telemetry_gate.reason_gate_passed"))

        return PreflightCheckResult(
            cr_id=cr_id,
            target_id=target_id,
            gate_passed=gate_passed,
            decision=decision,
            reasons=reasons,
            telemetry_findings=findings,
        )
